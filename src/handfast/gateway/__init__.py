"""The gateway (enforced mode): it holds the credentials, so an effect needs a grant it can check.

The agent's process is treated as hostile. It has no credential; it sends an envelope, and the
gateway verifies it, starts each step at most once, and writes the receipt itself.
"""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from handfast.core.canonical import new_id
from handfast.core.objects import Receipt
from handfast.verifier import Verifier


@dataclass(frozen=True)
class GatewayResult:
    ok: bool
    output: Any = None
    message: str = ""
    replay: bool = False
    reason: str = ""  # for the operator


class Gateway:
    def __init__(
        self, verifier: Verifier, credentials: Mapping[str, str] | None = None, path: str | None = None
    ) -> None:
        self.verifier = verifier
        self._credentials = dict(credentials or {})
        self.sinks: dict[str, Callable[..., Any]] = {}
        self.receipts: list[Receipt] = []
        self.db = sqlite3.connect(path or ":memory:", isolation_level=None, check_same_thread=False)
        self.db.execute(
            "create table if not exists step "
            "(task text, step text, digest text, outcome text, primary key (task, step))"
        )

    def register(self, tool: str, sink: Callable[..., Any]) -> None:
        """``sink(args, credential)`` does the real work. Only the gateway can call it."""
        self.sinks[tool] = sink

    def _receipt(self, body: dict[str, Any], tool: str, verdict: str, outcome: str, digest: str) -> None:
        from handfast.guard import record_hash

        act = body.get("action", {})
        self.receipts.append(
            Receipt.model_validate(
                {
                    "id": new_id("r"),
                    "task": body.get("task", ""),
                    "action_id": act.get("id", ""),
                    "step_key": act.get("step", ""),
                    "digest": digest,
                    "tool": tool,
                    "verdict": verdict,
                    "outcome": outcome,
                    "writer": "gateway",
                    "mode": "enforced",
                    "class": act.get("class", "R3"),
                    "at": time.time(),
                    "prev": record_hash(self.receipts[-1]) if self.receipts else None,
                }
            )
        )

    def call(self, token: str | None, tool: str, args: Mapping[str, Any]) -> GatewayResult:
        out = self.verifier.check(token, tool, args)
        if out.replay:
            return GatewayResult(False, message="This step was already carried out.", replay=True, reason="same step")
        if not out.ok:
            self._receipt({}, tool, "deny", "none", "")
            return GatewayResult(False, message=out.message, reason=f"{out.rule}: {out.reason}")
        sink = self.sinks.get(tool)
        act = out.body["action"]
        if sink is None:
            return GatewayResult(False, message="This action was not carried out.", reason="G2: no sink for this tool")
        try:  # the intent is written before the effect starts: a crash can never give a second effect
            self.db.execute(
                "insert into step values (?, ?, ?, 'intent')", (out.body["task"], act["step"], act["digest"])
            )
        except sqlite3.Error:
            return GatewayResult(False, message="This step was already carried out.", replay=True, reason="same step")
        try:
            result = sink(dict(args), self._credentials.get(tool))
        except Exception as e:
            self.db.execute(
                "update step set outcome='unknown' where task=? and step=?", (out.body["task"], act["step"])
            )
            self._receipt(out.body, tool, "allow", "unknown", act["digest"])
            return GatewayResult(
                False, message="This action was not carried out.", reason=f"sink failed: {type(e).__name__}"
            )
        self.db.execute("update step set outcome='done' where task=? and step=?", (out.body["task"], act["step"]))
        self._receipt(out.body, tool, "allow", "done", act["digest"])
        return GatewayResult(True, output=result)

    def open_steps(self) -> list[tuple[str, str, str]]:
        """Steps that started and whose outcome is not known: what a stop report must list."""
        return list(self.db.execute("select task, step, outcome from step where outcome != 'done'"))


__all__ = ["Gateway", "GatewayResult"]
