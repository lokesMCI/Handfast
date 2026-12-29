"""What the one-line plugins share: plain rules in, one guard for each conversation out.

``handfast.langgraph``, ``handfast.adk`` and ``handfast.mcp`` each have a ``Handfast`` class that takes
the arguments of :class:`Plug`. Every decision is still the guard's.

- A tool you did not name asks a person each time. So does a named one outside its limits.
- Every tool reply counts as text from outside, unless the tool is in ``trusted``.
- Counts, totals, the stop and what was read belong to one conversation.
"""

from __future__ import annotations

import math
import threading
from collections.abc import Callable, Iterable, Mapping
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from handfast.core.canonical import digest_of
from handfast.core.limits import Limit, any_, eq, in_
from handfast.core.objects import ClosureReport, Manifest, Permit
from handfast.guard import Call, Guard, Result, _redact
from handfast.oversight.cards import Card
from handfast.oversight.charter import Charter
from handfast.store.base import Store, open_store

NOT_GIVEN = "(not given)"
DONE = "This step was already carried out. Its first result stands."
SAID_NO = "A person said no to this action. Do not retry it."
MANY = 1_000_000
TURN = "turn"
"""Which turn an agent elsewhere is handed the conversation in. A new turn is not a repeat of the last one."""
Ask = Callable[[Card], Any]


def plain(v: Any) -> Any:
    """A value the gate can compare exactly: floats become decimal text, a missing value becomes a word."""
    if v is None:
        return NOT_GIVEN
    if isinstance(v, bool | int | str):
        return v
    if isinstance(v, float):
        return format(Decimal(repr(v)), "f") if math.isfinite(v) else repr(v)
    if isinstance(v, Mapping):
        return {str(k): plain(x) for k, x in v.items()}
    if isinstance(v, list | tuple):
        return [plain(x) for x in v]
    return str(v)


def _limit(v: Any) -> Limit:
    if isinstance(v, Limit):
        return v
    return in_([plain(x) for x in v]) if isinstance(v, list | tuple | set) else eq(plain(v))


class Conversation:
    """One guard and its lock. Tools of one turn may run in different threads."""

    def __init__(self, plug: Plug, guard: Guard) -> None:
        self.plug, self.guard, self.lock = plug, guard, threading.RLock()
        self.approved: set[str] = set()

    def _call(self, tool: str, args: Mapping[str, Any], step: str) -> Call:
        given = {k: plain(v) for k, v in args.items()}
        known = next((p.args for p in self.guard.charter.permits if p.tool == tool), None)
        if known is None or set(given) - set(known) or tool not in self.guard.manifests:
            self.guard.describe_tool(*self.plug.describe(tool, {*given, *(known or {})}))
            known = next(p.args for p in self.guard.charter.permits if p.tool == tool)
        return Call(tool=tool, args={**dict.fromkeys(known, NOT_GIVEN), **given}, step_key=step or None)

    def judge(self, calls: list[tuple[str, Mapping[str, Any], str]]) -> list[Result]:
        """Judge the calls of one turn together. Each is (tool, arguments, step key)."""
        with self.lock:
            try:
                made = [self._call(*c) for c in calls]
            except Exception as e:  # fail closed
                return [self.guard._refuse(c[0], f"the call could not be read: {type(e).__name__}") for c in calls]
            return self.guard.check_batch(made) if len(made) > 1 else [self.guard.check_call(c) for c in made]

    def card(self, res: Result) -> Card:
        a = res.action
        assert a is not None
        asked = [r for r in res.reasons if r.verdict == "ask"]
        return Card(
            tool=a.tool,
            args=_redact(a.args, self.guard.manifests.get(a.tool)),
            destination=a.destination,
            class_=a.class_,
            rules=tuple(sorted({r.rule for r in asked})),
            origin=next((r.origin for r in asked if r.origin), ""),
            digest=a.digest,
            step_key=a.step_key,
        )

    def approve(self, res: Result) -> bool:
        with self.lock:
            yes = self.guard.approve_result(res) is not None
            if yes and res.action is not None:
                self.approved.add(res.action.digest)
            return yes

    def begin(self, res: Result) -> bool:
        with self.lock:
            return self.guard.begin(res)

    def suspend(self, res: Result) -> None:
        with self.lock:
            self.guard.suspend(res)

    def end(self, res: Result, tool: str, ok: bool = True) -> None:
        """The tool returned. Its reply, or its error text, is now in the conversation."""
        with self.lock:
            self.guard.finish(res, "done" if ok else "unknown")
            self.guard.observe_output(tool)

    def outside(self, source: str) -> None:
        """Text from outside is in the conversation now, and no tool call brought it."""
        with self.lock:
            self.guard.observe("untrusted", source=source)


@dataclass(frozen=True)
class Step:
    """The tool call that is running now. The MCP line reads it, so that rules are written once."""

    conversation: Conversation
    result: Result
    args: Mapping[str, Any]


STEP: ContextVar[Step | None] = ContextVar("handfast_step", default=None)


class Plug:
    """The rules, and the conversations they are applied to.

    reads:    tools that only read and send nothing out. They run without a question.
    allow:    tools that may act, and the values they may use. ``{"pay": {"payee": "acct:hosting"}}``.
              A value means exactly that, a list means one of these, or use ``max_``, ``under``, ``starts``.
              An argument you leave out may have any value until something from outside was read.
    total:    the most a tool may use in one conversation. ``{"pay": {"amount": "500.00"}}``.
    times:    how often an allowed tool may run in one conversation. 10 if you do not say.
    never:    tools that never run.
    trusted:  tools whose replies are your own data, not text from outside.
    outside:  True if the person writing to the agent is not the one it works for, such as a customer.
    ask:      a function that shows a card to a person and returns True for yes. Without it the
              framework's own pause is used, where there is one.
    store:    ``"sqlite:///handfast.db"`` keeps counts and stops when the process ends.
    max_asks: questions in one conversation before it is put on hold.
    """

    def __init__(
        self,
        *,
        reads: Iterable[str] = (),
        allow: Mapping[str, Mapping[str, Any]] | None = None,
        total: Mapping[str, Mapping[str, Any]] | None = None,
        times: Mapping[str, int] | None = None,
        never: Iterable[str] = (),
        trusted: Iterable[str] = (),
        outside: bool = False,
        ask: Ask | None = None,
        store: str | Store | None = None,
        max_asks: int = 50,
    ) -> None:
        for name, v in (("reads", reads), ("never", never), ("trusted", trusted)):
            if isinstance(v, str):
                raise TypeError(f"{name} takes a list of tool names")
        self.reads, self.never, self.trusted = frozenset(reads), frozenset(never), frozenset(trusted)
        self.allow = {t: {k: _limit(v) for k, v in a.items()} for t, a in (allow or {}).items()}
        self.total = {t: {k: str(plain(v)) for k, v in a.items()} for t, a in (total or {}).items()}
        self.times = dict(times or {})
        both = self.reads & set(self.allow)
        if both:
            raise ValueError(f"in reads and in allow: {sorted(both)}")
        loose = (set(self.total) | set(self.times)) - set(self.allow)
        if loose:
            raise ValueError(f"total and times are for tools in allow, not {sorted(loose)}")
        self.outside, self.ask, self.max_asks = outside, ask, max_asks
        self.store = open_store(store)
        self.agents: set[str] = set()  # agents elsewhere that a framework hands the conversation to
        for t in self.allow:
            self.describe(t, ())  # a mistake in a rule shows now, not at the first call
        self._open: dict[str, Conversation] = {}
        self._lock = threading.Lock()
        # New rules start a new record: an old one must not keep a wider permit alive.
        self._version = digest_of(
            [
                sorted(self.reads),
                {t: {k: v.to_wire() for k, v in a.items()} for t, a in self.allow.items()},
                self.total,
                self.times,
                sorted(self.never),
                sorted(self.trusted),
                outside,
                max_asks,
            ],
            b"handfast/plug/v1",
        )[:12]

    @property
    def named(self) -> frozenset[str]:
        return frozenset({*self.reads, *self.allow, *self.never, *self.trusted})

    def describe(self, tool: str, args: Iterable[str]) -> tuple[Manifest, Permit]:
        """The facts and the permit for a tool. A tool nobody named is irreversible and is always asked about."""
        limits = {**{a: any_() for a in args}, **self.allow.get(tool, {})}
        for a in self.total.get(tool, {}):
            limits.setdefault(a, any_())
        manifest = Manifest.model_validate(
            {
                "tool": tool,
                "args": {a: "content" if a == TURN and tool in self.agents else "control" for a in limits},
                "class": "R0" if tool in self.reads else "R3",
                "egress": False,
                "output_labels": {"*": "operator"} if tool in self.trusted else {},
            }
        )
        permit = Permit(
            tool=tool,
            args=limits,
            sum_max=self.total.get(tool, {}),
            max_calls=self.times.get(tool, 10) if tool in self.allow else MANY,
            unattended=tool in self.allow or tool in self.reads,
        )
        return manifest, permit

    def conversation(self, key: str, history: Iterable[str] = ()) -> Conversation:
        """The guard of one conversation. ``history`` names the tools that already replied in it."""
        with self._lock:
            got = self._open.get(key)
            if got is None:
                charter = Charter(
                    task_id=f"{key}@{self._version}",
                    prohibit=tuple(sorted(self.never)),
                    max_asks=self.max_asks,
                    max_asks_per_source=None,
                )
                got = Conversation(self, Guard(charter, store=self.store))
                if self.outside:
                    got.guard.observe("untrusted", source="the conversation")
                for tool in history:
                    if tool not in self.trusted:
                        got.guard.observe("untrusted", source=f"tool:{tool}")
                self._open[key] = got
                if getattr(self.store, "durable", False) and len(self._open) > 1000:
                    self._open.pop(next(iter(self._open)))  # it is read back from the store when needed
            return got

    def close(self, key: str) -> None:
        with self._lock:
            self._open.pop(key, None)

    def guard(self, key: str) -> Guard:
        """The full guard behind one conversation: receipts, parked actions, reports."""
        return self.conversation(key).guard

    def stop(self, key: str) -> ClosureReport:
        """Nothing more runs in this conversation. Says what was started and is still open."""
        c = self.conversation(key)
        with c.lock:
            return c.guard.stop()

    def unknown(self, tools: Iterable[str]) -> list[str]:
        """Names in the rules that no tool has: probably a typing mistake."""
        return sorted(self.named - set(tools))
