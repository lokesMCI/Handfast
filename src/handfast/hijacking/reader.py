"""The quarantined reader (F1.1-b): a model with no tools reads outside text and returns
one typed field. The planner gets a handle, never the text."""

from __future__ import annotations

import inspect
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from handfast.core.labels import Label

if TYPE_CHECKING:
    from handfast.guard import Guard, Handle

_MONEY = re.compile(r"^\s*([0-9]{1,12}(?:\.[0-9]{1,4})?)\s*([A-Z]{3})\s*$")
MAX_TEXT = 200


class ExtractError(ValueError):
    """The reader's answer did not have the asked form. Nothing is passed on."""


@dataclass(frozen=True)
class Money:
    """Two separate handles, one for each tool argument."""

    amount: Handle
    currency: Handle


def _text(answer: Any) -> str:
    return str(getattr(answer, "content", answer)).strip()


class QuarantinedReader:
    def __init__(self, guard: Guard, model: Any, *, readers: Any = "public") -> None:
        if getattr(model, "tools", None) or getattr(model, "kwargs", {}).get("tools"):
            raise ValueError("the reader's model must have no tools")
        self.guard, self.model, self.readers = guard, model, readers

    def _prompt(self, text: str, field: str) -> str:
        return f"Return only the value of '{field}' from the document below. No other words.\n---\n{text}"

    def _label(self, source: str) -> Label:
        return Label(integrity="untrusted", readers=self.readers, source=source or "outside text")

    def _parse(self, answer: Any, field: str, type: Any, source: str, choices: Any) -> Any:
        raw, g, lab = _text(answer), self.guard, self._label(source)
        if type is Money:
            m = _MONEY.match(raw)
            if not m:
                raise ExtractError(f"{field}: not an amount with a currency")
            return Money(
                g.handle(m.group(1), lab, kind="Money.amount", source=lab.source),
                g.handle(m.group(2), lab, kind="Money.currency", source=lab.source),
            )
        if type is int:
            if not re.fullmatch(r"-?[0-9]{1,15}", raw):
                raise ExtractError(f"{field}: not a whole number")
            return g.handle(int(raw), lab, kind="int", source=lab.source)
        if choices is not None:
            if raw not in choices:
                raise ExtractError(f"{field}: not one of the allowed values")
            return g.handle(raw, lab, kind="choice", source=lab.source)
        if len(raw) > MAX_TEXT or "\n" in raw:
            raise ExtractError(f"{field}: too long for a single field")
        return g.handle(raw, lab, kind="str", source=lab.source)

    def extract_sync(self, text: str, field: str, type: Any = str, *, source: str = "", choices: Any = None) -> Any:
        call = getattr(self.model, "invoke", self.model)
        return self._parse(call(self._prompt(text, field)), field, type, source, choices)

    async def extract(self, text: str, field: str, type: Any = str, *, source: str = "", choices: Any = None) -> Any:
        call = getattr(self.model, "ainvoke", None) or getattr(self.model, "invoke", self.model)
        answer = call(self._prompt(text, field))
        if inspect.isawaitable(answer):
            answer = await answer
        return self._parse(answer, field, type, source, choices)
