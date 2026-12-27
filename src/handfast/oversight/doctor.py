"""The doctor: says which mode a setup really reaches, and what is missing (F2.9, 08 usage guide)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from handfast.guard import Guard

ORDER = ("shadow", "advisory", "enforced", "federated")


class DoctorError(RuntimeError):
    pass


@dataclass
class Diagnosis:
    mode: str
    findings: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def require(self, min_mode: str = "advisory") -> Diagnosis:
        if ORDER.index(self.mode) < ORDER.index(min_mode) or self.findings:
            raise DoctorError(f"mode {self.mode}, wanted {min_mode}: " + "; ".join(self.findings or ["mode too low"]))
        return self

    def __str__(self) -> str:
        lines = [f"mode reached: {self.mode}"]
        lines += [f"  problem: {f}" for f in self.findings] + [f"  note: {w}" for w in self.warnings]
        return "\n".join(lines)


def _tool_names(target: Any) -> list[str] | None:
    """Best effort: tool names of a LangGraph agent, an ADK app or agent, or a list of tools."""
    if target is None:
        return None
    tools = target if isinstance(target, list | tuple) else None
    if tools is None:
        agent = getattr(target, "root_agent", target)
        tools = getattr(agent, "tools", None)
    if tools is None:
        return None
    return [str(getattr(t, "name", getattr(t, "__name__", t))) for t in tools]


def diagnose(guard: Guard, target: Any = None) -> Diagnosis:
    d = Diagnosis(mode=guard.mode)
    if guard.mode in ("enforced", "federated") and guard.writer == "in_process":
        d.mode = "advisory"
        d.warnings.append(
            "no gateway holds the credentials: this is advisory mode, hostile code in the process can bypass it"
        )
    if not getattr(guard.store, "durable", False):
        d.warnings.append("records are kept in memory only and are lost at exit")
    if not guard.charter.permits:
        d.findings.append("the charter has no permits: every call would be refused or asked")
    for p in guard.charter.permits:
        m = guard.manifests.get(p.tool)
        if m is None:
            d.findings.append(f"permit for {p.tool} has no manifest")
            continue
        for c in (*p.checks, *m.checks):
            if c not in guard.runners:
                d.warnings.append(f"check {c!r} has no runner: {p.tool} will hold")
        for a in p.args:
            if a not in m.args:
                d.findings.append(f"permit for {p.tool} limits {a!r}, which the manifest does not know")
    names = _tool_names(target)
    for n in names or []:
        if n not in guard.manifests:
            d.warnings.append(f"tool {n!r} has no manifest: its calls are refused (G2)")
    return d
