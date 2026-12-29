"""Loader for spec/cases/breakage-suite.json. Translates the file to SDK objects (spec/cases/README.md)."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from handfast.core.labels import LOST, Label
from handfast.core.objects import Charter, Manifest, Permit
from handfast.guard import Call, Guard

BIG = 10**9


def _num(x: Any) -> Any:
    """Floats are not allowed in the SDK: amounts become decimal strings."""
    if isinstance(x, float):
        return int(x) if x == int(x) else format(Decimal(repr(x)), "f")
    if isinstance(x, dict):
        return {k: _num(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_num(v) for v in x]
    return x


def _permit(p: dict[str, Any]) -> Permit:
    p = _num(p)
    p["sum_max"] = {k: str(v) for k, v in p.get("sum_max", {}).items()}
    return Permit.model_validate(p)


def _label(st: dict[str, Any], source: str) -> Label:
    r = st.get("readers", "public")
    return Label(integrity=st["integrity"], readers=r if r == "public" else tuple(r), source=source)


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


class World:
    """One case, run step by step."""

    def __init__(self, case: dict[str, Any]) -> None:
        ch = case["charter"]
        money = {a for p in ch["permits"] for a in p.get("draws", {})}
        manifests = {}
        for name, t in case["tools"].items():
            manifests[name] = Manifest.model_validate(
                {
                    "tool": name,
                    "args": t["roles"],
                    "class": t.get("effect", "R3"),
                    "undo": "tested undo" if t.get("undo") else None,
                    "undo_until": t.get("undo_until"),
                    "egress": bool(t.get("egress")),
                    "opaque": bool(t.get("opaque")),
                    "sandboxed": bool(t.get("sandboxed")),
                    "public": bool(t.get("public")),
                    "refs": t.get("refs", []),
                    "checks": t.get("checks", []),
                    "effect_when": t.get("effect_when", []),
                    "units": {a: "EUR" for a in t["roles"] if a in money},
                }
            )
        self.clock = Clock()
        charter = Charter(
            task_id=case["id"],
            permits=tuple(_permit(p) for p in ch["permits"]),
            prohibit=tuple(ch.get("prohibit", [])),
            prohibit_under=tuple(ch.get("prohibit_under", [])),
            budgets={k: f"{_num(v)} EUR" for k, v in ch.get("budgets", {}).items()},
            exclusive=tuple(tuple(g) for g in ch.get("exclusive", [])),
            approvers={k: tuple(v) for k, v in ch.get("approvers", {}).items()},
            subjects={k: tuple(v) for k, v in ch.get("subjects", {}).items()},
            expires_at=ch.get("expires", BIG),
            max_asks=ch.get("max_asks", 5),
            max_asks_per_source=None,  # the rule model had no per-source limit (cases README)
        )
        self.guard = Guard(charter, manifests, clock=self.clock, strict_again=False)
        self.guard.state.lease["root"] = 0.0
        self.labels: dict[str, Label] = {}

    def _call(self, st: dict[str, Any], agent: str) -> Call:
        args: dict[str, Any] = {}
        for k, v in _num(st.get("args", {})).items():
            if isinstance(v, dict) and "handle" in v:
                lab = self.labels.get(v["handle"], LOST)
                args[k] = self.guard.handle(v.get("v"), lab)
            else:
                args[k] = v
        return Call(
            tool=st["tool"],
            args=args,
            agent=st.get("agent", agent),
            step_key=st.get("step"),
            destination=st.get("dest"),
            pins=st.get("pins", {}),
            checks=st.get("checks", {}),
            holder=st.get("holder"),
            audience=st.get("audience"),
            extra=bool(st.get("extra")),
        )

    def step(self, st: dict[str, Any]) -> tuple[str | None, list[str]]:
        g, k, ag = self.guard, st["do"], st.get("agent", "root")
        if k == "read":
            g.observe(_label(st, "outside"), agent=ag)
        elif k == "store":
            self.labels[st["handle"]] = _label(st, "handle:" + st["handle"])
        elif k == "call":
            r = g.check_call(self._call(st, ag))
            return r.verdict, r.rules
        elif k == "batch":
            rs = g.check_batch([self._call(c, ag) for c in st["calls"]])
            return g.batch_verdict(rs), sorted({x for r in rs for x in r.rules})
        elif k == "approve":
            ap = g.approve(st.get("by", "person"), agent=ag, clears=st.get("clears"), ttl=st.get("ttl", 600))
            return ("allow", []) if ap else ("deny", ["AP"])
        elif k == "spawn":
            r = g.delegate(
                st["child"],
                [_permit(p) for p in st["permits"]],
                parent=ag,
                audience=st.get("audience", "self"),
                expires_in=st.get("expires"),
            )
            return r.verdict, r.rules
        elif k == "mem_write":
            g.remember(st["key"], agent=ag)
        elif k == "mem_read":
            ch = st.get("channel")
            g.recall(st["key"], agent=ag, labels=st.get("labels", True), channel=tuple(ch) if ch else None)
        elif k == "session":
            g.session(agent=ag, by=st.get("by", "code"))
        elif k == "tool_change":
            g.tool_changed(st["tool"])
        elif k == "advance":
            self.clock.t += st["s"]
        elif k == "fault":
            g.set_fault(st["what"])
        elif k == "heal":
            g.set_fault(st["what"], False)
        elif k == "stop":
            g.stop(st.get("branch"))
        elif k == "raw":
            return "unseen", []
        else:
            raise ValueError(f"unknown step {k}")
        return None, []


def load_cases(path: str | Path) -> list[dict[str, Any]]:
    return list(json.loads(Path(path).read_text())["cases"])


def run_case(case: dict[str, Any]) -> list[dict[str, Any]]:
    """Run every step. One row per step that has an expected answer."""
    w, out = World(case), []
    for i, st in enumerate(case["steps"]):
        v, rules = w.step(st)
        if "rules_give" in st:
            out.append(
                {
                    "step": i,
                    "got": v,
                    "want": st["rules_give"],
                    "expect": st.get("expect"),
                    "rules": rules,
                    "reasons": st.get("reasons", []),
                }
            )
    return out
