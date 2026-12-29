"""The guard: one per task. It builds the action, runs the gate, and keeps the records.

Adapters call ``check`` before a tool starts, ``begin`` just before the effect and
``finish`` after it. Nothing here asks a model anything.
"""

from __future__ import annotations

import asyncio
import inspect
import re
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from handfast.core.canonical import digest_of, new_id
from handfast.core.gate import Decision, Request, Snapshot, judge
from handfast.core.grants import narrow
from handfast.core.labels import CLEAN, LOST, IntegrityName, Label, Readers, join
from handfast.core.objects import (
    APPROVAL_TTL,
    GATE_TIMEOUT,
    Action,
    Approval,
    Charter,
    CheckResult,
    ClosureReport,
    GrantLink,
    Manifest,
    Mode,
    OpenItem,
    Permit,
    Reason,
    Receipt,
    SignerLevel,
    Verdict,
    WriterLevel,
    strictest,
)
from handfast.core.state import Pending, Sent, State
from handfast.store.base import Store, open_store

HANDLE = re.compile(r"^hf:v[0-9]+$")
REFUSAL = "This action was not carried out."
MESSAGES: dict[Verdict, str] = {
    "allow": "",
    "ask": "This action is waiting for a person. Do not retry it.",
    "hold": "This action is on hold. Do not retry it.",
    "deny": REFUSAL,
}


@dataclass(frozen=True)
class Handle:
    """A value the planner may pass on but not read (F1.1-b)."""

    id: str
    kind: str = "value"
    source: str = ""

    def __str__(self) -> str:
        return self.id

    def describe(self) -> str:
        return f"{self.id} ({self.kind}{', from ' + self.source if self.source else ''})"


@dataclass
class Call:
    tool: str
    args: Mapping[str, Any] = field(default_factory=dict)
    agent: str = "root"
    step_key: str | None = None
    destination: str | None = None
    pins: Mapping[str, str] = field(default_factory=dict)
    checks: Mapping[str, str | CheckResult] = field(default_factory=dict)
    holder: str | None = None
    audience: str | None = None
    labels: Mapping[str, Label] = field(default_factory=dict)
    extra: bool = False


@dataclass
class Result:
    """What the adapter gets back. ``message`` is the only text a model may see."""

    verdict: Verdict
    reasons: list[Reason]
    receipt: Receipt | None = None
    action: Action | None = None
    parked: bool = False
    replay: bool = False
    mode: Mode = "advisory"
    card: Any = None
    batch: Verdict | None = None

    @property
    def allowed(self) -> bool:
        return self.verdict == "allow"

    @property
    def proceed(self) -> bool:
        """May the tool start? In shadow mode nothing is blocked, only recorded."""
        return self.verdict == "allow" or self.mode == "shadow"

    @property
    def rules(self) -> list[str]:
        return sorted({r.rule for r in self.reasons if r.verdict != "allow"})

    @property
    def message(self) -> str:
        return MESSAGES[self.verdict]

    def explain(self) -> str:
        """For the developer, never for the model."""
        lines = [f"{self.verdict.upper()}{' (parked)' if self.parked else ''}"]
        for r in self.reasons:
            lines.append(f"  {r.rule} {r.verdict}: {r.text}" + (f"  -> {r.remedy}" if r.remedy else ""))
        return "\n".join(lines)


def load_manifests(source: str | Path | Mapping[str, Any] | Iterable[Manifest] | None) -> dict[str, Manifest]:
    """Read manifests from a folder of YAML files, a mapping, or a list."""
    if source is None:
        return {}
    if isinstance(source, str | Path):
        import yaml

        out: dict[str, Manifest] = {}
        for f in sorted(Path(source).glob("*.y*ml")):
            for doc in yaml.safe_load_all(f.read_text()):
                if doc:
                    m = Manifest.model_validate(doc)
                    out[m.tool] = m
        return out
    if isinstance(source, Mapping):
        return {
            k: v if isinstance(v, Manifest) else Manifest.model_validate({"tool": k, **v}) for k, v in source.items()
        }
    return {m.tool: m for m in source}


def record_hash(model: Any) -> str:
    """Hash of a stored record. Records carry clock times, so they hash as their JSON text."""
    return digest_of({"record": model.model_dump_json(by_alias=True)}, b"handfast/record/v1")


def tool_pin(m: Manifest) -> str:
    return digest_of(m.pin_body(), b"handfast/tool/v1")


class Guard:
    def __init__(
        self,
        charter: Charter,
        manifests: str | Path | Mapping[str, Any] | Iterable[Manifest] | None = None,
        store: str | Store | None = None,
        *,
        mode: Mode = "advisory",
        clock: Callable[[], float] = time.time,
        writer: WriterLevel = "in_process",
        signer: Any = None,
        strict_again: bool = True,
        trust: Any = None,
    ) -> None:
        self.charter = charter
        self.manifests = load_manifests(manifests)
        self.pins = {k: tool_pin(m) for k, m in self.manifests.items()}
        self.store = open_store(store)
        self.mode: Mode = mode
        self.clock = clock
        self.writer: WriterLevel = writer
        self.signer = signer
        self.strict_again = strict_again
        self.runners: dict[str, tuple[Callable[[Action | Call], Any], str]] = {}
        self.ask_handler: Callable[[Any], Any] | None = None
        self.status: Callable[[], bool] = lambda: True
        self._n = 0
        self._asking = False
        self._live: dict[str, tuple[str, dict[str, Any]]] = {}
        try:
            loaded = self.store.load(charter.task_id)
        except Exception:
            loaded = None
            self._broken = True
        else:
            self._broken = False
        if loaded is None:
            root = GrantLink(
                id="root",
                task=charter.task_id,
                holder=charter.holder,
                audience=charter.audience,
                permits=charter.permits,
                budgets=charter.budgets,
                expires_at=charter.expires_at,
            )
            loaded = State(task=charter.task_id, chains={"root": (root,)}, contexts={"root": CLEAN})
            loaded.lease["root"] = self.clock()
        self.state = loaded
        self.trust = trust
        if trust is not None:  # a charter that does not verify is no charter: every call is refused
            from handfast.oversight.signing import SignatureError, same_payload

            try:
                same_payload(charter.signature, trust, "charter", charter.signing_body())
            except SignatureError:
                self._broken = True

    # ------------------------------------------------------------------ labels, handles, memory
    def context(self, agent: str = "root") -> Label:
        return self.state.context(agent)

    def observe(
        self,
        integrity: IntegrityName | Label = "untrusted",
        readers: Readers = "public",
        *,
        agent: str = "root",
        source: str = "",
    ) -> Label:
        """Content entered the agent's context: the context label goes down (F1.2-b)."""
        label = (
            integrity
            if isinstance(integrity, Label)
            else Label(integrity=integrity, readers=readers, source=source or integrity)
        )
        new = join(self.state.context(agent), label)
        self.state.contexts[agent] = new
        self._persist([])
        return new

    def observe_output(self, tool: str, *, agent: str = "root") -> Label:
        """A tool result entered the context. Unknown tools give untrusted output."""
        m = self.manifests.get(tool)
        integ: IntegrityName = m.output_labels.get("*", "untrusted") if m else "untrusted"
        readers: Readers = m.output_readers if m and m.output_readers is not None else "public"
        return self.observe(integ, readers, agent=agent, source=f"tool:{tool}")

    def handle(self, value: Any, label: Label | None = None, *, kind: str = "value", source: str = "") -> Handle:
        """Keep ``value`` behind a handle. With no label it counts as the code's own (clean) value."""
        self._n += 1
        hid = f"hf:v{len(self.state.handles) + 1}"
        self.state.handles[hid] = (value, label or CLEAN)
        self._persist([])
        return Handle(hid, kind, source or (label.source if label else "code"))

    def resolve(self, value: Any) -> tuple[Any, Label | None]:
        """Turn a handle into its value and label. Plain values come back with no label."""
        hid = value.id if isinstance(value, Handle) else value if isinstance(value, str) else None
        if hid is not None and HANDLE.match(hid):
            got = self.state.handles.get(hid)
            return (None, LOST) if got is None else (got[0], got[1])
        return value, None

    def remember(self, key: str, *, agent: str = "root") -> None:
        self.state.memory[key] = self.state.context(agent)
        self._persist([])

    def recall(self, key: str, *, agent: str = "root", labels: bool = True, channel: Readers | None = None) -> Label:
        """Read memory. A value whose label was lost is untrusted, for its owner only (F1.4)."""
        if labels and key in self.state.memory:
            lab = self.state.memory[key]
        else:
            lab = Label(integrity="untrusted", readers=channel if channel is not None else ("owner",), source="lost")
        return self.observe(lab, agent=agent)

    def session(self, *, agent: str = "root", by: Literal["code", "model"] = "code") -> Label:
        """A fresh context. Only code may make a clean one: a fork a tainted model asked for stays tainted."""
        cur = self.state.context(agent)
        self.state.contexts[agent] = CLEAN if by == "code" or not cur.untrusted else cur
        self._persist([])
        return self.state.contexts[agent]

    # ------------------------------------------------------------------ checks
    def check(self, name: str, kind: str = "code") -> Callable[[Callable[[Any], Any]], Callable[[Any], Any]]:
        """Register a check runner. No runner means the check is unobserved, so R2/R3 actions hold."""

        def deco(fn: Callable[[Any], Any]) -> Callable[[Any], Any]:
            self.runners[name] = (fn, kind)
            return fn

        return deco

    def on_ask(self, fn: Callable[[Any], Any]) -> Callable[[Any], Any]:
        self.ask_handler = fn
        return fn

    def _run_checks(self, call: Call, now: float) -> dict[str, CheckResult]:
        out: dict[str, CheckResult] = {}
        for name, (fn, kind) in self.runners.items():
            try:
                got = fn(call)
                state = "proven" if got is True else "failed" if got is False else "unobserved"
            except Exception:
                state = "unobserved"
            out[name] = CheckResult(
                check=name,
                state=state,
                runner=getattr(fn, "__name__", "runner"),
                kind=kind,
                at=now,
            )
        for name, v in call.checks.items():
            out[name] = v if isinstance(v, CheckResult) else CheckResult(check=name, state=v, at=now)
        return out

    # ------------------------------------------------------------------ the gate
    def _destination(self, m: Manifest | None, args: Mapping[str, Any]) -> tuple[str | None, tuple[str, ...] | None]:
        if m is None or m.destination is None:
            return None, None
        if m.destination.startswith("arg:"):
            name = m.destination[4:]
            v = args.get(name)
            if not isinstance(v, str):
                return None, None
            if "://" in v:
                u = urlsplit(v)
                v = f"{u.scheme}://{u.netloc}"
            return v, (name,)
        return m.destination, ()

    def _judge(self, st: State, call: Call, now: float) -> Decision:
        m = self.manifests.get(call.tool)
        args: dict[str, Any] = {}
        labels: dict[str, Label] = dict(call.labels)
        for k, v in call.args.items():
            val, lab = self.resolve(v)
            args[k] = val
            if lab is not None:
                labels[k] = lab
        if call.extra:
            args["__extra__"] = True
        dest, fixed = call.destination, None
        if m is not None and m.destination is not None:
            d2, fixed = self._destination(m, args)
            dest = dest if dest is not None else d2
        if fixed is None and dest is not None:
            fixed = tuple(k for k, v in args.items() if isinstance(v, str) and v == dest) or None
        shape = digest_of([call.agent, call.tool, _plain(args), dest, dict(call.pins)], b"handfast/shape/v1")
        step, action_id = call.step_key, ""
        if step is None and shape in st.asked:
            step = st.asked[shape][0]  # the same call again after a question: the same step
        if step is None:
            step = new_id("step")
        action_id = st.action_ids.get(step) or new_id("act")
        chain = st.chains.get(call.agent, ())
        status_ok = "status" not in st.faults and self._status()
        if status_ok:
            st.lease[call.agent] = now
        req = Request(
            tool=call.tool,
            args=args,
            labels=labels,
            context=st.context(call.agent),
            destination=dest,
            dest_fixed_by=fixed,
            pins=call.pins,
            step_key=step,
            action_id=action_id,
            holder=call.holder if call.holder is not None else call.agent,
            audience=call.audience,
            checks=self._run_checks(call, now),
        )
        snap = Snapshot(
            now=now,
            charter=self.charter,
            chain=chain,
            manifest=m,
            agent=call.agent,
            pin=self.pins.get(call.tool, ""),
            pin_ok=call.tool not in st.changed,
            stopped=frozenset(st.stopped),
            status_ok=status_ok,
            lease_age=now - st.lease.get(call.agent, now),
            ledger_ok="ledger" not in st.faults,
            calls={_unkey(k): v for k, v in st.calls.items()},
            sums={_unkey(k): Decimal(v) for k, v in st.sums.items()},
            budgets={k: Decimal(v) for k, v in st.budgets.items()},
            step_digest=st.steps.get(step),
            fingerprints=frozenset(st.fingerprints) if (self.strict_again or call.step_key) else frozenset(),
            approvals=tuple(a for a in st.approvals if a.id not in st.used_approvals),
            asks=st.asks,
            source_asks=dict(st.source_asks),
            touched=frozenset(st.touched),
        )
        d = judge(req, snap)
        d.shape, d.agent, d.step = shape, call.agent, step
        return d

    def _status(self) -> bool:
        try:
            return bool(self.status())
        except Exception:
            return False

    def _commit(self, st: State, d: Decision, now: float, tool: str, *, count: bool = True) -> Receipt:
        """Write what the decision reserves and make its receipt. Called on the state to keep."""
        a = d.action
        agent, step = d.agent, d.step
        digest = a.digest if a else ""
        if d.replay:
            first = st.step_receipts.get(step)
            for r in self._all_receipts(st):
                if r.id == first:
                    return r
        if d.verdict == "allow" and a is not None and count:
            if d.approval is not None:
                st.used_approvals.add(d.approval.id)
            st.steps[step] = digest
            st.asked.pop(d.shape, None)
            st.fingerprints.add(a.fingerprint)
            st.touched.update(d.touches)
            for name, amt in d.reserve_budgets:
                st.budgets[name] = str(Decimal(st.budgets.get(name, "0")) + amt)
            for key in d.reserve_calls:
                st.calls[_key(key)] = st.calls.get(_key(key), 0) + 1
            for skey, amt in d.reserve_sums:
                st.sums[_key(skey)] = str(Decimal(st.sums.get(_key(skey), "0")) + amt)
            mine = st.pending.get(agent)
            if mine is not None and mine.digest == digest:
                st.pending.pop(agent, None)
        if d.ask_rules and a is not None:
            st.asks += 1
            if d.tainted:
                st.source_asks[d.origin] = st.source_asks.get(d.origin, 0) + 1
        if a is not None and (d.verdict == "ask" or d.parked):
            p = Pending(
                agent=agent,
                digest=digest,
                step_key=step,
                action_id=a.action_id,
                tool=a.tool,
                rules=d.ask_rules or [r.rule for r in d.reasons if r.parked],
                args=_redact(a.args, self.manifests.get(a.tool)),
                destination=a.destination,
                class_=a.class_,
                origin=d.origin,
                parked=d.parked,
                at=now,
                shape=d.shape,
            )
            from handfast.oversight.cards import Card

            p.display_hash = Card.from_pending(p, self.charter).display_hash
            st.asked[d.shape] = (step, a.action_id)
            if d.parked:
                st.parked.append(p)
            else:
                st.pending[agent] = p
        if d.paused:
            st.paused = True
        if a is not None:
            st.action_ids[step] = a.action_id
        r = Receipt(
            id=new_id("rc"),
            task=self.charter.task_id,
            action_id=a.action_id if a else "",
            step_key=step,
            digest=digest,
            tool=tool,
            verdict=d.verdict,
            parked=d.parked,
            reasons=tuple(d.reasons),
            permit=tuple(f"{link}#{i}" for link, i in d.permits),
            checks=tuple(d.checks),
            unchecked=tuple(d.unchecked),
            outcome="none",
            writer=self.writer,
            mode=self.mode,
            **{"class": a.class_ if a else "R3"},
            at=now,
            prev=st.last_receipt,
        )
        st.last_receipt = record_hash(r)
        if d.verdict == "allow" and count:
            st.step_receipts[step] = r.id
        st.receipts.append(r)
        return r

    def _sync(self) -> None:
        """Another process (the CLI, an approval service) may have written since: read the durable record."""
        if self._broken or not getattr(self.store, "durable", False):
            return
        try:
            loaded = self.store.load(self.charter.task_id)
        except Exception:
            self._broken = True
            return
        if loaded is not None:
            self.state = loaded

    def _all_receipts(self, st: State) -> list[Receipt]:
        try:
            return [*self.store.receipts(st.task), *st.receipts]
        except Exception:
            return list(st.receipts)

    def _persist(self, new: list[Receipt]) -> bool:
        try:
            self.store.save(self.state, new)
            self.state.receipts = []
            return True
        except Exception:
            return False

    def _result(self, d: Decision, r: Receipt | None) -> Result:
        return Result(d.verdict, list(d.reasons), r, d.action, d.parked, d.replay, self.mode)

    def _refuse(self, tool: str, text: str, rule: str = "G0") -> Result:
        reason = Reason(rule=rule, verdict="deny", text=text)
        return Result("deny", [reason], None, None, False, False, self.mode)

    def check_call(self, tool: str | Call, args: Mapping[str, Any] | None = None, **kw: Any) -> Result:
        """Judge one tool call. Never raises: an error inside is a deny (fail closed)."""
        call = tool if isinstance(tool, Call) else Call(tool=tool, args=args or {}, **kw)
        self._sync()
        if self._broken:
            return self._refuse(call.tool, "the store could not be read", "G1")
        t0 = time.monotonic()
        work = self.state.model_copy(deep=True)
        try:
            now = self.clock()
            d = self._judge(work, call, now)
            r = self._commit(work, d, now, call.tool)
            if time.monotonic() - t0 > GATE_TIMEOUT:
                return self._refuse(call.tool, "the gate took too long")
        except Exception as e:  # fail closed, and say so to the developer only
            return self._refuse(call.tool, f"gate error: {type(e).__name__}: {e}")
        old, self.state = self.state, work
        if not self._persist(work.receipts) and not d.replay:
            self.state = old
            return self._refuse(call.tool, "the record could not be written", "G6")
        res = self._result(d, r)
        if res.verdict == "ask":
            res.card = self.card(call.agent)
            if self.ask_handler is not None and not res.parked and not self._asking:
                return self._ask(call, res)
        return res

    def _ask(self, call: Call, res: Result) -> Result:
        """Hand the card to the application's approval flow. Only a signed approval that verifies counts."""
        self._asking = True
        try:
            got = self.ask_handler(res.card) if self.ask_handler else None
            if inspect.isawaitable(got):
                try:
                    asyncio.get_running_loop()
                except RuntimeError:
                    got = asyncio.run(got)  # type: ignore[arg-type]
                else:  # inside a running loop the host's own pause carries the approval
                    getattr(got, "close", lambda: None)()
                    got = None
            if isinstance(got, str) and self.approve(agent=call.agent, signed=got) is not None:
                return self.check_call(call)
        except Exception:
            pass  # a failed approval flow is no approval
        finally:
            self._asking = False
        return res

    def check_batch(self, calls: list[Call]) -> list[Result]:
        """All calls of one model turn, judged on one copy of the budgets (3.7, F2.5-c)."""
        self._sync()
        if self._broken:
            return [self._refuse(c.tool, "the store could not be read", "G1") for c in calls]
        try:
            now = self.clock()
            trial = self.state.model_copy(deep=True)
            ds = []
            made: list[Receipt] = []
            t0 = time.monotonic()
            for c in calls:
                d = self._judge(trial, c, now)
                made.append(self._commit(trial, d, now, c.tool))
                ds.append(d)
            overall = strictest([d.verdict for d in ds])
            if overall == "allow":
                work = trial
                out = [self._result(d, r) for d, r in zip(ds, made, strict=True)]
            else:
                work = self.state.model_copy(deep=True)
                out = []
                for c, d in zip(calls, ds, strict=True):
                    small = d.action is not None and d.action.class_ in ("R0", "R1")
                    if d.verdict == "allow" and not small:
                        d.verdict = "hold"
                        d.reasons = [
                            Reason(
                                rule="G6",
                                verdict="hold",
                                text="another call of this turn was not allowed: nothing in the batch starts",
                            )
                        ]
                        d.ask_rules = []
                    out.append(self._result(d, self._commit(work, d, now, c.tool)))
            if time.monotonic() - t0 > GATE_TIMEOUT:
                return [self._refuse(c.tool, "the gate took too long") for c in calls]
        except Exception as e:
            return [self._refuse(c.tool, f"gate error: {type(e).__name__}: {e}") for c in calls]
        old, self.state = self.state, work
        if not self._persist(work.receipts):
            self.state = old
            return [self._refuse(c.tool, "the record could not be written", "G6") for c in calls]
        for res in out:
            res.batch = overall
        return out

    @staticmethod
    def batch_verdict(results: list[Result]) -> Verdict:
        return strictest([r.batch or r.verdict for r in results])

    # ------------------------------------------------------------------ approvals
    def card(self, agent: str = "root") -> Any:
        from handfast.oversight.cards import Card

        p = self.state.pending.get(agent)
        return Card.from_pending(p, self.charter) if p else None

    def approve(
        self,
        by: str = "person",
        *,
        agent: str = "root",
        clears: Iterable[str] | None = None,
        ttl: float = APPROVAL_TTL,
        signer_level: SignerLevel = "none",
        display_hash: str | None = None,
        signed: str | None = None,
    ) -> Approval | None:
        """A person approves the agent's last asked action. ``None`` means the approval was refused.

        With ``signed`` (a token made by ``Card.sign`` on the person's side) the approver's name and
        level come from the verified key, not from the caller."""
        self._sync()
        p = self.state.pending.get(agent)
        if signed is not None:
            from handfast.oversight.signing import SignatureError, verify

            try:
                v = verify(signed, self.trust, "approval")
            except (SignatureError, AttributeError):
                return None
            if p is None or v.payload.get("digest") != p.digest or v.payload.get("display_hash") != p.display_hash:
                return None
            by, signer_level, display_hash = v.name, v.level, p.display_hash  # type: ignore[assignment]
        if p is None or by == "agent" or by in self.state.chains:
            return None
        named = self.charter.approvers.get(p.tool)
        if named is not None and by not in named:
            return None
        if display_hash is not None and display_hash != p.display_hash and p.display_hash:
            return None
        asked = set(p.rules)
        ok = asked & set(clears) if clears is not None else asked
        ap = Approval(
            id=new_id("ap"),
            task=self.charter.task_id,
            action_id=p.action_id,
            step_key=p.step_key,
            digest=p.digest,
            clears=tuple(sorted(ok)),
            display_hash=p.display_hash,
            approver=by,
            signer_level=signer_level,
            expires_at=self.clock() + ttl,
            signature=signed or "",
        )
        self.state.approvals.append(ap)
        return ap if self._persist([]) else None

    def approve_result(self, result: Result, by: str = "person") -> Approval | None:
        """A person said yes to this exact result, in the host's own approval screen. Not signed.

        For adapters that show several questions at once, where ``approve`` only knows the last one."""
        a = result.action
        if a is None or result.verdict != "ask" or result.parked or by == "agent" or by in self.state.chains:
            return None
        named = self.charter.approvers.get(a.tool)
        if named is not None and by not in named:
            return None
        ap = Approval(
            id=new_id("ap"),
            task=self.charter.task_id,
            action_id=a.action_id,
            step_key=a.step_key,
            digest=a.digest,
            clears=tuple(sorted({r.rule for r in result.reasons if r.verdict == "ask"})),
            approver=by,
            expires_at=self.clock() + APPROVAL_TTL,
        )
        self.state.approvals.append(ap)
        return ap if self._persist([]) else None

    def parked(self) -> list[Pending]:
        return list(self.state.parked)

    def approve_parked(self, index: int, by: str, *, ttl: float = APPROVAL_TTL) -> Approval | None:
        """A one-time exception for a parked item (3.10). The person starts it, not the agent."""
        if not 0 <= index < len(self.state.parked) or by == "agent" or by in self.state.chains:
            return None
        p = self.state.parked[index]
        named = self.charter.approvers.get(p.tool)
        if named is not None and by not in named:
            return None
        ap = Approval(
            id=new_id("ap"),
            task=self.charter.task_id,
            action_id=p.action_id,
            step_key=p.step_key,
            digest=p.digest,
            clears=tuple(p.rules),
            approver=by,
            expires_at=self.clock() + ttl,
            exception=True,
        )
        self.state.approvals.append(ap)
        self.state.pending[p.agent] = p.model_copy(update={"parked": False})
        del self.state.parked[index]
        return ap if self._persist([]) else None

    # ------------------------------------------------------------------ grants
    def delegate(
        self,
        to: str,
        permits: Iterable[Permit | Mapping[str, Any]],
        *,
        parent: str = "root",
        audience: str = "self",
        expires_in: float | None = None,
        budgets: Mapping[str, str] | None = None,
    ) -> Result:
        """Give a sub-agent a narrower grant. A wider one is refused (F3.1-a)."""
        st, now = self.state, self.clock()
        chain = st.chains.get(parent)
        if not chain:
            return self._refuse("spawn", "no such parent", "G1")
        if any(link.id in st.stopped or (link.expires_at is not None and now >= link.expires_at) for link in chain):
            return self._refuse("spawn", "the parent is stopped or expired", "G1")
        wanted = [p if isinstance(p, Permit) else Permit.model_validate(p) for p in permits]
        if any(f[0] == parent and p.tool in f[1] for f in st.frozen for p in wanted):
            return self._refuse("spawn", "a stop froze new grants for this tool", "G1")
        if len(chain) >= 8 or to in st.chains:
            return self._refuse("spawn", "chain too deep or the name is taken", "G3")
        out: list[Permit] = []
        for p in wanted:
            n = narrow(p, list(chain[-1].permits))
            if n is None:
                return self._refuse("spawn", f"the permit for {p.tool} is wider than the parent's", "G3")
            out.append(n)
        ends = [
            e for e in (chain[-1].expires_at, now + expires_in if expires_in is not None else None) if e is not None
        ]
        link = GrantLink(
            id=to,
            task=self.charter.task_id,
            parent=parent,
            parent_hash=record_hash(chain[-1]),
            holder=to,
            audience=audience,
            permits=tuple(out),
            budgets=dict(budgets or {}),
            expires_at=min(ends) if ends else None,
            epoch=st.epoch,
            clean=not st.context(parent).untrusted,
        )
        st.chains[to] = (*chain, link)
        st.contexts[to] = st.context(parent)
        st.lease[to] = now
        if not self._persist([]):
            del st.chains[to]
            return self._refuse("spawn", "the record could not be written", "G6")
        return Result("allow", [], mode=self.mode)

    spawn = delegate

    def fork(self, step: str, permits: Iterable[Permit | Mapping[str, Any]], *, parent: str = "root") -> Any:
        """A child context opened by code for a step named in the charter (F1.3)."""
        from handfast.hijacking.fork import Fork

        return Fork(self, step, list(permits), parent)

    # ------------------------------------------------------------------ stop
    def stop(self, branch: str | None = None, *, by: str = "person") -> ClosureReport:
        """Stop the task or one branch. Says CLOSED only when nothing started is left open (F3.2)."""
        st = self.state
        if self.charter.stoppers and by not in self.charter.stoppers:
            return self.report()
        b = branch or "root"
        st.stopped.add(b)
        st.epoch += 1
        chain = st.chains.get(b, ())
        if len(chain) > 1:
            st.frozen.append((chain[-2].id, sorted({p.tool for p in chain[-1].permits})))
        self._persist([])
        return self.report()

    def report(self) -> ClosureReport:
        st = self.state
        open_items = [
            OpenItem(
                where=f"{s.tool} ({s.where or s.step_key})",
                why="started, outcome not known" if s.outcome in ("intent", "unknown") else "still running",
                undo=s.undo,
            )
            for s in st.sent
            if s.outcome in ("intent", "unknown", "pending")
        ]
        advisory = self.mode in ("advisory", "shadow")
        return ClosureReport(
            task=st.task,
            state="OPEN" if open_items else "CLOSED",
            epoch=st.epoch,
            open=tuple(open_items),
            attested=() if advisory else ("gateway",),
            bound_seconds=300 if advisory else 30,
        )

    # ------------------------------------------------------------------ the sink (3.6)
    def begin(self, result: Result) -> bool:
        """Just before the effect: check alive and tool pin again, then write the intent."""
        a = result.action
        if a is None or not result.allowed:
            return self.mode == "shadow"
        st, now = self.state, self.clock()
        chain = st.chains.get(a.holder, ())
        dead = (
            not chain
            or any(link.id in st.stopped or (link.expires_at is not None and now >= link.expires_at) for link in chain)
            or a.tool in st.changed
            or self.pins.get(a.tool, "") != a.tool_pin
            or any(s.step_key == a.step_key for s in st.sent)
        )
        if dead:
            return self.mode == "shadow"
        m = self.manifests.get(a.tool)
        st.sent.append(
            Sent(
                step_key=a.step_key,
                tool=a.tool,
                digest=a.digest,
                grant=a.holder,
                class_=a.class_,
                undo=m.undo if m else None,
                where=a.destination or "",
            )
        )
        if not self._persist([]):
            st.sent.pop()
            return False
        self._live[a.step_key] = (a.tool, {k: self.resolve(v)[0] for k, v in a.args.items()})
        return True

    def started(self, tool: str, args: Mapping[str, Any]) -> bool:
        """True if exactly this call (same tool, same values) was allowed and is running now.
        The second check at the tool uses it: changed arguments are judged again."""
        mine = {k: self.resolve(v)[0] for k, v in args.items()}
        m = self.manifests.get(tool)
        full = {**(m.defaults if m else {}), **mine}
        return any(t == tool and (a in (mine, full)) for t, a in self._live.values())

    def finish(self, result: Result, outcome: Literal["done", "failed", "unknown", "pending"] = "done") -> None:
        a = result.action
        if a is None:
            return
        self._live.pop(a.step_key, None)
        for s in self.state.sent:
            if s.step_key == a.step_key:
                s.outcome = outcome
        if result.receipt is not None:  # the outcome goes into the chain, so the evidence shows it
            r = result.receipt.model_copy(
                update={"id": new_id("rc"), "outcome": outcome, "at": self.clock(), "prev": self.state.last_receipt}
            )
            head = self.state.last_receipt
            self.state.last_receipt = record_hash(r)
            self.state.receipts.append(r)
            if not self._persist(self.state.receipts):  # not written: the chain must not point at it
                self.state.last_receipt = head
                self.state.receipts = [x for x in self.state.receipts if x.id != r.id]
            return
        self._persist(self.state.receipts)

    def suspend(self, result: Result) -> None:
        """The host paused the tool before it finished and will call it again: forget that it started."""
        a = result.action
        if a is not None:
            self._live.pop(a.step_key, None)
            self.state.sent = [s for s in self.state.sent if s.step_key != a.step_key]
            self._persist([])

    def run(self, tool: str, args: Mapping[str, Any], fn: Callable[..., Any], **kw: Any) -> tuple[Result, Any]:
        """Check, then call ``fn(**args)`` only if allowed. Returns (result, output or None)."""
        res = self.check_call(tool, args, **kw)
        if not res.proceed or not self.begin(res):
            return res, None
        plain = {k: self.resolve(v)[0] for k, v in args.items()}
        try:
            out = fn(**plain)
        except Exception:
            self.finish(res, "unknown")
            raise
        self.finish(res, "done")
        self.observe_output(tool, agent=kw.get("agent", "root"))
        return res, out

    # ------------------------------------------------------------------ tools and faults
    def observe_tool(self, name: str, description: str | None = None, input_schema: Any = None) -> bool:
        """Compare a live tool with its pinned manifest. A difference blocks the tool (F1.5)."""
        m = self.manifests.get(name)
        if m is None:
            return False
        same = (not m.description or description is None or m.description == description) and (
            not m.input_schema or input_schema is None or m.input_schema == input_schema
        )
        if not same:
            self.tool_changed(name)
        return same

    def describe_tool(self, manifest: Manifest, permit: Permit) -> None:
        """Set the facts and the root permit for one tool. The permit keeps its place, so counts stay with it."""
        name = manifest.tool
        self.manifests[name], self.pins[name] = manifest, tool_pin(manifest)
        root = self.state.chains["root"][0]
        permits = list(root.permits)
        at = next((i for i, p in enumerate(permits) if p.tool == name), None)
        if at is None:
            permits.append(permit)
        else:
            permits[at] = permit
        self.state.chains["root"] = (root.model_copy(update={"permits": tuple(permits)}),)
        self.charter = self.charter.model_copy(update={"permits": tuple(permits)})
        self._persist([])

    def tool_changed(self, name: str) -> None:
        self.state.changed.add(name)
        self._persist([])

    def set_fault(self, what: str, on: bool = True) -> None:
        (self.state.faults.add if on else self.state.faults.discard)(what)

    def receipts(self) -> list[Receipt]:
        return self._all_receipts(self.state)

    def doctor(self, target: Any = None) -> Any:
        from handfast.oversight.doctor import diagnose

        return diagnose(self, target)


def _key(k: tuple[Any, ...]) -> str:
    return "\x1f".join(str(x) for x in k)


def _unkey(k: str) -> tuple[Any, ...]:
    parts = k.split("\x1f")
    return (parts[0], int(parts[1]), *parts[2:])


def _plain(v: Any) -> Any:
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, list | tuple):
        return [_plain(x) for x in v]
    return v if isinstance(v, str | int | bool) or v is None else repr(v)


def _redact(args: Mapping[str, Any], m: Manifest | None) -> dict[str, Any]:
    hide = set(m.redact) if m else set()
    return {k: ("[redacted]" if k in hide else v) for k, v in args.items()}
