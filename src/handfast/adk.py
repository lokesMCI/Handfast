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
from google.genai import types

from handfast.core.canonical import step_key
from handfast.guard import Result
from handfast.plug import DONE, SAID_NO, STEP, TURN, Conversation, Plug, Step

FLOW = frozenset({"transfer_to_agent", "exit_loop", "set_model_response"})
"""ADK's own steps inside the run. They reach nothing outside it."""
_KEY = "handfast_session"
PROVIDER = "a tool the model provider ran"


def _remote(agent: Any) -> bool:
    """An agent that lives elsewhere and is reached over A2A. Compared by name: a2a-sdk may not be installed."""
    return any(k.__name__ == "RemoteA2aAgent" for k in type(agent).__mro__)


def _provider_ran(response: Any) -> bool:
    parts = (response.content.parts if response.content else None) or []
    return bool(response.grounding_metadata) or any(p.code_execution_result for p in parts)


def _refusal(text: str) -> dict[str, Any]:
    return {"status": "refused", "message": text}


class Handfast(Plug, BasePlugin):  # type: ignore[misc]
    """Put it first in ``plugins``. A conversation is an ADK session, with the agents it calls as tools."""

    def __init__(self, **rules: Any) -> None:
        Plug.__init__(self, **rules)
        BasePlugin.__init__(self, name="handfast")
        self._running: dict[str, tuple[Conversation, Result]] = {}
        self._shown: dict[str, str] = {}
        self._cleared: dict[tuple[str, str], Result] = {}

    def _here(self, ctx: Any) -> tuple[str, Conversation]:
        s = ctx.session
        key = str(ctx.state.get(_KEY) or f"{s.app_name}/{s.user_id}/{s.id}")
        old = [str(r.name) for e in s.events for r in e.get_function_responses() if r.name not in FLOW]
        old += [e.author for e in s.events if any(k.startswith("a2a:") for k in e.custom_metadata or {})]
        old += [PROVIDER for e in s.events if _provider_ran(e)]
        return key, self.conversation(key, old)

    async def before_model_callback(self, *, callback_context: Any, llm_request: Any) -> None:
        self._here(callback_context)  # opened now, so that replies from before this process are seen
        self._seen = getattr(self, "_seen", set()) | set(llm_request.tools_dict)

    async def after_run_callback(self, *, invocation_context: Any) -> None:
        missing = self.unknown(getattr(self, "_seen", set()) | self.agents)
        if missing and not getattr(self, "_told", False):
            self._told = True
            warnings.warn(f"Handfast has rules for tools no agent has offered yet: {missing}", stacklevel=2)

    async def after_model_callback(self, *, callback_context: Any, llm_response: Any) -> None:
        if _provider_ran(llm_response):
            self._here(callback_context)[1].outside(PROVIDER)

    # ------------------------------------------------------------------ an agent somewhere else, over A2A
    async def before_agent_callback(self, *, agent: Any, callback_context: Any) -> Any:
        """A remote agent gets the conversation without a tool call, so it is judged here under its own name."""
        if not _remote(agent):
            return None
        key, c = self._here(callback_context)
        self.agents.add(agent.name)
        res = self._cleared.pop((key, agent.name), None)
        if res is None:
            turn = callback_context.invocation_id
            call = (agent.name, {TURN: turn}, step_key(key, f"{turn}:{agent.name}"))
            res = c.judge([call])[0]
            if res.verdict == "ask" and not res.parked and self.ask is not None:
                said = self.ask(c.card(res))
                if (await said if inspect.isawaitable(said) else said) is True:
                    c.approve(res)
                    res = c.judge([call])[0]
            if not res.allowed or not c.begin(res):
                return types.Content(role="model", parts=[types.Part(text=res.message or DONE)])
        self._running[f"{key}:{agent.name}"] = (c, res)
        return None

    async def after_agent_callback(self, *, agent: Any, callback_context: Any) -> None:
        if _remote(agent):
            c, res = self._running.pop(f"{self._here(callback_context)[0]}:{agent.name}", (None, None))
            if c is not None and res is not None:
                c.end(res, agent.name)

    async def on_agent_error_callback(self, *, agent: Any, callback_context: Any, error: Exception) -> None:
        await self.after_agent_callback(agent=agent, callback_context=callback_context)

    async def before_tool_callback(self, *, tool: Any, tool_args: dict[str, Any], tool_context: Any) -> Any:
        key, c = self._here(tool_context)
        fid = str(tool_context.function_call_id or "")
        name, args = tool.name, tool_args
        there: Any = getattr(tool, "agent", None)
        if name == "transfer_to_agent" and name not in self.never:
            root = tool_context._invocation_context.agent.root_agent
            there = root.find_agent(str(tool_args.get("agent_name")))
            if there is None or not _remote(there):
                return None
            # Handing over to an agent elsewhere sends the conversation out: an action under that agent's name.
            self.agents.add(there.name)
            name, args = there.name, {TURN: tool_context.invocation_id}
        elif name in FLOW and name not in self.never:
            return None
        call = (name, args, step_key(key, fid) if fid else "")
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
        if there is not None and _remote(there):
            self._cleared[key, there.name] = res  # one decision for the hand-over and the agent that follows
            if name != tool.name:
                return None
        self._running[fid or tool.name] = (c, res)
        STEP.set(Step(c, res, tool_args))
        if isinstance(tool, AgentTool):  # the agent behind it opens its own session: keep it on this record
            tool_context.state[_KEY] = key
        return None

    async def after_tool_callback(self, *, tool: Any, tool_args: dict[str, Any], tool_context: Any, result: Any) -> Any:
        fid = str(tool_context.function_call_id or "")
        c, res = self._running.pop(fid or tool.name, (None, None))
        STEP.set(None)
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
