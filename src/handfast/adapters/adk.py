"""Google ADK adapter (google-adk 2.17.1).

``HandfastPlugin`` goes first in ``App(plugins=[...])``. It judges the function calls of one
model turn together (``after_model_callback``) and lets each allowed call start
(``before_tool_callback``). A refused call gets a plain result dict; the hook never raises
to refuse and never tells the model why. Wrap the tools with ``guard_tools`` as well: a
later plugin can still change the arguments.

This is advisory mode: code in the same process can call a tool without the plugin.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable, Sequence
from typing import Any

from google.adk.plugins.base_plugin import BasePlugin
from google.adk.sessions.base_session_service import BaseSessionService
from google.adk.tools.function_tool import FunctionTool

from handfast.core.canonical import step_key
from handfast.guard import HANDLE, Call, Guard, Handle, Result

DONE = "This step was already carried out. Its first result stands."


def _refusal(res: Result) -> dict[str, Any]:
    return {"status": "refused", "message": res.message or DONE}


def _plain(guard: Guard, args: dict[str, Any]) -> dict[str, Any]:
    return {
        k: guard.resolve(v)[0] if isinstance(v, Handle) or (isinstance(v, str) and HANDLE.match(v)) else v
        for k, v in args.items()
    }


def _session_id(ctx: Any) -> str:
    try:
        return str(ctx.session.id)
    except Exception:
        return "run"


class HandfastPlugin(BasePlugin):  # type: ignore[misc]
    """Checks every tool call against the charter before it starts."""

    def __init__(self, guard: Guard, *, agent: str = "root", accept_unsigned_confirmation: bool = False) -> None:
        super().__init__(name="handfast")
        self.guard = guard
        self.agent = agent
        self.accept_unsigned = accept_unsigned_confirmation
        self._judged: dict[str, Result] = {}
        self._running: dict[str, Result] = {}
        self.results: list[Result] = []

    async def after_model_callback(self, *, callback_context: Any, llm_response: Any) -> Any:
        parts = getattr(getattr(llm_response, "content", None), "parts", None) or []
        fcs = [p.function_call for p in parts if getattr(p, "function_call", None)]
        if len(fcs) < 2 or not all(fc.id for fc in fcs):
            return None  # a single call, or no host IDs yet: judged when the tool starts
        sid = _session_id(callback_context)
        keys = [step_key(sid, str(fc.id)) for fc in fcs]
        batch = [
            Call(tool=str(fc.name), args=dict(fc.args or {}), agent=self.agent, step_key=k)
            for fc, k in zip(fcs, keys, strict=True)
        ]
        for k, r in zip(keys, self.guard.check_batch(batch), strict=True):
            self._judged[k] = r
            self.results.append(r)
        return None

    async def before_tool_callback(self, *, tool: Any, tool_args: dict[str, Any], tool_context: Any) -> Any:
        guard = self.guard
        fid = str(getattr(tool_context, "function_call_id", "") or "")
        key = step_key(_session_id(tool_context), fid) if fid else ""
        res = self._judged.pop(key, None)
        conf = getattr(tool_context, "tool_confirmation", None)
        if res is None or conf is not None:
            if conf is not None and conf.confirmed:  # the person's answer came back through ADK
                token = (conf.payload or {}).get("approval") if isinstance(conf.payload, dict) else None
                if token:
                    guard.approve(agent=self.agent, signed=token)
                elif self.accept_unsigned:
                    guard.approve("person", agent=self.agent)
            res = guard.check_call(tool.name, tool_args, agent=self.agent, step_key=key)
            self.results.append(res)
        if not res.proceed:
            if res.verdict == "ask" and not res.parked and fid and conf is None:
                card = guard.card(self.agent)
                try:  # ADK's own pause; the signed approval comes back in the payload
                    tool_context.request_confirmation(
                        hint=card.render("text") if card else "A person must confirm this action.",
                        payload={"approval": "", "display_hash": card.display_hash if card else ""},
                    )
                except Exception:
                    pass
            return _refusal(res)
        if not guard.begin(res):
            return _refusal(res)
        self._running[fid or tool.name] = res
        tool_args.update(_plain(guard, tool_args))
        return None

    async def after_tool_callback(self, *, tool: Any, tool_args: dict[str, Any], tool_context: Any, result: Any) -> Any:
        fid = str(getattr(tool_context, "function_call_id", "") or "")
        res = self._running.pop(fid or tool.name, None)
        if res is not None:
            self.guard.finish(res, "done")
            self.guard.observe_output(tool.name, agent=self.agent)
        return None

    async def on_tool_error_callback(
        self, *, tool: Any, tool_args: dict[str, Any], tool_context: Any, error: Any
    ) -> Any:
        fid = str(getattr(tool_context, "function_call_id", "") or "")
        res = self._running.pop(fid or tool.name, None)
        if res is not None:
            self.guard.finish(res, "unknown")
        return None


def guard_tools(tools: Sequence[Any], guard: Guard, *, agent: str = "root") -> list[Any]:
    """A second check at the tool itself, for calls whose arguments changed after the plugin."""
    return [_guarded(t, guard, agent) for t in tools]


def _guarded(t: Any, guard: Guard, agent: str) -> Any:
    fn: Callable[..., Any] = t.func if isinstance(t, FunctionTool) else t
    name = getattr(t, "name", None) or fn.__name__
    sig = inspect.signature(fn)
    own = [p for p in sig.parameters if p not in ("tool_context", "ctx")]

    async def wrapper(*a: Any, **kw: Any) -> Any:
        bound = sig.bind_partial(*a, **kw)
        args = {k: v for k, v in bound.arguments.items() if k in own}
        started = guard.started(name, args)
        res = None
        if not started:
            res = guard.check_call(name, args, agent=agent)
            if not res.proceed or not guard.begin(res):
                return _refusal(res)
        try:
            out = fn(*a, **kw)
            if inspect.isawaitable(out):
                out = await out
        except BaseException:
            if res is not None:
                guard.finish(res, "unknown")
            raise
        if res is not None:
            guard.finish(res, "done")
            guard.observe_output(name, agent=agent)
        return out

    wrapper.__name__ = name
    wrapper.__doc__ = fn.__doc__
    wrapper.__signature__ = sig  # type: ignore[attr-defined]
    wrapper.__annotations__ = dict(getattr(fn, "__annotations__", {}))
    return FunctionTool(wrapper)


class _LabelledSessions(BaseSessionService):  # type: ignore[misc]
    """Wraps an ADK session service: the context label is kept under the task ID in the guard's
    own store, and a session that is opened again gets the label it had (F1.4)."""

    def __init__(self, inner: Any, guard: Guard, agent: str) -> None:
        self._inner, self._guard, self._agent = inner, guard, agent

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    async def create_session(self, **kw: Any) -> Any:
        s = await self._inner.create_session(**kw)
        if kw.get("state"):  # state given from outside the SDK carries no label
            self._guard.recall(f"adk:{s.id}", agent=self._agent)
        self._guard.remember(f"adk:{s.id}", agent=self._agent)
        return s

    async def get_session(self, **kw: Any) -> Any:
        s = await self._inner.get_session(**kw)
        if s is not None:
            self._guard.recall(f"adk:{s.id}", agent=self._agent)
        return s

    async def list_sessions(self, **kw: Any) -> Any:
        return await self._inner.list_sessions(**kw)

    async def delete_session(self, **kw: Any) -> None:
        await self._inner.delete_session(**kw)

    async def append_event(self, session: Any, event: Any) -> Any:
        out = await self._inner.append_event(session, event)
        self._guard.remember(f"adk:{session.id}", agent=self._agent)
        return out


def wrap_session_service(service: Any, guard: Guard, *, agent: str = "root") -> Any:
    return _LabelledSessions(service, guard, agent)
