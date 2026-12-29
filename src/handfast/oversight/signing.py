"""Signatures: Ed25519 keys and JWS compact tokens (RFC 7515), through ``joserfc``.

Nothing here is a new format: the payload is the canonical JSON of the record, the token
is a standard JWS, and the ``typ`` header says which record it is so one cannot be passed
off as another.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from joserfc import jws
from joserfc.jwk import OKPKey

from handfast.core.canonical import canonical

ALG = "Ed25519"
Level = Literal["device", "login", "operator", "none"]


class SignatureError(ValueError):
    pass


@dataclass
class Signer:
    """A private key with a name. In development it lives in a file; in production on a device."""

    name: str
    key: OKPKey
    level: Level = "operator"

    @classmethod
    def generate(cls, name: str, level: Level = "operator") -> Signer:
        return cls(name, OKPKey.generate_key("Ed25519"), level)

    @classmethod
    def load(cls, path: str | Path) -> Signer:
        d = json.loads(Path(path).read_text())
        return cls(d["name"], OKPKey.import_key(d["jwk"]), d.get("level", "operator"))

    def save(self, path: str | Path) -> None:
        p = Path(path)
        p.write_text(json.dumps({"name": self.name, "level": self.level, "jwk": self.key.as_dict(private=True)}))
        p.chmod(0o600)

    @property
    def kid(self) -> str:
        return str(self.key.thumbprint())

    def public(self) -> dict[str, Any]:
        return {"name": self.name, "level": self.level, "jwk": self.key.as_dict(private=False)}

    def sign(self, payload: Mapping[str, Any], typ: str) -> str:
        header = {"alg": ALG, "kid": self.kid, "typ": f"handfast-{typ}+jws"}
        return str(jws.serialize_compact(header, canonical(dict(payload)), self.key, algorithms=[ALG]))


class Trust:
    """The public keys this side accepts, by key ID."""

    def __init__(self, *keys: Signer | Mapping[str, Any]) -> None:
        self.keys: dict[str, dict[str, Any]] = {}
        for k in keys:
            self.add(k)

    def add(self, k: Signer | Mapping[str, Any]) -> None:
        pub = k.public() if isinstance(k, Signer) else dict(k)
        self.keys[OKPKey.import_key(pub["jwk"]).thumbprint()] = pub

    @classmethod
    def load(cls, path: str | Path) -> Trust:
        return cls(*json.loads(Path(path).read_text()))

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(list(self.keys.values()), indent=2))


@dataclass(frozen=True)
class Verified:
    payload: dict[str, Any]
    name: str
    level: str
    kid: str


def verify(token: str, trust: Trust, typ: str) -> Verified:
    """Check a token against the trusted keys. Any doubt raises ``SignatureError``."""
    try:
        head = jws.extract_compact(token.encode()).protected
        pub = trust.keys.get(str(head.get("kid")))
        if pub is None:
            raise SignatureError("the signing key is not trusted")
        if head.get("typ") != f"handfast-{typ}+jws" or head.get("alg") != ALG:
            raise SignatureError("wrong kind of token")
        obj = jws.deserialize_compact(token, OKPKey.import_key(pub["jwk"]), algorithms=[ALG])
        payload = json.loads(obj.payload)
    except SignatureError:
        raise
    except Exception as e:
        raise SignatureError("the signature does not verify") from e
    return Verified(payload, str(pub.get("name", "")), str(pub.get("level", "operator")), str(head["kid"]))


def same_payload(token: str, trust: Trust, typ: str, expected: Mapping[str, Any]) -> Verified:
    v = verify(token, trust, typ)
    if canonical(v.payload) != canonical(dict(expected)):
        raise SignatureError("the signature is for a different record")
    return v
