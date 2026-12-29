"""A charter before the person signs it: open questions in fixed wording, and a plain explanation (F2.1)."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

from handfast.core.canonical import new_id
from handfast.core.objects import Charter as _Charter
from handfast.core.objects import Manifest, Permit

_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def seconds(text: str | int | float) -> int:
    """'24h', '5m', '10s' or a number of seconds."""
    if isinstance(text, int | float):
        return int(text)
    m = re.fullmatch(r"(\d+)([smhd])", text.strip())
    if not m:
        raise ValueError(f"not a duration: {text!r} (write 30s, 5m, 24h or 7d)")
    return int(m.group(1)) * _UNITS[m.group(2)]


@dataclass(frozen=True)
class Question:
    id: str
    text: str
    weight: int


@dataclass
class Draft:
    charter: Charter
    tools: dict[str, Manifest] = field(default_factory=dict)
    answers: dict[str, Any] = field(default_factory=dict)

    def open_questions(self, limit: int = 3) -> list[Question]:
        """The worst gaps first. The wording is fixed; no model writes it."""
        qs: list[Question] = []
        c = self.charter
        if c.expires_at is None:
            qs.append(Question("expires", "Until when may the agent act on this?", 90))
        for i, p in enumerate(c.permits):
            m = self.tools.get(p.tool)
            cls = m.class_ if m else "R3"
            pid = f"{p.tool}#{i + 1}"
            if m is None and self.tools:
                qs.append(Question(f"{pid}:manifest", f"{p.tool} has no reviewed description. Allow it anyway?", 100))
            if cls in ("R2", "R3") and p.max_calls is None:
                qs.append(Question(f"{pid}:max_calls", f"How many times may the agent use {p.tool}?", 80))
            for a, lim in p.args.items():
                if lim.kind == "any" and cls in ("R2", "R3") and (m is None or m.role(a) == "control"):
                    qs.append(
                        Question(f"{pid}:{a}", f"{p.tool}: any value is allowed for {a}. Which values exactly?", 70)
                    )
            if p.unattended and (p.max_calls is None or c.expires_at is None):
                qs.append(
                    Question(f"{pid}:unattended", f"{p.tool} runs without asking. It needs a count and an end.", 95)
                )
        qs = [q for q in qs if q.id not in self.answers]
        return sorted(qs, key=lambda q: -q.weight)[:limit]

    def answer(self, qid: str, value: Any) -> None:
        self.answers[qid] = value
        c = self.charter
        if qid == "expires":
            self.charter = c.model_copy(update={"expires_at": int(time.time()) + seconds(value)})
            return
        pid, _, what = qid.partition(":")
        idx = int(pid.rsplit("#", 1)[1]) - 1
        p = c.permits[idx]
        if what == "max_calls":
            p = p.model_copy(update={"max_calls": int(value)})
        elif what in p.args:
            p = Permit.model_validate(
                {**p.to_wire(), "args": {**{k: v.to_wire() for k, v in p.args.items()}, what: value}}
            )
        permits = (*c.permits[:idx], p, *c.permits[idx + 1 :])
        self.charter = c.model_copy(update={"permits": permits})

    def explain(self) -> str:
        c = self.charter
        lines = [f"Goal: {c.goal or '(none given)'}"]
        for p in c.permits:
            limits = ", ".join(f"{a} {lim.describe()}" for a, lim in p.args.items()) or "no argument limits"
            n = f"{p.max_calls} time(s)" if p.max_calls is not None else f"{p.calls} time(s) (default)"
            ask = "without asking" if p.unattended else "asks first when it cannot be undone"
            lines.append(f"May use {p.tool}: {limits}; {n}; {ask}.")
        for k, v in c.budgets.items():
            lines.append(f"In total at most {v} for {k}.")
        for t in c.prohibit:
            lines.append(f"Never: {t}.")
        for t in c.prohibit_under:
            lines.append(f"Never touch anything under {t}.")
        lines.append(f"Ends: {c.expires_at}." if c.expires_at else "Ends: no end set (default: asks).")
        lines.append(
            f"At most {c.max_asks} questions to you (default)."
            if c.max_asks == 5
            else f"At most {c.max_asks} questions."
        )
        return "\n".join(lines)

    def sign(self, signer: Any = None) -> Charter:
        """With a signer the charter carries a signature. Without one it is unsigned, which the doctor reports."""
        c = self.charter
        if signer is None:
            return c
        c = c.model_copy(update={"signed_by": signer.name, "signer_level": signer.level})
        return c.model_copy(update={"signature": signer.sign(c.signing_body(), "charter")})


class Charter(_Charter):
    """The charter, with the helper that starts a draft."""

    @classmethod
    def draft(
        cls,
        goal: str = "",
        permits: Any = (),
        *,
        tools: Any = None,
        expires_in: str | int | None = None,
        task_id: str | None = None,
        **more: Any,
    ) -> Draft:
        """Start a charter. Ask the draft's open questions, then ``sign`` it."""
        end = int(time.time()) + seconds(expires_in) if expires_in is not None else more.pop("expires_at", None)
        c = cls(task_id=task_id or new_id("task"), goal=goal, permits=tuple(permits), expires_at=end, **more)
        return Draft(c, dict(tools or {}))
