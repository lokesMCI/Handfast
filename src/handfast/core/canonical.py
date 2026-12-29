"""Canonical JSON (RFC 8785) and the action digest of section 3.11. No I/O."""

from __future__ import annotations

import hashlib
import secrets
from typing import Any

import rfc8785

from handfast.core.values import check_value

DIGEST_DOMAIN = b"handfast/action/v1"
DIGEST_FIELDS = (
    "task",
    "action_id",
    "step_key",
    "tool",
    "server_key",
    "tool_pin",
    "args",
    "filled",
    "destination",
    "class",
    "pins",
)


def canonical(obj: Any) -> bytes:
    """Canonical bytes of a JSON value. Floats and unsafe integers are refused first."""
    check_value(obj)
    out: bytes = rfc8785.dumps(obj)
    return out


def sha256_hex(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def digest_of(obj: Any, domain: bytes = DIGEST_DOMAIN) -> str:
    """SHA-256 over the domain text, a zero byte and the canonical JSON."""
    return sha256_hex(domain + b"\x00" + canonical(obj))


def action_digest(fields: dict[str, Any]) -> str:
    """Digest of an action. ``fields`` must hold exactly the names of section 3.11."""
    missing = [k for k in DIGEST_FIELDS if k not in fields]
    unknown = [k for k in fields if k not in DIGEST_FIELDS]
    if missing or unknown:
        raise ValueError(f"digest fields: missing {missing}, unknown {unknown}")
    body = dict(fields)
    body["filled"] = sorted(body["filled"])
    return digest_of(body)


def effect_fingerprint(fields: dict[str, Any], holder: str) -> str:
    """The same action whatever its step: used to notice 'the same R3 action again'."""
    body = {k: v for k, v in fields.items() if k not in ("action_id", "step_key")}
    body["filled"] = sorted(body["filled"])
    body["holder"] = holder
    return digest_of(body, b"handfast/effect/v1")


def step_key(run_id: str, tool_call_id: str) -> str:
    """The host's run ID plus its tool-call ID, so a replayed step gets the same key."""
    if not run_id or not tool_call_id:
        raise ValueError("a step key needs a run ID and a tool-call ID")
    return f"{len(run_id)}:{run_id}/{tool_call_id}"


def new_id(prefix: str) -> str:
    """A random identifier such as ``a_...``."""
    return f"{prefix}_{secrets.token_urlsafe(16)}"
