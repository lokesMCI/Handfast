"""Handfast for Google ADK agents, in one line.

    from handfast.adk import Handfast

    app = App(name="payer", root_agent=agent, plugins=[Handfast()])

The rules are in :class:`handfast.plug.Plug`. When a person must decide, ADK's own tool confirmation is
used, so the ADK web page and your own confirmation screen work as they are.
"""

from __future__ import annotations

import inspect
import warnings
from typing import Any

from google.adk.plugins.base_plugin import BasePlugin
from google.adk.tools.agent_tool import AgentTool

from handfast.core.canonical import step_key
from handfast.guard import Result
from handfast.plug import DONE, SAID_NO, Conversation, Plug

FLOW = frozenset({"transfer_to_agent", "exit_loop", "set_model_response"})
"""ADK's own steps inside the run. They reach nothing outside it."""
_KEY = "handfast_session"


def _refusal(text: str) -> dict[str, Any]:
    return {"status": "refused", "message": text}


class Handfast(Plug, BasePlugin):  # type: ignore[misc]
    """Put it first in ``plugins``. A conversation is an ADK session, with the agents it calls as tools."""

    def __init__(self, **rules: Any) -> None:
        Plug.__init__(self, **rules)
        BasePlugin.__init__(self, name="handfast")
        self._running: dict[str, tuple[Conversation, Result]] = {}
        self._shown: dict[str, str] = {}

    def _here(self, ctx: Any) -> tuple[str, Conversation]:
        s = ctx.session
        key = str(ctx.state.get(_KEY) or f"{s.app_name}/{s.user_id}/{s.id}")
        old = [str(r.name) for e in s.events for r in e.get_function_responses() if r.name not in FLOW]
        return key, self.conversation(key, old)

    async def before_model_callback(self, *, callback_context: Any, llm_request: Any) -> None:
        self._here(callback_context)  # opened now, so that replies from before this process are seen
        self._seen = getattr(self, "_seen", set()) | set(llm_request.tools_dict)

    async def after_run_callback(self, *, invocation_context: Any) -> None:
        missing = self.unknown(getattr(self, "_seen", set()))
        if missing and not getattr(self, "_told", False):
            self._told = True
            warnings.warn(f"Handfast has rules for tools no agent has offered yet: {missing}", stacklevel=2)

    async def before_tool_callback(self, *, tool: Any, tool_args: dict[str, Any], tool_context: Any) -> Any:
        if tool.name in FLOW and tool.name not in self.never:
            return None
        key, c = self._here(tool_context)
        fid = str(tool_context.function_call_id or "")
        call = (tool.name, tool_args, step_key(key, fid) if fid else "")
        res = c.judge([call])[0]
        if res.verdict == "ask" and not res.parked:
            conf = tool_context.tool_confirmation
            said: Any = None
            if self.ask is not None:
                said = self.ask(c.card(res))
                said = (await said if inspect.isawaitable(said) else said) is True
            elif conf is not None:
                shown = self._shown.pop(call[2], None)
                said = conf.confirmed is True and shown in (None, res.action.digest if res.action else "")
            elif fid:
                self._shown[call[2]] = res.action.digest if res.action else ""
                tool_context.request_confirmation(hint=c.card(res).render())
            if said is False:
                return _refusal(SAID_NO)
            if said:
                c.approve(res)
                res = c.judge([call])[0]
        if not res.allowed:
            return _refusal(res.message)
        if not c.begin(res):
            return _refusal(DONE)
        self._running[fid or tool.name] = (c, res)
        if isinstance(tool, AgentTool):  # the agent behind it opens its own session: keep it on this record
            tool_context.state[_KEY] = key
        return None

    async def after_tool_callback(self, *, tool: Any, tool_args: dict[str, Any], tool_context: Any, result: Any) -> Any:
        fid = str(tool_context.function_call_id or "")
        c, res = self._running.pop(fid or tool.name, (None, None))
        if c is None or res is None:
            return None
        if fid in tool_context.actions.requested_tool_confirmations:  # the tool's own question: it will run again
            c.suspend(res)
        else:
            c.end(res, tool.name)
        return None

    async def on_tool_error_callback(
        self, *, tool: Any, tool_args: dict[str, Any], tool_context: Any, error: Any
    ) -> Any:
        c, res = self._running.pop(str(tool_context.function_call_id or "") or tool.name, (None, None))
        if c is not None and res is not None:
            c.end(res, tool.name, ok=False)
        return None
