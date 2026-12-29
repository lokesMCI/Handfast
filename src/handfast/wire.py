"""Keys and envelopes for the one-line plugins: what the sender signs and what the receiver accepts.

``handfast init`` writes a person key and an agent key into one folder. That is for development. While the
person's key sits next to the agent, the proof shows which installation sent a call, not that a person
signed it. For real use keep that key elsewhere and use ``issue_grant`` and ``seal`` (docs/guide.md).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from handfast.authorization.tokens import issue_grant
from handfast.core.objects import Action
from handfast.oversight.signing import Signer, Trust
from handfast.plug import Conversation
from handfast.profiles.envelope import seal
from handfast.verifier import Verifier

DEV_KEYS = ".handfast"


class Keys:
    def __init__(self, folder: str | Path) -> None:
        where = Path(folder)
        if not (where / "person.key.json").exists():
            raise FileNotFoundError(f"no keys in {where}/. Run `handfast init` first.")
        self.person = Signer.load(where / "person.key.json")
        self.agent = Signer.load(where / "agent.key.json")

    def envelope(self, c: Conversation, action: Action, args: Mapping[str, Any], to: str, approved: bool) -> str:
        """Sign the call exactly as it is sent, with a grant that carries this conversation's limits."""
        with c.lock:
            root = c.guard.state.chains["root"][0]
            now = c.guard.clock()
        permits = tuple(
            p.model_copy(update={"args": {k: v for k, v in p.args.items() if k in args}})
            if p.tool == action.tool
            else p
            for p in root.permits
        )
        grant = issue_grant(
            root.model_copy(update={"permits": permits, "audience": to}), self.person, self.agent.public()["jwk"]
        )
        sent = action.model_copy(
            update={"args": dict(args), "origins": {k: v for k, v in action.origins.items() if k in args}}
        )
        yes = self.person.sign({"digest": sent.digest}, "approval") if approved else None
        return seal(sent, [grant], self.agent, audience=to, now=now, approval=yes)


def service_verifier(
    name: str, trust: Trust | str | Path, reads: Iterable[str], uses: str | None, stopped: set[str]
) -> Verifier:
    return Verifier(
        name,
        trust if isinstance(trust, Trust) else Trust.load(trust),
        manifests={t: {"class": "R0", "egress": False} for t in reads},
        status=lambda task: task not in stopped,
        uses=uses,
    )


__all__ = ["DEV_KEYS", "Keys", "Path", "service_verifier"]
