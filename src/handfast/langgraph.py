"""Handfast for LangGraph and LangChain agents, in one line.

    from handfast.langgraph import Handfast

    agent = create_agent(model=model, tools=tools, middleware=[Handfast()])

The rules are in :class:`handfast.plug.Plug`. When a person must decide, the run pauses with the same
interrupt as LangChain's ``HumanInTheLoopMiddleware``, so screens made for that one work: resume with
``Command(resume={"decisions": [{"type": "approve"}]})`` or ``"reject"``. That needs a checkpointer.
"""

from __future__ import annotations

import inspect
import uuid
import warnings
from collections.abc import Awaitable, Callable
from typing import Annotated, Any, NotRequired

from langchain.agents.middleware.types import AgentMiddleware, AgentState, PrivateStateAttr
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.config import get_config
from langgraph.errors import GraphBubbleUp
from langgraph.types import interrupt

from handfast.core.canonical import step_key
from handfast.guard import Result
from handfast.plug import DONE, SAID_NO, STEP, Conversation, Plug, Step

PROVIDER = "a tool the model provider ran"


class _State(AgentState):  # type: ignore[misc]
    handfast_run: NotRequired[Annotated[str, PrivateStateAttr]]  # type: ignore[valid-type]


def provider_ran(message: Any) -> bool:
    """Did the model's own provider run a tool, such as web search? Then its text is in the answer already."""
    if not isinstance(message, AIMessage):
        return False
    kinds = {str(b.get("type", "")) for b in message.content_blocks}
    raw = message.content if isinstance(message.content, list) else []
    kinds |= {str(b.get("type", "")) for b in raw if isinstance(b, dict)}
    return bool(message.response_metadata.get("grounding_metadata")) or any(
        k.startswith("server_tool") or k.endswith(("_tool_result", "search_call")) or k in ("mcp_call", "mcp_tool_use")
        for k in kinds
    )


def _thread() -> str | None:
    try:
        got = get_config().get("configurable", {}).get("thread_id")
    except Exception:
        return None
    return str(got) if got else None


class Handfast(Plug, AgentMiddleware):  # type: ignore[misc]
    """Put it last in ``middleware``. A conversation is a ``thread_id``, or one run if there is none."""

    state_schema = _State
    tools: Any = ()

    def __init__(self, **rules: Any) -> None:
        Plug.__init__(self, **rules)
        self._judged: dict[str, tuple[Any, Result | str]] = {}
        self._checked_names = False

    # ------------------------------------------------------------------ which conversation
    def before_agent(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        return None if _thread() else {"handfast_run": uuid.uuid4().hex}

    async def abefore_agent(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        return self.before_agent(state, runtime)

    def after_agent(self, state: Any, runtime: Any) -> None:
        if _thread() is None:
            self.close(self._key(state))

    async def aafter_agent(self, state: Any, runtime: Any) -> None:
        self.after_agent(state, runtime)

    @staticmethod
    def _key(state: Any) -> str:
        return _thread() or f"run-{state.get('handfast_run', '')}"

    def _here(self, state: Any) -> tuple[str, Conversation]:
        key = self._key(state)
        old = [str(m.name or "unknown") for m in state["messages"] if isinstance(m, ToolMessage)]
        old += [PROVIDER for m in state["messages"] if provider_ran(m)]
        return key, self.conversation(key, old)

    # ------------------------------------------------------------------ a rule for a tool that is not there
    def _names(self, request: Any) -> None:
        if self._checked_names:
            return
        self._checked_names = True
        have = [t.get("name", "") if isinstance(t, dict) else t.name for t in request.tools]
        if missing := self.unknown(have):
            warnings.warn(f"Handfast has rules for tools this agent does not have: {missing}", stacklevel=2)
        theirs = [t.get("type") for t in request.tools if isinstance(t, dict) and "function" not in t]
        if theirs := [str(t) for t in theirs if t and t != "custom"]:
            warnings.warn(f"The model provider runs {theirs} itself. Handfast cannot check those calls", stacklevel=2)

    def wrap_model_call(self, request: Any, handler: Callable[[Any], Any]) -> Any:
        self._names(request)
        return handler(request)

    async def awrap_model_call(self, request: Any, handler: Callable[[Any], Awaitable[Any]]) -> Any:
        self._names(request)
        return await handler(request)

    # ------------------------------------------------------------------ the calls of one model turn
    def _turn(self, state: Any) -> tuple[str, Conversation, list[Any], list[Result]] | None:
        last = state["messages"][-1] if state["messages"] else None
        if provider_ran(last):
            self._here(state)[1].outside(PROVIDER)
        if not isinstance(last, AIMessage) or not last.tool_calls:
            return None
        key, c = self._here(state)
        return key, c, last.tool_calls, self._judge(key, c, last.tool_calls)

    @staticmethod
    def _judge(key: str, c: Conversation, tcs: list[Any]) -> list[Result]:
        return c.judge([(tc["name"], tc["args"], step_key(key, str(tc["id"]))) for tc in tcs])

    @staticmethod
    def _request(c: Conversation, asked: list[tuple[Any, Result]]) -> dict[str, Any]:
        return {
            "action_requests": [
                {"name": tc["name"], "args": tc["args"], "description": c.card(r).render()} for tc, r in asked
            ],
            "review_configs": [
                {"action_name": tc["name"], "allowed_decisions": ["approve", "reject"]} for tc, _ in asked
            ],
        }

    def _settle(self, key: str, c: Conversation, tcs: list[Any], results: list[Result], yes: list[bool]) -> None:
        """Keep the outcome for each call. After an answer, the calls nobody refused are judged again together."""
        out: dict[str, Result | str] = {tc["id"]: r for tc, r in zip(tcs, results, strict=True)}
        answers = iter(yes)
        left = []
        for tc, r in zip(tcs, results, strict=True):
            if yes and _open_question(r):
                if not next(answers):
                    out[tc["id"]] = SAID_NO
                    continue
                c.approve(r)
            left.append(tc)
        if yes and left:
            out.update({tc["id"]: r for tc, r in zip(left, self._judge(key, c, left), strict=True)})
        for tc in tcs:
            self._judged[step_key(key, str(tc["id"]))] = (tc["args"], out[tc["id"]])

    def after_model(self, state: Any, runtime: Any) -> None:
        if (turn := self._turn(state)) is None:
            return
        key, c, tcs, results = turn
        asked = [(tc, r) for tc, r in zip(tcs, results, strict=True) if _open_question(r)]
        yes: list[bool] = []
        if asked and self.ask is not None:
            for _, r in asked:
                got = self.ask(c.card(r))
                if inspect.isawaitable(got):
                    getattr(got, "close", lambda: None)()
                    raise TypeError("ask is async: run the agent with ainvoke or astream")
                yes.append(got is True)
        elif asked:
            yes = _answers(interrupt(self._request(c, asked)), len(asked))
        self._settle(key, c, tcs, results, yes)

    async def aafter_model(self, state: Any, runtime: Any) -> None:
        if (turn := self._turn(state)) is None:
            return
        key, c, tcs, results = turn
        asked = [(tc, r) for tc, r in zip(tcs, results, strict=True) if _open_question(r)]
        yes: list[bool] = []
        if asked and self.ask is not None:
            for _, r in asked:
                got = self.ask(c.card(r))
                yes.append((await got if inspect.isawaitable(got) else got) is True)
        elif asked:
            yes = _answers(interrupt(self._request(c, asked)), len(asked))
        self._settle(key, c, tcs, results, yes)

    # ------------------------------------------------------------------ one tool call
    def _start(self, request: Any) -> tuple[Conversation, Result, ToolMessage | None]:
        tc = request.tool_call
        key, c = self._here(request.state)
        step = step_key(key, str(tc["id"]))
        args, res = self._judged.pop(step, (None, None))
        if res is None or args != tc["args"]:  # after a restart, or changed on the way: judge what arrived
            res = self._judge(key, c, [tc])[0]

        def refuse(text: str, status: str = "error") -> ToolMessage:
            return ToolMessage(content=text, tool_call_id=tc["id"], name=tc["name"], status=status)

        if isinstance(res, str):
            return c, Result("deny", []), refuse(res)
        if not res.allowed:
            return c, res, refuse(res.message)
        return c, res, None if c.begin(res) else refuse(DONE, "success")

    def wrap_tool_call(self, request: Any, handler: Callable[[Any], Any]) -> Any:
        c, res, refused = self._start(request)
        if refused is not None:
            return refused
        name = request.tool_call["name"]
        here = STEP.set(Step(c, res, request.tool_call["args"]))
        try:
            out = handler(request)
        except GraphBubbleUp:  # the tool itself paused the graph and will run again
            c.suspend(res)
            raise
        except BaseException:
            c.end(res, name, ok=False)
            raise
        finally:
            STEP.reset(here)
        c.end(res, name)
        return out

    async def awrap_tool_call(self, request: Any, handler: Callable[[Any], Awaitable[Any]]) -> Any:
        c, res, refused = self._start(request)
        if refused is not None:
            return refused
        name = request.tool_call["name"]
        here = STEP.set(Step(c, res, request.tool_call["args"]))
        try:
            out = await handler(request)
        except GraphBubbleUp:
            c.suspend(res)
            raise
        except BaseException:
            c.end(res, name, ok=False)
            raise
        finally:
            STEP.reset(here)
        c.end(res, name)
        return out


def _open_question(r: Result) -> bool:
    return r.verdict == "ask" and not r.parked


def _answers(got: Any, n: int) -> list[bool]:
    """Only a clear yes is a yes. A wrong number of answers is no for all of them."""
    decisions = got.get("decisions") if isinstance(got, dict) else got
    if not isinstance(decisions, list) or len(decisions) != n:
        return [False] * n
    return [isinstance(d, dict) and d.get("type") == "approve" for d in decisions]
