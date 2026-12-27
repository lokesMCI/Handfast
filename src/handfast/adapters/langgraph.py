"""LangGraph / LangChain adapter (langgraph 1.3.6, langchain 1.7.1).

``HandfastMiddleware`` goes last in ``create_agent(middleware=[...])``. It judges all tool
calls of one model turn together (``after_model``), then lets each allowed call start
(``wrap_tool_call``). A refused call comes back to the model as a plain tool message; the
hook never raises to refuse, and never tells the model why.

This is advisory mode: code in the same process can call a tool without the middleware.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from langchain.agents.middleware.types import AgentMiddleware
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import BaseTool, StructuredTool

from handfast.core.canonical import step_key
from handfast.guard import Call, Guard, Handle, Result

DONE = "This step was already carried out. Its first result stands."


def _thread(config: Any = None) -> str:
    """The host's run identity: the thread ID if there is one, so a replayed step gets the same key."""
    try:
        from langgraph.config import get_config

        config = get_config()
    except Exception:
        pass
    conf = (config or {}).get("configurable", {}) if isinstance(config, dict) else {}
    return str(conf.get("thread_id") or "run")


class HandfastMiddleware(AgentMiddleware):  # type: ignore[type-arg]
    """Checks every tool call against the charter before it starts."""

    def __init__(self, guard: Guard, *, agent: str = "root", label_user_input: bool = True) -> None:
        super().__init__()
        self.guard = guard
        self.agent = agent
        self._judged: dict[str, Result] = {}
        self.results: list[Result] = []

    # -- one model turn: all calls are judged on one copy of the budgets (3.7)
    def _judge_turn(self, state: Any, runtime: Any) -> None:
        messages = state.get("messages", []) if isinstance(state, dict) else getattr(state, "messages", [])
        last = messages[-1] if messages else None
        if not isinstance(last, AIMessage) or not last.tool_calls:
            return
        thread = _thread(getattr(runtime, "config", None))
        keys = [step_key(thread, str(tc["id"])) for tc in last.tool_calls]
        batch = [
            Call(tool=tc["name"], args=tc["args"], agent=self.agent, step_key=k)
            for tc, k in zip(last.tool_calls, keys, strict=True)
        ]
        results = self.guard.check_batch(batch) if len(batch) > 1 else [self.guard.check_call(batch[0])]
        for k, r in zip(keys, results, strict=True):
            self._judged[k] = r
            self.results.append(r)

    def after_model(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        self._judge_turn(state, runtime)
        return None

    async def aafter_model(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        self._judge_turn(state, runtime)
        return None

    # -- one tool call
    def _before(self, request: Any) -> tuple[Result, Any, ToolMessage | None]:
        tc = request.tool_call
        key = step_key(_thread(getattr(request.runtime, "config", None)), str(tc["id"]))
        res = self._judged.pop(key, None)
        if res is None:
            res = self.guard.check_call(tc["name"], tc["args"], agent=self.agent, step_key=key)
            self.results.append(res)
        refuse = None
        if not res.proceed:
            refuse = ToolMessage(content=res.message, tool_call_id=tc["id"], name=tc["name"], status="error")
        elif not self.guard.begin(res):
            refuse = ToolMessage(content=DONE, tool_call_id=tc["id"], name=tc["name"])
        plain = {k: self.guard.resolve(v)[0] if _is_handle(v) else v for k, v in tc["args"].items()}
        return res, request.override(tool_call={**tc, "args": plain}), refuse

    def _after(self, res: Result, name: str) -> None:
        self.guard.finish(res, "done")
        self.guard.observe_output(name, agent=self.agent)

    def wrap_tool_call(self, request: Any, handler: Callable[[Any], Any]) -> Any:
        res, req, refuse = self._before(request)
        if refuse is not None:
            return refuse
        try:
            out = handler(req)
        except BaseException:
            self.guard.finish(res, "unknown")
            raise
        self._after(res, request.tool_call["name"])
        return out

    async def awrap_tool_call(self, request: Any, handler: Callable[[Any], Awaitable[Any]]) -> Any:
        res, req, refuse = self._before(request)
        if refuse is not None:
            return refuse
        try:
            out = await handler(req)
        except BaseException:
            self.guard.finish(res, "unknown")
            raise
        self._after(res, request.tool_call["name"])
        return out


def _is_handle(v: Any) -> bool:
    return isinstance(v, Handle) or (isinstance(v, str) and v.startswith("hf:v") and v[4:].isdigit())


def guard_tools(tools: Sequence[BaseTool], guard: Guard, *, agent: str = "root") -> list[BaseTool]:
    """A second check at the tool itself: a call that did not pass the middleware is judged here."""
    out: list[BaseTool] = []
    for t in tools:
        out.append(_guarded(t, guard, agent))
    return out


def _guarded(t: BaseTool, guard: Guard, agent: str) -> BaseTool:
    def started() -> bool:
        return any(s.tool == t.name and s.outcome == "intent" for s in guard.state.sent)

    def run(**kwargs: Any) -> Any:
        if started():
            return t.invoke(kwargs)
        res = guard.check_call(t.name, kwargs, agent=agent)
        if not res.proceed or not guard.begin(res):
            return res.message or DONE
        try:
            out = t.invoke(kwargs)
        except BaseException:
            guard.finish(res, "unknown")
            raise
        guard.finish(res, "done")
        guard.observe_output(t.name, agent=agent)
        return out

    async def arun(**kwargs: Any) -> Any:
        if started():
            return await t.ainvoke(kwargs)
        res = guard.check_call(t.name, kwargs, agent=agent)
        if not res.proceed or not guard.begin(res):
            return res.message or DONE
        try:
            out = await t.ainvoke(kwargs)
        except BaseException:
            guard.finish(res, "unknown")
            raise
        guard.finish(res, "done")
        guard.observe_output(t.name, agent=agent)
        return out

    return StructuredTool.from_function(
        func=run, coroutine=arun, name=t.name, description=t.description, args_schema=t.args_schema
    )


class _LabelledStore:
    """Wraps a LangGraph store: labels are written with the value and read back with it (F1.4)."""

    def __init__(self, inner: Any, guard: Guard, agent: str) -> None:
        self._inner, self._guard, self._agent = inner, guard, agent

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    @staticmethod
    def _key(namespace: Any, key: str) -> str:
        return "/".join([*map(str, namespace), key])

    def put(self, namespace: Any, key: str, value: Any, *a: Any, **kw: Any) -> Any:
        self._guard.remember(self._key(namespace, key), agent=self._agent)
        return self._inner.put(namespace, key, value, *a, **kw)

    def get(self, namespace: Any, key: str, *a: Any, **kw: Any) -> Any:
        item = self._inner.get(namespace, key, *a, **kw)
        if item is not None:  # a value with no stored label counts as untrusted
            self._guard.recall(self._key(namespace, key), agent=self._agent)
        return item

    async def aput(self, namespace: Any, key: str, value: Any, *a: Any, **kw: Any) -> Any:
        self._guard.remember(self._key(namespace, key), agent=self._agent)
        return await self._inner.aput(namespace, key, value, *a, **kw)

    async def aget(self, namespace: Any, key: str, *a: Any, **kw: Any) -> Any:
        item = await self._inner.aget(namespace, key, *a, **kw)
        if item is not None:
            self._guard.recall(self._key(namespace, key), agent=self._agent)
        return item


def wrap_store(store: Any, guard: Guard, *, agent: str = "root") -> Any:
    return _LabelledStore(store, guard, agent)


def wrap_saver(saver: Any, guard: Guard) -> Any:
    """Context labels are kept in the guard's own store under the task ID, so a resumed
    thread keeps them. The saver is returned unchanged; it is named here so the doctor can see it."""
    guard.saver = saver  # type: ignore[attr-defined]
    return saver
