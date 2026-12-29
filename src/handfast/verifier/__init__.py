"""The verifier: a service checks an envelope itself, with the same fixed rules (7.2, 8.10).

It never trusts the sender's verdict. It recomputes the digest from the call as received,
checks the grant chain from root to leaf, and refuses anything it cannot check.
"""

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal

from joserfc import jws
from joserfc.jwk import OKPKey

from handfast.authorization.tokens import GrantError, check_chain
from handfast.core.canonical import action_digest
from handfast.core.labels import IntegrityName, cap, rank
from handfast.core.limits import lists, passes
from handfast.core.objects import GrantLink, Manifest, Permit
from handfast.core.values import check_value, parse_quantity, same_value
from handfast.oversight.signing import ALG, SignatureError, Trust, verify
from handfast.profiles.envelope import VERSION, read_labels

MAX_LIFE = 300
STEP_DONE = "this step was already carried out"
MAX_CALLS = 10  # 3.x default when a permit names no number


class _Refused(Exception):
    pass


@dataclass(frozen=True)
class Outcome:
    ok: bool
    rule: str = ""
    reason: str = ""  # for the developer and the receipt, never for the model
    body: dict[str, Any] = field(default_factory=dict)
    links: tuple[GrantLink, ...] = ()
    duties: tuple[dict[str, str], ...] = ()
    replay: bool = False

    @property
    def message(self) -> str:
        return "" if self.ok else "This action was not carried out."


class Nonces:
    """Numbers used once. With a file path the record is durable and shared by all copies."""

    def __init__(self, path: str | None = None) -> None:
        self.db = sqlite3.connect(path or ":memory:", isolation_level=None, check_same_thread=False)
        self.db.execute(
            "create table if not exists nonce (task text, nonce text, exp integer, primary key (task, nonce))"
        )

        self.db.execute("create table if not exists step (task text, step text, primary key (task, step))")
        self.db.execute(
            "create table if not exists used (task text, permit text, calls integer, primary key (task, permit))"
        )
        self.db.execute(
            "create table if not exists total (task text, name text, amount text, primary key (task, name))"
        )

    def use(self, task: str, nonce: str, exp: int) -> bool:
        try:
            self.db.execute("insert into nonce values (?, ?, ?)", (task, nonce, exp))
            return True
        except sqlite3.Error:
            return False

    def seen(self, task: str, nonce: str) -> bool:
        return self.db.execute("select 1 from nonce where task=? and nonce=?", (task, nonce)).fetchone() is not None

    def seen_step(self, task: str, step: str) -> bool:
        return self.db.execute("select 1 from step where task=? and step=?", (task, step)).fetchone() is not None

    def calls(self, task: str, permit: str) -> int:
        row = self.db.execute("select calls from used where task=? and permit=?", (task, permit)).fetchone()
        return int(row[0]) if row else 0

    def total(self, task: str, name: str) -> Decimal:
        row = self.db.execute("select amount from total where task=? and name=?", (task, name)).fetchone()
        return Decimal(row[0]) if row else Decimal(0)

    def claim(self, task: str, step: str, permits: dict[str, int], sums: dict[str, tuple[Decimal, Decimal]]) -> str:
        """The step, the call counts and the sums in one transaction: all are written or none.

        The limits are tested again inside the transaction, so two requests at the same moment
        cannot both take the last call. Returns "ok" or the reason."""
        try:
            self.db.execute("begin immediate")
        except sqlite3.Error:
            return "the record could not be written"
        try:
            if self.seen_step(task, step):
                raise _Refused(STEP_DONE)
            self.db.execute("insert into step values (?, ?)", (task, step))
            for p, most in permits.items():
                if self.calls(task, p) >= most:
                    raise _Refused("no call left for this tool")
                self.db.execute(
                    "insert into used values (?, ?, 1) on conflict(task, permit) do update set calls = calls + 1",
                    (task, p),
                )
            for name, (amount, limit) in sums.items():
                new = self.total(task, name) + amount
                if new > limit:
                    raise _Refused("not enough left")
                self.db.execute(
                    "insert into total values (?, ?, ?) on conflict(task, name) do update set amount = excluded.amount",
                    (task, name, str(new)),
                )
            self.db.execute("commit")
            return "ok"
        except _Refused as e:
            self.db.execute("rollback")
            return str(e)
        except Exception:
            self.db.execute("rollback")
            return "the record could not be written"


class Verifier:
    def __init__(
        self,
        audience: str,
        accepted_issuers: Trust,
        *,
        status: Callable[[str], bool] | None = None,
        uses: str | Nonces | None = None,
        missing: Literal["deny", "pass"] = "deny",
        approvers: Trust | None = None,
        manifests: Mapping[str, Any] | None = None,
        checks: Mapping[str, Callable[[str, Mapping[str, Any]], bool]] | None = None,
        ceiling: IntegrityName = "principal",
        clock: Callable[[], float] = time.time,
    ) -> None:
        from handfast.guard import load_manifests

        self.manifests = load_manifests(manifests)  # this side's own view of its tools
        self.checks = dict(checks or {})
        self.audience, self.issuers, self.status, self.missing = audience, accepted_issuers, status, missing
        self.approvers = approvers or accepted_issuers
        self.nonces = uses if isinstance(uses, Nonces) else Nonces(uses.removeprefix("sqlite:///") if uses else None)
        self.ceiling: IntegrityName = ceiling  # the most this side believes a sender's label
        self.clock = clock

    def check(self, token: str | None, tool: str, args: Mapping[str, Any] | None) -> Outcome:
        """Never raises: any failure is a refusal."""
        try:
            return self._check(token, tool, dict(args or {}))
        except (GrantError, SignatureError) as e:
            return Outcome(False, "G1", str(e))
        except Exception as e:
            return Outcome(False, "G0", f"the envelope could not be checked ({type(e).__name__})")

    def _check(self, token: str | None, tool: str, args: dict[str, Any]) -> Outcome:
        if not token:
            if self.missing == "pass":
                return Outcome(True, reason="no envelope; this server accepts calls without one")
            return Outcome(False, "G1", "no envelope")
        now = self.clock()
        raw = jws.extract_compact(token.encode())
        if raw.protected.get("typ") != "handfast-envelope+jws" or raw.protected.get("alg") != ALG:
            return Outcome(False, "G0", "wrong kind of token")
        body = json.loads(raw.payload)
        if str(body.get("v", "")).split(".")[0] != VERSION.split(".")[0]:
            return Outcome(False, "G0", "unknown version")
        links, holder_key = check_chain(list(body["grants"]), self.issuers, now)
        jws.deserialize_compact(token, OKPKey.import_key(holder_key), algorithms=[ALG])  # raises if not the holder
        if body["aud"] != self.audience or any(x.audience not in ("self", self.audience) for x in links):
            return Outcome(False, "G1", "the envelope is for another audience")
        if not (body["iat"] - 5 <= now < body["exp"]) or body["exp"] - body["iat"] > MAX_LIFE:
            return Outcome(False, "G1", "the envelope is not current")
        act = body["action"]
        if any(link.task != body["task"] for link in links) or act["tool"] != tool:
            return Outcome(False, "G2", "the envelope is for another task or tool")
        check_value(args)
        digest = action_digest(
            {
                "task": body["task"],
                "action_id": act["id"],
                "step_key": act["step"],
                "tool": tool,
                "server_key": act.get("server_key", ""),
                "tool_pin": act.get("tool_pin", ""),
                "args": args,
                "filled": list(act.get("filled", [])),
                "destination": act.get("destination"),
                "class": act["class"],
                "pins": act.get("pins", {}),
            }
        )
        if digest != act["digest"]:
            return Outcome(False, "G0", "the call as received is not the action that was signed")
        # The class is this side's own (its manifest), never lower than that; an unknown tool is the strictest.
        m = self.manifests.get(tool)
        cls = max(m.class_ if m else "R3", act["class"])
        task = body["task"]
        if self.nonces.seen(task, body["nonce"]):
            return Outcome(False, "G1", "this envelope was used before")
        if self.nonces.seen_step(task, act["step"]):
            return Outcome(False, "G6", "this step was already carried out", replay=True)
        unattended = True
        used: dict[str, int] = {}
        sums: dict[str, tuple[Decimal, Decimal]] = {}
        need: set[str] = set(m.checks) if m else set()
        chosen: list[tuple[GrantLink, Permit]] = []
        for link in links:  # every link must allow this exact call, and have a call left
            fits = [(i, p) for i, p in enumerate(link.permits) if p.tool == tool and self._fits(p, m, args)]
            if not fits:
                return Outcome(False, "G3", f"grant {link.id} does not allow this call")
            shared = "a shared budget cannot be checked on this side"
            # as the local gate: at the root every draw for this tool counts, below it only a permit that fits
            wide = [p for p in link.permits if p.tool == tool] if link is links[0] else [p for _, p in fits]
            if any(p.draws for p in wide):
                return Outcome(False, "G6", shared)
            pick, why = None, f"grant {link.id} has no call left for this tool"
            for i, p in fits:  # the first permit that still has a call and enough left
                if self.nonces.calls(task, f"{link.id}#{i}") >= self._max_calls(p):
                    continue
                mine: dict[str, tuple[Decimal, Decimal]] = {}
                for arg, limit in p.sum_max.items():
                    unit = m.units.get(arg) if m else None
                    q, lim = parse_quantity(args.get(arg, 0), unit), parse_quantity(limit, unit)
                    if q is None or lim is None or q.unit != lim.unit or q.amount < 0:
                        return Outcome(False, "G0", f"{arg} is summed and needs an amount in one unit")
                    if self.nonces.total(task, f"{link.id}#{i}:{arg}") + q.amount > lim.amount:
                        why = f"grant {link.id} has not enough left for {arg}"
                        break
                    mine[f"{link.id}#{i}:{arg}"] = (q.amount, lim.amount)
                else:
                    pick = (i, p)
                    break
            if pick is None:
                return Outcome(False, "G6", why)
            i, p = pick
            chosen.append((link, p))
            used[f"{link.id}#{i}"] = self._max_calls(p)
            sums.update(mine)
            need |= set(p.checks)
            unattended = unattended and p.unattended
        for name in sorted(need):
            runner = self.checks.get(name)
            if runner is None or runner(tool, args) is not True:
                return Outcome(False, "G7", f"the check {name} is not proven on this side")
        if cls == "R3" and self.status is None:
            return Outcome(False, "G1", "an irreversible action needs an online stop check, and none is set up")
        rule, why = self._origin(body, m, cls, args, chosen)
        if not rule and cls == "R3" and not unattended:
            rule, why = "G8", "irreversible, no approval"
        if rule:  # only a person's approval of this exact action clears it
            ap = body.get("approval")
            if not ap:
                return Outcome(False, rule, why)
            if verify(ap, self.approvers, "approval").payload.get("digest") != digest:
                return Outcome(False, "G8", "the approval is for another action")
        if self.status is not None and not self.status(task):
            return Outcome(False, "G1", "the task was stopped")
        if not self.nonces.use(task, body["nonce"], body["exp"]):
            return Outcome(False, "G1", "this envelope was used before")
        claimed = self.nonces.claim(task, act["step"], used, sums)
        if claimed != "ok":
            return Outcome(False, "G6", claimed, replay=claimed == STEP_DONE)
        duties = tuple({**d, "state": "unobserved"} for d in body.get("duties", []))
        return Outcome(True, body=body, links=tuple(links), duties=duties)

    def _origin(
        self,
        body: Mapping[str, Any],
        m: Manifest | None,
        cls: str,
        args: Mapping[str, Any],
        chosen: list[tuple[GrantLink, Permit]],
    ) -> tuple[str, str]:
        """G4 and the origin part of G8, as the local gate judges them, on the labels in the envelope.

        A label is the holder's signed claim. It can only make this side stricter: a missing or
        unreadable label counts as untrusted, and none counts above ``ceiling``."""
        labels = {k: cap(lab, self.ceiling) for k, lab in read_labels(body, args).items()}
        permits = [p for _, p in chosen]
        root = permits[0]

        def from_outside(p: Permit, v: Any) -> bool:
            return not isinstance(v, list | dict) and any(same_value(v, t) for t in p.tainted_values)

        controls = [k for k in args if m is None or m.role(k) == "control"]
        for k in controls:
            if lists(root.args.get(k), args[k]) and not from_outside(root, args[k]):
                continue  # the person named this very value
            if any(p.args[k].kind == "open" for p in permits):
                return "G4", f"{k} is an open slot: a person confirms it"
            closed = permits[-1].args[k].closed
            default: IntegrityName = "untrusted" if cls in ("R0", "R1") or (cls == "R2" and closed) else "operator"
            need = max((p.fill.get(k, default) for p in permits), key=rank)
            if rank(labels[k].integrity) < rank(need):
                return "G4", f"{k} must come from {need} or above, but came from {labels[k].source or 'outside'}"
        outside = any(from_outside(p, v) for p in permits for v in args.values())
        if cls == "R3" and (outside or any(lab.untrusted for lab in labels.values())):
            best = next((p for link, p in reversed(chosen) if link.clean), root)
            if outside or any(best.args[k].kind != "eq" for k in controls):
                return "G8", "irreversible, shaped by outside content, no approval"
        return "", ""

    @staticmethod
    def _max_calls(p: Permit) -> int:
        return p.max_calls if p.max_calls is not None else MAX_CALLS

    @staticmethod
    def _fits(p: Permit, m: Manifest | None, args: Mapping[str, Any]) -> bool:
        """As the local gate: every limit has a value that passes; an unlisted value must be plain content."""
        if set(p.args) - set(args):
            return False
        for k, val in args.items():
            lim = p.args.get(k)
            if lim is None:
                if m is None or m.role(k) != "content":
                    return False
            elif not passes(lim, val):
                return False
        return True


__all__ = ["Nonces", "Outcome", "Verifier"]
