"""Grants as a plain chain of JWS tokens (7.2). Each link is signed by the holder of the link
before it and may only narrow it. No new token format: the token is a standard JWS."""

from __future__ import annotations

import json
from typing import Any

from joserfc import jws
from joserfc.jwk import OKPKey

from handfast.core.canonical import sha256_hex
from handfast.core.grants import narrow
from handfast.core.objects import GrantLink
from handfast.oversight.signing import ALG, SignatureError, Signer, Trust, verify

MAX_DEPTH = 8


class GrantError(ValueError):
    pass


def _hash(token: str) -> str:
    return "sha256:" + sha256_hex(token.encode())


def issue_grant(link: GrantLink, signer: Signer, holder_key: dict[str, Any], parent: str | None = None) -> str:
    """Sign a grant for the holder of ``holder_key``. ``parent`` is the token this one narrows."""
    body = {
        "grant": link.model_dump_json(by_alias=True),
        "holder_key": dict(holder_key),
        "parent": _hash(parent) if parent else None,
    }
    return signer.sign(body, "grant")


def _unverified(token: str) -> dict[str, Any]:
    out = json.loads(jws.extract_compact(token.encode()).payload)
    if not isinstance(out, dict):
        raise GrantError("not a grant")
    return out


def check_chain(tokens: list[str], trust: Trust, now: float) -> tuple[list[GrantLink], dict[str, Any]]:
    """Check from root to leaf. Returns the links and the key of the last holder. Any doubt raises."""
    if not tokens or len(tokens) > MAX_DEPTH:  # checked before any signature
        raise GrantError("no grants, or the chain is too deep")
    links: list[GrantLink] = []
    holder_key: dict[str, Any] | None = None
    prev: str | None = None
    try:
        for t in tokens:
            if holder_key is None:
                body = verify(t, trust, "grant").payload  # the root: signed by an accepted issuer
            else:
                head = jws.extract_compact(t.encode()).protected
                if head.get("typ") != "handfast-grant+jws" or head.get("alg") != ALG:
                    raise GrantError("wrong kind of token")
                obj = jws.deserialize_compact(t, OKPKey.import_key(holder_key), algorithms=[ALG])
                body = json.loads(obj.payload)
            link = GrantLink.model_validate_json(body["grant"])
            if body.get("parent") != (_hash(prev) if prev else None):
                raise GrantError("a grant does not follow from the one before it")
            if link.expires_at is not None and now >= link.expires_at:
                raise GrantError("a grant has expired")
            if links:
                up = links[-1]
                if link.task != up.task or any(narrow(p, list(up.permits)) is None for p in link.permits):
                    raise GrantError("a grant is wider than the one before it")
                if up.expires_at is not None and (link.expires_at is None or link.expires_at > up.expires_at):
                    raise GrantError("a grant outlives the one before it")
            links.append(link)
            holder_key, prev = dict(body["holder_key"]), t
    except (GrantError, SignatureError):
        raise
    except Exception as e:
        raise GrantError("a grant does not verify") from e
    assert holder_key is not None
    return links, holder_key
