"""A2A profile (a2a-sdk 1.4.1). EXPERIMENTAL.

A2A agents are opaque: the caller cannot see the other side's tools. So over A2A the envelope
says who granted what, for which audience, until when, and which exact message was agreed to.
The receiver hashes the request as it arrived; a changed word, file link, data field or reply
address no longer matches the signature.

The server check lives in ``wrap_server_call`` because the SDK swallows errors raised in
``after_*`` hooks. ``HandfastClientPlugin`` runs after the client has filled in its own defaults,
so what is signed is what is sent.
"""

from __future__ import annotations

import hashlib
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

import rfc8785
from a2a.extensions.common import HTTP_EXTENSION_HEADER
from a2a.plugins.base import ClientPlugin, ServerPlugin
from a2a.types import AgentExtension
from a2a.utils.errors import InvalidRequestError
from google.protobuf.json_format import MessageToDict

from handfast.guard import Guard, Result
from handfast.oversight.signing import Signer
from handfast.profiles.envelope import URI, seal
from handfast.verifier import Verifier

TASK_TOOL = "a2a.send_message"
CANCEL_TOOL = "a2a.cancel_task"  # its own permit, bound to the task it cancels
CHECKED = {"send_message": TASK_TOOL, "send_message_streaming": TASK_TOOL, "cancel_task": CANCEL_TOOL}
READS = frozenset(
    {
        "get_task",
        "list_tasks",
        "subscribe",
        "get_task_push_notification_config",
        "list_task_push_notification_configs",
        "get_extended_agent_card",
    }
)
"""Methods that change nothing. They pass without an envelope: who may read is the host's own login."""

MESSAGE_DOMAIN = b"handfast/a2a-message/v1"
_STATE = "handfast"


def agent_extension(required: bool = True) -> AgentExtension:
    return AgentExtension(uri=URI, description="Handfast: signed grants with each request", required=required)


def manifests(partner: str) -> dict[str, dict[str, Any]]:
    """The two A2A tools as facts for the gate. Both sides use the same ones; ``partner`` is the receiver."""
    return {
        TASK_TOOL: {"args": {"content": "content"}, "class": "R3", "destination": partner},
        CANCEL_TOOL: {"args": {"id": "control"}, "class": "R3", "egress": False},
    }


def _holder(payload: Any) -> Any:
    """The object whose metadata carries the envelope: the request, or else its message."""
    for holder in (payload, getattr(payload, "message", None)):
        meta = getattr(holder, "metadata", None)
        try:
            if meta is not None and URI in meta:
                return holder
        except Exception:
            continue
    return None


def _token(payload: Any) -> str | None:
    holder = _holder(payload)
    return None if holder is None else str(holder.metadata[URI])


def message_hash(request: Any) -> str:
    """SHA-256 of the whole request in its JSON form (RFC 8785), leaving out only the envelope itself."""
    body = type(request)()
    body.CopyFrom(request)
    holder = _holder(body)
    if holder is not None:
        del holder.metadata[URI]
        if not holder.metadata.fields:
            holder.ClearField("metadata")
    return "sha256:" + hashlib.sha256(MESSAGE_DOMAIN + b"\x00" + rfc8785.dumps(MessageToDict(body))).hexdigest()


def request_args(method: str, payload: Any) -> dict[str, str]:
    """The arguments of the action. Both sides compute them from the request they hold."""
    if CHECKED[method] == CANCEL_TOOL:
        return {"id": str(payload.id)}
    return {"content": message_hash(payload)}


class HandfastServerPlugin(ServerPlugin):  # type: ignore[misc]
    name = "handfast"

    def __init__(self, verifier: Verifier) -> None:
        self.verifier = verifier
        self.outcomes: list[Any] = []

    async def wrap_server_call(self, request: Any, call: Callable[[], Awaitable[Any]]) -> Any:
        # For a stream the SDK calls this once per event, with the same request object: judge it once.
        if request.method not in READS and not getattr(request, "_handfast_ok", False):
            if not self._accepts(request):  # the protocol's own way to refuse; the caller is given no reason
                raise InvalidRequestError(message="This request was not accepted.")
            request._handfast_ok = True
        return await call()

    def _accepts(self, request: Any) -> bool:
        tool = CHECKED.get(request.method)
        if tool is None:  # a method this profile does not know, or one that no grant can describe
            return False
        try:
            token, args = _token(request.payload), request_args(request.method, request.payload)
        except Exception:
            return False
        out = self.verifier.check(token, tool, args)
        self.outcomes.append(out)
        return bool(out.ok)


class NotSent(Exception):
    """The request did not leave. ``result`` has the verdict, and the card if a person must be asked."""

    def __init__(self, result: Result) -> None:
        super().__init__(result.message or "This action was not carried out.")
        self.result = result


class HandfastClientPlugin(ClientPlugin):  # type: ignore[misc]
    """Judges each outgoing request, then signs it. Raising is the only way this SDK lets a plugin cancel.

    The step key is the message ID, so sending the same message again is the same step."""

    name = "handfast"

    def __init__(
        self, guard: Guard, grants: Sequence[str], signer: Signer, *, audience: str, agent: str = "root"
    ) -> None:
        self.guard, self.grants, self.signer = guard, list(grants), signer
        self.audience, self.agent = audience, agent

    async def before_client_request(self, request: Any) -> None:
        tool = CHECKED.get(request.method)
        if tool is None:
            return
        payload = request.payload
        step = f"a2a:{payload.message.message_id}" if tool == TASK_TOOL else f"a2a:cancel:{payload.id}"
        res = self.guard.check_call(tool, request_args(request.method, payload), agent=self.agent, step_key=step)
        if not res.allowed or res.action is None or not self.guard.begin(res):
            raise NotSent(res)
        approval = next((a.signature for a in self.guard.state.approvals if a.digest == res.action.digest), "")
        payload.metadata[URI] = seal(
            res.action,
            self.grants,
            self.signer,
            audience=self.audience,
            now=self.guard.clock(),
            approval=approval or None,
        )
        params = dict(request.context.service_parameters or {})
        named = [x for x in params.get(HTTP_EXTENSION_HEADER, "").split(",") if x]
        params[HTTP_EXTENSION_HEADER] = ",".join([*named, *([] if URI in named else [URI])])
        request.context.service_parameters = params
        request.context.state[_STATE] = res

    async def after_client_request(self, response: Any) -> None:
        if response.is_final:
            res = response.context.state.pop(_STATE, None)
            if res is not None:
                self.guard.finish(res, "unknown" if response.error is not None else "done")
        if response.payload is not None:  # what the other agent says is outside text
            self.guard.observe("untrusted", agent=self.agent, source=f"agent:{self.audience}")
