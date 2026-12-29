"""Handfast for A2A, in one line on either side. EXPERIMENTAL, like the profile below it.

    from handfast.a2a import Handfast, HandfastServer

    set_global(sequential(Handfast("https://helper.example")))                         # you send messages to it
    DefaultRequestHandlerV2(..., plugins=sequential(HandfastServer("https://helper.example")))  # you are it

``set_global`` and ``sequential`` are in ``a2a.plugins.manager``. Set it before a client is made. It then covers
every A2A client in the process, ADK's ``RemoteA2aAgent`` included.

The receiver refuses a message without proof, a changed one and one that was sent before.
"""

from __future__ import annotations

import uuid
from typing import Any

from handfast.authorization.tokens import issue_grant
from handfast.core.objects import Permit
from handfast.guard import Guard
from handfast.oversight.charter import Charter
from handfast.oversight.signing import Trust
from handfast.profiles.a2a import (
    _STATE,
    CANCEL_TOOL,
    TASK_TOOL,
    HandfastClientPlugin,
    HandfastServerPlugin,
    NotSent,
    agent_extension,
    manifests,
)
from handfast.verifier import Verifier
from handfast.wire import DEV_KEYS, Keys, Path


class Handfast(HandfastClientPlugin):
    """Signs each message to one agent, up to ``messages`` in ``hours``. After that it raises ``NotSent``.

    ``to`` is the agent's address, or the name on its card. Messages to other agents pass without a signature:
    they must not hold a proof that was made for this one.
    """

    def __init__(self, to: str, *, keys: str | Path = DEV_KEYS, messages: int = 20, hours: float = 24) -> None:
        pair = Keys(keys)
        permits = (
            Permit(tool=TASK_TOOL, unattended=True, max_calls=messages),
            Permit(tool=CANCEL_TOOL, args={"id": "any"}, max_calls=messages),
        )
        charter = Charter.draft(task_id=f"a2a-{uuid.uuid4().hex}", permits=permits, expires_in=int(hours * 3600))
        guard = Guard(charter.sign(pair.person), manifests(to), trust=Trust(pair.person))
        grant = issue_grant(guard.state.chains["root"][0], pair.person, pair.agent.public()["jwk"])
        super().__init__(guard, [grant], pair.agent, audience=to)

    def _is_for(self, call: Any) -> bool:
        where = getattr(call.interface, "url", None)
        return self.audience in (str(where).rstrip("/"), where, call.agent_card.name)

    async def before_client_request(self, request: Any) -> None:
        if self._is_for(request):
            await super().before_client_request(request)

    async def after_client_request(self, response: Any) -> None:
        if _STATE in response.context.state:  # only what was signed here
            await super().after_client_request(response)


class HandfastServer(HandfastServerPlugin):
    """Refuses each message that does not carry proof from a person you trust.

    name:   what this agent calls itself, normally its address. The sender signs for exactly this name.
    trust:  the public keys you accept: the ``person.pub.json`` that ``handfast init`` writes.
    uses:   a file that keeps used envelopes and counts, so a restart does not forget them.
    """

    def __init__(self, name: str, *, trust: Any = "person.pub.json", uses: str | None = None) -> None:
        self.stopped: set[str] = set()
        super().__init__(
            Verifier(
                name,
                trust if isinstance(trust, Trust) else Trust.load(trust),
                manifests=manifests(name),
                status=lambda task: task not in self.stopped,
                uses=uses,
            )
        )

    def stop(self, task: str) -> None:
        self.stopped.add(task)


__all__ = ["Handfast", "HandfastServer", "NotSent", "agent_extension"]
