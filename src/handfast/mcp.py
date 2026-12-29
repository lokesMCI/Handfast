"""Handfast for MCP, in one line on either side.

    from handfast.mcp import Handfast, HandfastServer

    client = Client(url, middleware=[Handfast(reads=["read_invoice"])])             # you call tools
    server = MCPServer("bank", middleware=[HandfastServer("https://pay.example")])  # you offer tools

The client side takes the rules of :class:`handfast.plug.Plug`. With ``to`` it also signs each call, so the
server side can check it. An agent built with LangGraph or ADK needs the client line only for that proof: the
plugin there already checks the MCP tools it uses. Then write ``Handfast(to="bank")`` without rules. A call that is
the very tool call the agent's plugin allowed, same name and same values, is signed on that decision.
"""

from __future__ import annotations

import inspect
import uuid
from collections.abc import Mapping
from typing import Any

from mcp_types import CallToolResult, TextContent

from handfast.core.canonical import digest_of
from handfast.guard import REFUSAL
from handfast.plug import DONE, STEP, Plug, plain
from handfast.profiles.mcp import HandfastServerMiddleware, client_meta
from handfast.wire import DEV_KEYS, Keys, Path, service_verifier

READS_TEXT = frozenset({"resources/read", "prompts/get"})


def _refused(text: str) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=text)], isError=True)


class Handfast(Plug):
    """Checks each ``tools/call`` before it is sent. One client is one conversation.

    ``ask`` is the only way to reach a person here: MCP clients have no pause of their own. Without it,
    a call that needs a person is refused.
    ``to``: the name the server gave itself in ``HandfastServer``. Calls are then signed with ``keys``.
    """

    def __init__(self, *, to: str | None = None, keys: str | Path = DEV_KEYS, **rules: Any) -> None:
        super().__init__(**rules)
        self.to = to
        self._keys = Keys(keys) if to else None
        self.key = f"mcp-{uuid.uuid4().hex}"
        self._waiting: dict[str, str] = {}

    async def __call__(self, message: Any, call_next: Any) -> Any:
        c = self.conversation(self.key)
        if message.method != "tools/call":
            got = await call_next(message)
            if message.method in READS_TEXT:
                with c.lock:
                    c.guard.observe("untrusted", source=message.method)
            return got
        name, args = str(message.params.get("name")), dict(message.params.get("arguments") or {})
        step_now = STEP.get()
        if self._keys is not None and step_now is not None and step_now.result.action is not None:
            c0, act = step_now.conversation, step_now.result.action
            if act.tool == name and plain(step_now.args) == plain(args):  # the agent's own plugin decided this call
                try:
                    token = self._keys.envelope(c0, act, args, self.to or "", act.digest in c0.approved)
                except Exception:  # not signed, so not sent
                    return _refused(REFUSAL)
                return await call_next(message.with_meta(client_meta(token)))
        same = digest_of([name, plain(args)], b"handfast/mcp-call/v1")
        again = "inputResponses" in message.params or "requestState" in message.params
        step = self._waiting.pop(same, None) if again else None  # the server asked for input: the same step goes on
        call: tuple[str, Mapping[str, Any], str] = (name, args, step or f"mcp:{uuid.uuid4().hex}")
        res, approved = c.judge([call])[0], False
        if res.verdict == "ask" and not res.parked and self.ask is not None:
            said = self.ask(c.card(res))
            if (await said if inspect.isawaitable(said) else said) is True:
                approved = c.approve(res)
                res = c.judge([call])[0]
        if not res.allowed or res.action is None:
            return _refused(REFUSAL)
        if self._keys is not None:
            try:
                token = self._keys.envelope(c, res.action, args, self.to or "", approved)
            except Exception:  # not signed, so not sent
                return _refused(REFUSAL)
            message = message.with_meta(client_meta(token))
        if not c.begin(res):
            return _refused(DONE)
        try:
            out = await call_next(message)
        except BaseException:
            c.end(res, name, ok=False)
            raise
        if isinstance(out, dict) and out.get("resultType") == "input_required":
            c.suspend(res)
            self._waiting[same] = call[2]
            with c.lock:
                c.guard.observe("untrusted", source=f"tool:{name}")
        else:
            c.end(res, name)
        return out


class HandfastServer(HandfastServerMiddleware):
    """Refuses each tool call that does not carry proof from a person you trust.

    name:   what this server calls itself. The client signs for exactly this name.
    trust:  the public keys you accept: the ``person.pub.json`` that ``handfast init`` writes.
    reads:  tools that only read.
    uses:   a file that keeps used envelopes and counts, so a restart does not forget them.
    """

    def __init__(self, name: str, *, trust: Any = "person.pub.json", reads: Any = (), uses: str | None = None) -> None:
        self.stopped: set[str] = set()
        super().__init__(service_verifier(name, trust, reads, uses, self.stopped))

    def stop(self, task: str) -> None:
        """Nothing more is accepted for this task. ``outcomes[-1].body["task"]`` has the name of the last one."""
        self.stopped.add(task)


__all__ = ["Handfast", "HandfastServer"]
