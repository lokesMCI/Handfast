"""The protocol on the wire: a payment service that checks the agent's limits itself, over MCP.

    uv run python examples/protocol_mcp.py

A real MCP client talks to a real MCP server (in one process, with no network). The server has
never seen the agent or its framework. All it has is the envelope that came with the call.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from mcp.client.client import Client
from mcp.server.mcpserver import MCPServer

from handfast import Charter, Guard, Permit, Signer, Trust, in_, max_
from handfast.authorization import issue_grant
from handfast.profiles.envelope import seal
from handfast.profiles.mcp import HandfastServerMiddleware, client_meta
from handfast.verifier import Verifier

logging.disable(logging.WARNING)

SERVICE = "https://pay.example/mcp"
MANIFEST = {"bank_pay": {"args": {"payee": "control", "amount": "control"}, "class": "R3", "destination": "arg:payee"}}
HOSTING = {"payee": "acct:hosting", "amount": "120.00"}


async def demo() -> dict[str, bool]:
    person, agent = Signer.generate("alice-phone", "device"), Signer.generate("agent")
    paid: list[tuple[str, str]] = []
    stopped: set[str] = set()

    # ---- the service: an ordinary MCP server plus one middleware
    verifier = Verifier(SERVICE, Trust(person), manifests=MANIFEST, status=lambda task: task not in stopped)
    server = MCPServer("bank", middleware=[HandfastServerMiddleware(verifier)])

    @server.tool()
    def bank_pay(payee: str, amount: str) -> str:
        """Pay money."""
        paid.append((payee, amount))
        return f"paid {amount} to {payee}"

    # ---- the agent's side: what Alice agreed to, signed on her phone for this agent's key
    permit = Permit(
        tool="bank_pay",
        args={"payee": in_(["acct:hosting", "acct:power"]), "amount": max_("500.00")},
        max_calls=9,
        unattended=True,
    )
    guard = Guard(Charter(task_id="bills", permits=(permit,)), MANIFEST)
    grant = issue_grant(guard.state.chains["root"][0], person, agent.public()["jwk"])

    def envelope(args: dict[str, Any], step: str) -> dict[str, str]:
        action = guard.check_call("bank_pay", args, step_key=step).action
        assert action is not None
        return client_meta(seal(action, [grant], agent, audience=SERVICE, now=time.time()))

    seen: dict[str, bool] = {}
    async with Client(server) as client:

        async def send(what: str, args: dict[str, Any], meta: dict[str, str] | None) -> None:
            got = await client.call_tool("bank_pay", args, meta=meta)  # type: ignore[arg-type]
            seen[what] = not got.is_error
            why = verifier_reason() if got.is_error else ""
            print(f"  {what:<44} {'paid' if seen[what] else 'refused':<8} {why}")

        def verifier_reason() -> str:
            out = middleware.outcomes[-1]
            return f"[{out.rule}] {out.reason}"

        middleware = next(m for m in server.middleware if isinstance(m, HandfastServerMiddleware))
        await send("a helper that skipped the guardrails", HOSTING, None)
        await send("the agent, inside its limits", HOSTING, envelope(HOSTING, "s1"))
        await send("the same step sent again", HOSTING, envelope(HOSTING, "s1"))
        await send("payee changed on the way", {**HOSTING, "payee": "acct:power"}, envelope(HOSTING, "s2"))
        await send(
            "more than Alice agreed to",
            {**HOSTING, "amount": "900.00"},
            envelope({**HOSTING, "amount": "900.00"}, "s3"),
        )
        guard.observe("untrusted", source="a supplier's mail")
        amount = {**HOSTING, "amount": "480.00"}
        await send("inside the limits, but the mail chose it", amount, envelope(amount, "s4"))
        guard.session()  # code opens a clean context for the next bill
        stopped.add("bills")
        amount = {**HOSTING, "amount": "75.00"}
        await send("after Alice pressed stop", amount, envelope(amount, "s5"))
    print("  money that moved:", paid)
    assert paid == [("acct:hosting", "120.00")]
    return seen


def main() -> dict[str, bool]:
    print("\n== One MCP payment service, seven calls")
    return asyncio.run(demo())


if __name__ == "__main__":
    main()
