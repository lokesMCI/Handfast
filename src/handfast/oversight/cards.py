"""Approval cards: built by code from the action, never from model text (F2.2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from handfast.core.canonical import digest_of
from handfast.core.objects import Charter
from handfast.core.state import Pending

QUESTIONS = {
    "G3": "This is outside what you agreed to.",
    "G4": "A value that decides what happens did not come from you.",
    "G5": "Data would go to someone who may not read it.",
    "G6": "This goes over a budget you set.",
    "G8": "This cannot be undone.",
}


@dataclass(frozen=True)
class Card:
    tool: str
    args: dict[str, Any]
    destination: str | None
    class_: str
    rules: tuple[str, ...]
    origin: str
    digest: str
    step_key: str
    required_role: tuple[str, ...] = field(default=())

    @classmethod
    def from_pending(cls, p: Pending, charter: Charter) -> Card:
        return cls(
            p.tool,
            dict(p.args),
            p.destination,
            p.class_,
            tuple(p.rules),
            p.origin,
            p.digest,
            p.step_key,
            tuple(charter.approvers.get(p.tool, ())),
        )

    @property
    def display_hash(self) -> str:
        return digest_of({"text": self.render("text")}, b"handfast/card/v1")

    def render(self, fmt: str = "text") -> str:
        """Plain text only. Values are shown with ``repr`` so hidden characters are visible."""
        lines = [f"Action: {self.tool}"]
        lines += [f"  {k} = {v!r}" for k, v in sorted(self.args.items())]
        if self.destination:
            lines.append(f"Goes to: {self.destination}")
        lines.append(
            {
                "R0": "Only reads.",
                "R1": "Can be undone by the agent.",
                "R2": "Can be undone for a limited time.",
                "R3": "Cannot be undone.",
            }[self.class_]
        )
        lines += [f"Why you are asked ({r}): {QUESTIONS.get(r, 'A rule needs a person.')}" for r in self.rules]
        if self.origin and self.origin not in ("principal", "code"):
            lines.append(f"Values or context came from: {self.origin}")
        lines.append(f"Fingerprint: {self.digest[:16]}")
        return "\n".join(lines)

    def sign(self, signer: Any) -> str:
        """The person's side signs what was shown: the action digest and the hash of this card."""
        return str(signer.sign({"digest": self.digest, "display_hash": self.display_hash}, "approval"))
