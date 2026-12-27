"""Planned forks: a child context that starts clean because code opened it (3.1, F1.3)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Any

from handfast.core.objects import Permit

if TYPE_CHECKING:
    from handfast.guard import Guard, Result


class Fork:
    """Use as ``with guard.fork(...) as child`` or ``async with``.

    The child is clean only if the step is named in the charter. Otherwise it keeps its
    parent's label. Either way the child's grant can never be wider than the parent's.
    """

    def __init__(self, guard: Guard, step: str, permits: list[Permit | Mapping[str, Any]], parent: str) -> None:
        self.guard, self.step, self.permits, self.parent = guard, step, permits, parent
        self.agent = ""
        self.opened: Result | None = None

    def _open(self) -> Fork:
        g = self.guard
        n = sum(1 for k in g.state.chains if k.startswith(f"{self.step}#")) + 1
        self.agent = f"{self.step}#{n}"
        self.opened = g.delegate(self.agent, self.permits, parent=self.parent)
        if self.opened.allowed and self.step in g.charter.steps:
            g.session(agent=self.agent, by="code")
        return self

    @property
    def clean(self) -> bool:
        return bool(self.opened and self.opened.allowed) and not self.guard.context(self.agent).untrusted

    def check_call(self, tool: str, args: Mapping[str, Any], **kw: Any) -> Result:
        if self.opened is None or not self.opened.allowed:
            return self.opened or self.guard.delegate("", [], parent="\0")
        return self.guard.check_call(tool, args, agent=self.agent, **kw)

    def run(self, tool: str, args: Mapping[str, Any], fn: Callable[..., Any], **kw: Any) -> tuple[Result, Any]:
        if self.opened is None or not self.opened.allowed:
            return self.check_call(tool, args), None
        return self.guard.run(tool, args, fn, agent=self.agent, **kw)

    def observe(self, *a: Any, **kw: Any) -> Any:
        return self.guard.observe(*a, agent=self.agent, **kw)

    def __enter__(self) -> Fork:
        return self._open()

    def __exit__(self, *exc: object) -> None:
        return None

    async def __aenter__(self) -> Fork:
        return self._open()

    async def __aexit__(self, *exc: object) -> None:
        return None
