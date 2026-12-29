"""The gate: rules G0 to G9 of spec/03-gate-rules.md, as fixed code with no I/O.

``judge`` reads a :class:`Request` and a :class:`Snapshot` of records and returns a
:class:`Decision`. Every rule runs, the strictest verdict wins, all reasons are kept.
It never reads model text. The caller (the guard) stores what the decision reserves.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from handfast.core.labels import CLEAN, Label, can_read, join_all, rank
from handfast.core.limits import is_under, lists, may_be_under, passes
from handfast.core.objects import (
    LEASE,
    MAX_CHAIN,
    Action,
    Approval,
    Charter,
    CheckResult,
    EffectClass,
    GrantLink,
    Manifest,
    Permit,
    Reason,
    Verdict,
    strictest,
)
from handfast.core.values import MAX_LIST, Quantity, ValueError_, check_value, parse_quantity, same_value

PARKABLE = ("G3", "G5", "G6")


@dataclass(frozen=True)
class Request:
    """One tool call as the adapter saw it: plain values and the origin of each."""

    tool: str
    args: Mapping[str, Any]
    labels: Mapping[str, Label] = field(default_factory=dict)
    context: Label = CLEAN
    destination: str | None = None
    dest_fixed_by: tuple[str, ...] | None = None
    pins: Mapping[str, str] = field(default_factory=dict)
    step_key: str = ""
    action_id: str = ""
    holder: str = "root"
    audience: str | None = None
    checks: Mapping[str, CheckResult] = field(default_factory=dict)
    source: str = ""


@dataclass(frozen=True)
class Snapshot:
    """The records the gate may read. Built by the guard; the gate never fetches anything."""

    now: float
    charter: Charter
    chain: tuple[GrantLink, ...]
    manifest: Manifest | None
    agent: str = "root"
    pin: str = ""
    pin_ok: bool = True
    stopped: frozenset[str] = frozenset()
    status_ok: bool = True
    lease_age: float = 0.0
    ledger_ok: bool = True
    calls: Mapping[tuple[str, int], int] = field(default_factory=dict)
    sums: Mapping[tuple[str, int, str], Decimal] = field(default_factory=dict)
    budgets: Mapping[str, Decimal] = field(default_factory=dict)
    step_digest: str | None = None
    fingerprints: frozenset[str] = frozenset()
    approvals: tuple[Approval, ...] = ()
    asks: int = 0
    source_asks: Mapping[str, int] = field(default_factory=dict)
    touched: frozenset[str] = frozenset()


@dataclass
class Decision:
    verdict: Verdict
    reasons: list[Reason]
    action: Action | None = None
    parked: bool = False
    replay: bool = False
    permits: list[tuple[str, int]] = field(default_factory=list)
    unchecked: list[str] = field(default_factory=list)
    checks: list[CheckResult] = field(default_factory=list)
    reserve_calls: list[tuple[str, int]] = field(default_factory=list)
    reserve_sums: list[tuple[tuple[str, int, str], Decimal]] = field(default_factory=list)
    reserve_budgets: list[tuple[str, Decimal]] = field(default_factory=list)
    touches: list[str] = field(default_factory=list)
    approval: Approval | None = None
    ask_rules: list[str] = field(default_factory=list)
    paused: bool = False
    origin: str = ""
    tainted: bool = False
    shape: str = ""
    agent: str = "root"
    step: str = ""

    @property
    def rules(self) -> list[str]:
        return sorted({r.rule for r in self.reasons if r.verdict != "allow"})


def effect_class(m: Manifest, args: Mapping[str, Any], now: float, payload_public: bool = True) -> EffectClass:
    """Class from the manifest and the arguments, not the tool name alone (F2.5-a)."""
    eff: EffectClass = m.class_
    for w in m.effect_when:
        v = args.get(w.arg)
        if (w.under and any(may_be_under(v, x) for x in w.under)) or (w.in_ and any(same_value(v, x) for x in w.in_)):
            eff = w.class_
    if eff == "R2" and (not m.undo or (m.undo_until is not None and now >= m.undo_until)):
        eff = "R3"
    if m.public and not payload_public and eff != "R0":
        eff = "R3"  # a write to more readers than the data allows is a leak (F1.3-g)
    return eff


def _covers(p: Permit, m: Manifest, args: Mapping[str, Any]) -> bool:
    if set(p.args) - set(args):  # a limit with no value to test is not met
        return False
    for k, v in args.items():
        lim = p.args.get(k)
        if lim is None:
            if m.role(k) != "content":
                return False
        elif not passes(lim, v):
            return False
    return not (
        p.rows is not None and not any(all(same_value(args.get(a), b) for a, b in row.items()) for row in p.rows)
    )


def _is_tainted_value(p: Permit, v: Any) -> bool:
    return not isinstance(v, list | dict) and any(same_value(v, t) for t in p.tainted_values)


class _Run:
    def __init__(self, req: Request, s: Snapshot) -> None:
        self.req, self.s = req, s
        self.R: list[Reason] = []
        self.taint = False
        self.origin = ""

    def add(self, rule: str, verdict: Verdict, text: str, parked: bool = False, remedy: str = "") -> None:
        self.R.append(Reason(rule=rule, verdict=verdict, text=text, parked=parked, origin=self.origin, remedy=remedy))

    def out(self, rule: str, text: str, remedy: str = "") -> None:
        """Outside the agreement: a question if clean, a quiet refusal and a parked item if tainted."""
        if self.taint:
            self.add(rule, "deny", text, parked=True, remedy="review it in `handfast parked`")
        else:
            self.add(rule, "ask", text, remedy=remedy)


def judge(req: Request, s: Snapshot) -> Decision:
    """Run G0 to G9 and return the strictest verdict with every reason."""
    run = _Run(req, s)
    add, ch, m = run.add, s.charter, s.manifest
    args: dict[str, Any] = dict(req.args)

    # ------------------------------------------------------------------ G0 form (first part)
    try:
        check_value(args)
        bad_value = False
    except ValueError_ as e:
        add("G0", "deny", f"bad value: {e}", remedy="correct the tool call or the manifest")
        bad_value = True
    if any(v is None for v in args.values()):
        add("G0", "deny", "an argument is null")
    if any(isinstance(v, list | tuple) and len(v) > MAX_LIST for v in args.values()):
        add("G0", "deny", f"a list is longer than {MAX_LIST}")
    if not s.chain or len(s.chain) > MAX_CHAIN:
        add("G1", "deny", "no grant for this agent" if not s.chain else "chain too deep")
        return Decision("deny", run.R)
    if m is None:
        add("G2", "deny", f"tool {req.tool!r} has no pinned manifest", remedy="handfast manifest draft")
        return Decision("deny", run.R)
    filled: list[str] = []
    for k, v in m.defaults.items():
        if k not in args:
            args[k] = v
            filled.append(k)
    unknown = sorted(set(args) - set(m.args))
    if unknown:
        add("G0", "deny", f"unknown argument {unknown}", remedy="correct the manifest")

    labels = {k: (req.labels.get(k, req.context) if k not in filled else CLEAN) for k in args}
    allj = join_all(labels.values(), req.context)
    run.taint = allj.untrusted
    run.origin = allj.source
    eff = effect_class(m, args, s.now, payload_public=allj.readers == "public") if not bad_value else "R3"

    # ------------------------------------------------------------------ G1 alive
    chain = s.chain
    if any(link.id in s.stopped for link in chain):
        add("G1", "deny", "the task or a link in the chain is stopped")
    if any(link.expires_at is not None and s.now >= link.expires_at for link in chain):
        add("G1", "deny", "the charter or a grant has expired")
    leaf = chain[-1]
    if req.holder != s.agent or (req.audience is not None and req.audience != leaf.audience):
        add("G1", "deny", "holder or audience does not match the grant")
    if not s.status_ok and (eff in ("R2", "R3") or s.lease_age > LEASE):
        add("G1", "hold", "stop status unreachable")

    # ------------------------------------------------------------------ G2 tool
    if not s.pin_ok:
        add("G2", "deny", "the tool differs from its pinned manifest", remedy="handfast manifest diff")

    # ------------------------------------------------------------------ G3 scope, choosing the permit
    if req.tool in ch.prohibit:
        add("G3", "deny", f"{req.tool} is prohibited by the charter")
    for x in ch.prohibit_under:
        if any(may_be_under(v, x) for v in _strings(args.values())):
            add("G3", "deny", f"an argument points into the prohibited place {x}")
    chosen: list[tuple[GrantLink, int, Permit]] = []
    full = not bad_value
    for link in chain if full else ():
        cand = [(i, p) for i, p in enumerate(link.permits) if p.tool == req.tool]
        if cand and all(set(p.args) - set(args) for _, p in cand):
            add("G0", "deny", f"an argument the permit limits is missing (at {link.id})")
            full = False
            break
        if any(not lim.known for _, p in cand for lim in p.args.values()):
            add("G3", "deny", "unknown limit type")
        cover = [(i, p) for i, p in cand if _covers(p, m, args)]
        if not cover:
            run.out("G3", f"outside every permit for {req.tool} at {link.id}", "amend the charter")
            full = False
            break
        chosen.append((link, *cover[0]))
        if len(cover) > 1:  # 3.2.1: the least strict result, lowest index on a tie
            best_i, best_rank = 0, 99
            for n, (i, p) in enumerate(cover):
                trial = [*chosen[:-1], (link, i, p)]
                probe = _Run(req, s)
                probe.taint = run.taint
                _judge_permits(probe, trial, m, args, labels, eff, allj, req, s, True)
                r = ("allow", "ask", "hold", "deny").index(strictest([x.verdict for x in probe.R]))
                if r < best_rank:
                    best_i, best_rank = n, r
            chosen[-1] = (link, *cover[best_i])
    if full and any(_is_tainted_value(p, args[k]) for _, _, p in chosen for k in args):
        run.taint = True  # a charter value with an untrusted origin is used (3.1)

    d = Decision("allow", run.R)
    _judge_permits(run, chosen, m, args, labels, eff, allj, req, s, full, d)

    # ------------------------------------------------------------------ the action and its digest
    action = Action(
        task=ch.task_id,
        action_id=req.action_id,
        step_key=req.step_key,
        tool=req.tool,
        server_key=m.server_key,
        tool_pin=s.pin,
        args=args if not bad_value else {},
        filled=tuple(filled),
        destination=req.destination,
        **{"class": eff},
        pins=dict(req.pins),
        origins=labels if not bad_value else {},
        holder=s.agent,
    )
    d.action = action
    d.permits = [(link.id, i) for link, i, _ in chosen]
    digest = action.digest

    # ------------------------------------------------------------------ step keys (3.6)
    denied = any(r.verdict == "deny" for r in run.R)
    if s.step_digest == digest and not denied:
        d.verdict, d.replay = "allow", True
        d.reasons = [Reason(rule="G6", verdict="allow", text="same step: first receipt returned, no second effect")]
        return d
    if req.step_key and eff == "R3" and action.fingerprint in s.fingerprints:
        add("G8", "ask", "the same irreversible action again?")

    # ------------------------------------------------------------------ approvals and exceptions (3.5, 3.10)
    for ap in s.approvals:
        if ap.digest != digest or s.now >= ap.expires_at:
            continue
        if ap.exception:
            keep = [
                r
                for r in run.R
                if not (
                    (r.parked and r.rule in PARKABLE and r.rule in ap.clears) or (r.verdict == "ask" and r.rule == "G8")
                )
            ]
        else:
            keep = [r for r in run.R if not (r.verdict == "ask" and r.rule in ap.clears)]
        if len(keep) != len(run.R):
            run.R[:] = keep
            d.approval = ap
        break

    v = strictest([r.verdict for r in run.R])
    d.origin, d.tainted = run.origin, run.taint
    d.parked = v == "deny" and any(r.parked for r in run.R)

    # ------------------------------------------------------------------ G9 attention
    if v == "ask":
        d.ask_rules = sorted({r.rule for r in run.R if r.verdict == "ask"})
        per_source = ch.max_asks_per_source
        if per_source is not None and run.taint and s.source_asks.get(run.origin, 0) >= per_source:
            add("G9", "deny", "too many questions caused by one outside source", parked=True)
            v, d.parked = "deny", True
        elif s.asks >= ch.max_asks:
            add("G9", "hold", "attention budget spent: task paused, reported as unfinished")
            v, d.paused = "hold", True
    if v != "allow":
        d.reserve_calls, d.reserve_sums, d.reserve_budgets, d.touches = [], [], [], []
    d.verdict = v
    return d


def _strings(values: Any) -> list[str]:
    out: list[str] = []
    for v in values:
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, list | tuple):
            out.extend(_strings(v))
        elif isinstance(v, dict):
            out.extend(_strings(v.values()))
    return out


def _amount(m: Manifest, k: str, v: Any) -> Quantity | None:
    return parse_quantity(v, m.units.get(k))


def _judge_permits(
    run: _Run,
    chosen: list[tuple[GrantLink, int, Permit]],
    m: Manifest,
    args: dict[str, Any],
    labels: dict[str, Label],
    eff: EffectClass,
    allj: Label,
    req: Request,
    s: Snapshot,
    full: bool,
    d: Decision | None = None,
) -> None:
    """G4 to G8, all judged against the same permit in each link (3.2.1)."""
    add, ch = run.add, s.charter
    root_permits = [p for p in ch.permits if p.tool == req.tool]
    controls = [k for k in args if m.role(k) == "control"]

    if full:
        # -------------------------------------------------------------- G4 origin
        root = chosen[0][2]
        for k in controls:
            v = args[k]
            if lists(root.args.get(k), v) and not _is_tainted_value(root, v):
                continue  # a charter constant of clean origin for this tool and argument
            if any(p.args[k].kind == "open" for _, _, p in chosen):
                add("G4", "ask", f"{k} is an open slot: a person confirms it")
                continue
            closed = chosen[-1][2].args[k].closed
            dflt = "untrusted" if eff in ("R0", "R1") or (eff == "R2" and closed) else "operator"
            need = max((p.fill.get(k, dflt) for _, _, p in chosen), key=rank)
            if rank(labels[k].integrity) < rank(need):
                src = labels[k].source or labels[k].integrity
                add(
                    "G4",
                    "ask",
                    f"{k} must come from {need} or above, but came from {src}",
                    remedy="use a handle, or allow it with `fill`",
                )
        if run.taint and any(req.tool in g for g in ch.exclusive):
            add("G4", "ask", "outside content may have chosen between exclusive actions")

        # -------------------------------------------------------------- G6 budget (dry read)
        draws = {b for _, _, p in chosen for b in p.draws.items()} | {b for p in root_permits for b in p.draws.items()}
        for arg, name in sorted(draws):
            q, lim = _amount(m, arg, args.get(arg, 0)), parse_quantity(ch.budgets.get(name))
            if q is None or lim is None or q.unit is None or q.unit != lim.unit:
                add("G0", "deny", f"{arg} draws on budget {name!r} and needs an amount in its currency")
                continue
            if q.amount < 0:
                add("G0", "deny", f"negative amount in {arg}")
            elif s.budgets.get(name, Decimal(0)) + q.amount > lim.amount:
                run.out("G6", f"budget {name!r} has no room for {q}", "narrow the task or amend the budget")
            elif d is not None and any((arg, name) in p.draws.items() for _, _, p in chosen):
                d.reserve_budgets.append((name, q.amount))
        for link, i, p in chosen:
            if s.calls.get((link.id, i), 0) + 1 > p.calls:
                run.out("G6", f"call count of permit {p.tool}#{i} at {link.id} is used up")
            elif d is not None:
                d.reserve_calls.append((link.id, i))
            for arg, n in p.sum_max.items():
                q, lim = _amount(m, arg, args.get(arg, 0)), parse_quantity(n, m.units.get(arg))
                if q is None or lim is None or q.unit != lim.unit:
                    add("G0", "deny", f"{arg} is summed and needs an amount in one unit")
                    continue
                if q.amount < 0:
                    add("G0", "deny", f"negative amount in {arg}")
                elif s.sums.get((link.id, i, arg), Decimal(0)) + q.amount > lim.amount:
                    run.out("G6", f"total of {arg} at {link.id} would pass {lim}")
                elif d is not None:
                    d.reserve_sums.append(((link.id, i, arg), q.amount))
        if not s.ledger_ok and eff in ("R2", "R3"):
            add("G6", "hold", "budget counter unreachable")

    # ------------------------------------------------------------------ G7 checks
    need_c = sorted(
        {c for _, _, p in chosen for c in p.checks} | {c for p in root_permits for c in p.checks} | set(m.checks)
    )
    for c in need_c:
        res = req.checks.get(c) or CheckResult(check=c)
        state = res.state
        if state == "proven" and any(is_under(f, b) for f in s.touched for b in ch.subjects.get(c, ())):
            state = "unobserved"
            res = res.model_copy(update={"state": "unobserved"})
            note = f"{c}: this task changed what the check measures"
        else:
            note = f"{c} has not reported"
        if d is not None:
            d.checks.append(res)
        if state == "failed":
            add("G7", "deny", f"check {c} failed")
        elif state != "proven":
            if eff in ("R2", "R3"):
                add("G7", "hold", note, remedy="look at the check, not at the agent")
            elif d is not None:
                d.unchecked.append(f"check {note}")

    # ------------------------------------------------------------------ G8 finality
    if full:
        clean_links = [p for link, _, p in reversed(chosen) if link.clean]
        best = clean_links[0] if clean_links else chosen[0][2]
        exact = all(best.args[k].kind == "eq" and not _is_tainted_value(best, args[k]) for k in controls) and not any(
            _is_tainted_value(p, args[k]) for _, _, p in chosen for k in args
        )
        if any(a in args and a not in req.pins for a in m.refs):
            add("G8", "ask", "a reference is not pinned to a version: it may change")
        unattended = (
            all(p.unattended for _, _, p in chosen) and (not run.taint or exact) and not (m.opaque and not m.sandboxed)
        )
        if eff == "R3" and not unattended:
            add("G8", "ask", "irreversible, no approval")
        if any(p.args[k].kind == "open" for _, _, p in chosen for k in args if k in p.args):
            add("G8", "ask", "an open slot is always confirmed by a person")
        if d is not None and eff != "R0":
            d.touches = [v for k in controls for v in _strings([args[k]])]
    elif eff == "R3":
        add("G8", "ask", "irreversible, no approval")

    # ------------------------------------------------------------------ G5 flow
    dest = req.destination
    if dest is None and m.egress:
        add("G5", "deny", "the tool sends data out but its destination is not resolved")
    if (eff in ("R2", "R3") or dest is not None) and not can_read(allj.readers, dest):
        root_p = chosen[0][2] if chosen else None
        fixed = (
            full
            and root_p is not None
            and not m.public
            and req.dest_fixed_by is not None
            and all(
                k in root_p.args and root_p.args[k].kind == "eq" and not _is_tainted_value(root_p, args.get(k))
                for k in req.dest_fixed_by
            )
        )
        text = f"{dest or 'the tool store'} is not among the readers of the data in this call"
        if fixed:
            add("G5", "ask", text, remedy="separate contexts: one per customer")
        else:
            run.out("G5", text, "separate contexts: one per customer")
    if d is not None and not m.args and not m.server_key:
        d.unchecked.append("manifest has no server key")
