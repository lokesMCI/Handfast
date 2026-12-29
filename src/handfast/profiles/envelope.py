"""The envelope (7.2): one signed object sent with each request."""

from __future__ import annotations

import secrets
from collections.abc import Mapping, Sequence
from typing import Any

from handfast.core.labels import LOST, Label
from handfast.core.objects import Action
from handfast.oversight.signing import Signer

VERSION = "0.3"
# Names under addresses the project owns (7.1). They are identifiers: nothing is fetched from them.
URI = "https://github.com/lokesMCI/Handfast/ext/guard/v0"
MCP_EXTENSION = "io.github.lokesmci/handfast-guard"
MCP_KEY = "io.github.lokesmci/handfast-envelope"


def _label(lab: Label) -> dict[str, Any]:
    return {
        "i": lab.integrity,
        "r": lab.readers if isinstance(lab.readers, str) else list(lab.readers),
        "src": lab.source,
    }


def read_labels(body: Mapping[str, Any], args: Mapping[str, Any]) -> dict[str, Label]:
    """One label for each argument as received. Missing or malformed: the lowest one."""
    sent = body.get("labels")
    out: dict[str, Label] = {}
    for k in args:
        raw = sent.get(f"/{k}") if isinstance(sent, dict) else None
        try:
            out[k] = Label(integrity=raw["i"], readers=raw["r"], source=raw["src"]) if raw else LOST
        except Exception:
            out[k] = LOST
    return out


def seal(
    action: Action,
    grants: Sequence[str],
    signer: Signer,
    *,
    audience: str,
    now: float,
    ttl: int = 60,
    approval: str | None = None,
    duties: Sequence[Mapping[str, str]] = (),
    status: str | None = None,
) -> str:
    """Sign an envelope for an action the local gate allowed. The signer is the holder of the last grant."""
    body: dict[str, Any] = {
        "v": VERSION,
        "task": action.task,
        "aud": audience,
        "action": {
            "id": action.action_id,
            "step": action.step_key,
            "tool": action.tool,
            "digest": action.digest,
            "class": action.class_,
            "pins": dict(action.pins),
            "filled": list(action.filled),
            "server_key": action.server_key,
            "tool_pin": action.tool_pin,
            "destination": action.destination,
        },
        "grants": list(grants),
        "labels": {f"/{k}": _label(v) for k, v in action.origins.items()},
        "duties": [dict(d) for d in duties],
        "iat": int(now),
        "exp": int(now) + ttl,
        "nonce": secrets.token_urlsafe(16),
    }
    if approval:
        body["approval"] = approval
    if status:
        body["status"] = status
    return signer.sign(body, "envelope")
