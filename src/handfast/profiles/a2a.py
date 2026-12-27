"""A2A profile (a2a-sdk 1.4.1). EXPERIMENTAL.

A2A agents are opaque: the caller cannot see the other side's tools. So over A2A the envelope
carries only what both sides understand (7.5): who granted what, for which audience, until
when, and whether the task was stopped. The check lives in ``wrap_server_call`` because the
SDK swallows errors raised in ``after_*`` hooks.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from a2a.plugins.base import ServerPlugin
from a2a.types import AgentExtension
from a2a.utils.errors import InvalidRequestError

from handfast.profiles.envelope import URI
from handfast.verifier import Verifier

TASK_TOOL = "a2a.send_message"
CANCEL_TOOL = "a2a.cancel_task"  # its own permit, bound to the task it cancels
CHECKED = {"send_message": TASK_TOOL, "send_message_stream": TASK_TOOL, "cancel_task": CANCEL_TOOL}


def agent_extension(required: bool = True) -> AgentExtension:
    return AgentExtension(uri=URI, description="Handfast: signed grants with each request", required=required)


def _token(payload: Any) -> str | None:
    for holder in (payload, getattr(payload, "message", None)):
        meta = getattr(holder, "metadata", None)
        try:
            if meta is not None and URI in meta:
                return str(meta[URI])
        except Exception:
            continue
    return None


class HandfastServerPlugin(ServerPlugin):  # type: ignore[misc]
    name = "handfast"

    def __init__(self, verifier: Verifier) -> None:
        self.verifier = verifier
        self.outcomes: list[Any] = []

    async def wrap_server_call(self, request: Any, call: Callable[[], Awaitable[Any]]) -> Any:
        if request.method in CHECKED:
            tool = CHECKED[request.method]
            args = {"id": str(getattr(request.payload, "id", ""))} if tool == CANCEL_TOOL else {}
            out = self.verifier.check(_token(request.payload), tool, args)
            self.outcomes.append(out)
            if not out.ok:  # the protocol's own way to refuse a request; no reason is given to the caller
                raise InvalidRequestError(message="This request was not accepted.")
        return await call()
