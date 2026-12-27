"""The verifier: a service checks an envelope itself, with the same fixed rules (7.2, 8.10).

It never trusts the sender's verdict. It recomputes the digest from the call as received,
checks the grant chain from root to leaf, and refuses anything it cannot check.
"""

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from joserfc import jws
from joserfc.jwk import OKPKey

from handfast.authorization.tokens import GrantError, check_chain
from handfast.core.canonical import action_digest
from handfast.core.limits import passes
from handfast.core.objects import GrantLink
from handfast.core.values import check_value
from handfast.oversight.signing import ALG, SignatureError, Trust, verify
from handfast.profiles.envelope import VERSION

MAX_LIFE = 300


@dataclass(frozen=True)
class Outcome:
    ok: bool
    rule: str = ""
    reason: str = ""  # for the developer and the receipt, never for the model
    body: dict[str, Any] = field(default_factory=dict)
    links: tuple[GrantLink, ...] = ()
    duties: tuple[dict[str, str], ...] = ()

    @property
    def message(self) -> str:
        return "" if self.ok else "This action was not carried out."


class Nonces:
    """Numbers used once. With a file path the record is durable and shared by all copies."""

    def __init__(self, path: str | None = None) -> None:
        self.db = sqlite3.connect(path or ":memory:", isolation_level=None, check_same_thread=False)
        self.db.execute(
            "create table if not exists nonce (task text, nonce text, exp integer, primary key (task, nonce))"
        )

    def use(self, task: str, nonce: str, exp: int) -> bool:
        try:
            self.db.execute("insert into nonce values (?, ?, ?)", (task, nonce, exp))
            return True
        except sqlite3.Error:
            return False


class Verifier:
    def __init__(
        self,
        audience: str,
        accepted_issuers: Trust,
        *,
        status: Callable[[str], bool] | None = None,
        uses: str | Nonces | None = None,
        missing: Literal["deny", "pass"] = "deny",
        approvers: Trust | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.audience, self.issuers, self.status, self.missing = audience, accepted_issuers, status, missing
        self.approvers = approvers or accepted_issuers
        self.nonces = uses if isinstance(uses, Nonces) else Nonces(uses.removeprefix("sqlite:///") if uses else None)
        self.clock = clock

    def check(self, token: str | None, tool: str, args: Mapping[str, Any] | None) -> Outcome:
        """Never raises: any failure is a refusal."""
        try:
            return self._check(token, tool, dict(args or {}))
        except (GrantError, SignatureError) as e:
            return Outcome(False, "G1", str(e))
        except Exception as e:
            return Outcome(False, "G0", f"the envelope could not be checked ({type(e).__name__})")

    def _check(self, token: str | None, tool: str, args: dict[str, Any]) -> Outcome:
        if not token:
            if self.missing == "pass":
                return Outcome(True, reason="no envelope; this server accepts calls without one")
            return Outcome(False, "G1", "no envelope")
        now = self.clock()
        raw = jws.extract_compact(token.encode())
        if raw.protected.get("typ") != "handfast-envelope+jws" or raw.protected.get("alg") != ALG:
            return Outcome(False, "G0", "wrong kind of token")
        body = json.loads(raw.payload)
        if str(body.get("v", "")).split(".")[0] != VERSION.split(".")[0]:
            return Outcome(False, "G0", "unknown version")
        links, holder_key = check_chain(list(body["grants"]), self.issuers, now)
        jws.deserialize_compact(token, OKPKey.import_key(holder_key), algorithms=[ALG])  # raises if not the holder
        if body["aud"] != self.audience or links[-1].audience not in ("self", self.audience):
            return Outcome(False, "G1", "the envelope is for another audience")
        if not (body["iat"] - 5 <= now < body["exp"]) or body["exp"] - body["iat"] > MAX_LIFE:
            return Outcome(False, "G1", "the envelope is not current")
        act = body["action"]
        if any(link.task != body["task"] for link in links) or act["tool"] != tool:
            return Outcome(False, "G2", "the envelope is for another task or tool")
        check_value(args)
        digest = action_digest(
            {
                "task": body["task"],
                "action_id": act["id"],
                "step_key": act["step"],
                "tool": tool,
                "server_key": act.get("server_key", ""),
                "tool_pin": act.get("tool_pin", ""),
                "args": args,
                "filled": list(act.get("filled", [])),
                "destination": act.get("destination"),
                "class": act["class"],
                "pins": act.get("pins", {}),
            }
        )
        if digest != act["digest"]:
            return Outcome(False, "G0", "the call as received is not the action that was signed")
        unattended = True
        for link in links:  # every link must allow this exact call
            fits = [
                p
                for p in link.permits
                if p.tool == tool and set(args) <= set(p.args) and all(passes(p.args[k], v) for k, v in args.items())
            ]
            if not fits:
                return Outcome(False, "G3", f"grant {link.id} does not allow this call")
            unattended = unattended and any(p.unattended for p in fits)
        if act["class"] == "R3":
            if self.status is None:
                return Outcome(False, "G1", "an irreversible action needs an online stop check, and none is set up")
            if not unattended:
                ap = body.get("approval")
                if not ap:
                    return Outcome(False, "G8", "irreversible, no approval")
                if verify(ap, self.approvers, "approval").payload.get("digest") != digest:
                    return Outcome(False, "G8", "the approval is for another action")
        if self.status is not None and not self.status(body["task"]):
            return Outcome(False, "G1", "the task was stopped")
        if not self.nonces.use(body["task"], body["nonce"], body["exp"]):
            return Outcome(False, "G1", "this envelope was used before")
        duties = tuple({**d, "state": "unobserved"} for d in body.get("duties", []))
        return Outcome(True, body=body, links=tuple(links), duties=duties)


__all__ = ["Nonces", "Outcome", "Verifier"]
