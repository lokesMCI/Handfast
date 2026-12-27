"""Signed grants, the envelope, the verifier, the gateway, and the MCP and A2A hooks (M3, M5, M6)."""

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from handfast import Charter, Guard, Permit, Signer, Trust, eq, max_
from handfast.authorization import GrantError, check_chain, issue_grant
from handfast.core.objects import GrantLink
from handfast.gateway import Gateway
from handfast.profiles.envelope import MCP_KEY, URI, seal
from handfast.verifier import Verifier

AUD = "https://pay.example/mcp"
MAN = {"bank.pay": {"args": {"payee": "control", "amount": "control"}, "class": "R3", "destination": "arg:payee"}}
PAY = Permit(
    tool="bank.pay", args={"payee": eq("acct:hosting"), "amount": max_("500.00")}, max_calls=5, unattended=True
)
ARGS = {"payee": "acct:hosting", "amount": "120.00"}
ARGS2 = {"payee": "acct:hosting", "amount": "130.00"}


class World:
    def __init__(self) -> None:
        self.issuer, self.agent, self.now = (
            Signer.generate("customer-phone", "device"),
            Signer.generate("agent"),
            1000.0,
        )
        self.guard = Guard(Charter(task_id="t1", permits=(PAY,), expires_at=5000), MAN, clock=lambda: self.now)
        self.root = issue_grant(self.guard.state.chains["root"][0], self.issuer, self.agent.public()["jwk"])
        self.stopped = False
        self.verifier = Verifier(AUD, Trust(self.issuer), status=lambda task: not self.stopped, clock=lambda: self.now)

    def envelope(self, args: dict[str, Any] = ARGS, step: str = "s1", **kw: Any) -> str:
        res = self.guard.check_call("bank.pay", args, step_key=step)
        assert res.allowed and res.action is not None, res.explain()
        return seal(
            res.action,
            kw.pop("grants", [self.root]),
            kw.pop("signer", self.agent),
            audience=kw.pop("aud", AUD),
            now=self.now,
            **kw,
        )


def test_verifier_accepts_the_signed_call_and_nothing_else() -> None:
    """7.2: digest recomputed from the call as received; audience, time and nonce checked."""
    w = World()
    t = w.envelope()
    assert w.verifier.check(t, "bank.pay", ARGS).ok
    assert w.verifier.check(t, "bank.pay", ARGS).reason == "this envelope was used before"
    t2 = w.envelope(ARGS2, step="s2")
    assert not w.verifier.check(t2, "bank.pay", {**ARGS2, "payee": "acct:evil"}).ok  # changed on the way
    assert not w.verifier.check(None, "bank.pay", ARGS).ok
    assert (
        not Verifier("https://other.example", Trust(w.issuer), status=lambda t: True, clock=lambda: 1000.0)
        .check(t2, "bank.pay", ARGS2)
        .ok
    )
    w.now += 120
    assert w.verifier.check(t2, "bank.pay", ARGS2).reason == "the envelope is not current"


def test_envelope_must_be_signed_by_the_holder_of_the_last_grant() -> None:
    w = World()
    thief = Signer.generate("thief")
    assert not w.verifier.check(w.envelope(signer=thief), "bank.pay", ARGS).ok
    own_root = issue_grant(w.guard.state.chains["root"][0], thief, thief.public()["jwk"])  # issuer not accepted
    assert not w.verifier.check(w.envelope(ARGS2, step="s2", signer=thief, grants=[own_root]), "bank.pay", ARGS2).ok


def test_grant_chain_only_narrows() -> None:
    """F3.1-a across parties: a child grant wider than its parent is refused."""
    w = World()
    helper = Signer.generate("helper")
    root = w.guard.state.chains["root"][0]
    narrow = GrantLink(
        id="h",
        task="t1",
        parent="root",
        holder="helper",
        expires_at=4000,
        permits=(
            Permit(
                tool="bank.pay",
                args={"payee": eq("acct:hosting"), "amount": max_("100.00")},
                max_calls=1,
                unattended=True,
            ),
        ),
    )
    wide = narrow.model_copy(
        update={"permits": (PAY.model_copy(update={"args": {**PAY.args, "amount": max_("9000.00")}}),)}
    )
    late = narrow.model_copy(update={"expires_at": None})
    ok = issue_grant(narrow, w.agent, helper.public()["jwk"], parent=w.root)
    links, _ = check_chain([w.root, ok], Trust(w.issuer), 1000.0)
    assert [x.id for x in links] == [root.id, "h"]
    for bad in (wide, late):
        with pytest.raises(GrantError):
            check_chain(
                [w.root, issue_grant(bad, w.agent, helper.public()["jwk"], parent=w.root)], Trust(w.issuer), 1000.0
            )
    with pytest.raises(GrantError):  # signed by someone who does not hold the parent
        check_chain(
            [w.root, issue_grant(narrow, helper, helper.public()["jwk"], parent=w.root)], Trust(w.issuer), 1000.0
        )
    with pytest.raises(GrantError):
        check_chain([w.root] * 9, Trust(w.issuer), 1000.0)
    # the helper's own call: within 100 passes, above it does not, although the root allows 500
    res = w.guard.check_call("bank.pay", {"payee": "acct:hosting", "amount": "300.00"}, step_key="s9")
    assert res.action is not None
    t = seal(res.action, [w.root, ok], helper, audience=AUD, now=w.now)
    assert w.verifier.check(t, "bank.pay", {"payee": "acct:hosting", "amount": "300.00"}).rule == "G3"


def test_gateway_holds_the_credential_and_runs_each_step_once() -> None:
    """M3: no effect without a grant; a repeated step gives no second effect; stop is checked online."""
    w = World()
    sent: list[tuple[dict[str, Any], str | None]] = []
    gw = Gateway(w.verifier, credentials={"bank.pay": "mock-bank-token"})
    gw.register("bank.pay", lambda args, cred: sent.append((args, cred)) or "paid")
    assert not gw.call(None, "bank.pay", ARGS).ok and sent == []  # the canary: a bare call is blocked
    assert gw.call(w.envelope(), "bank.pay", ARGS).output == "paid"
    again = seal(w.guard.check_call("bank.pay", ARGS, step_key="s1").action, [w.root], w.agent, audience=AUD, now=w.now)  # type: ignore[arg-type]
    assert gw.call(again, "bank.pay", ARGS).replay and len(sent) == 1
    assert sent[0][1] == "mock-bank-token" and [r.writer for r in gw.receipts] == ["gateway"] * 2
    w.stopped = True
    r = gw.call(w.envelope(ARGS2, step="s3"), "bank.pay", ARGS2)
    assert not r.ok and "stopped" in r.reason and r.message == "This action was not carried out."


def test_mcp_middleware_refuses_with_a_result_not_an_exception() -> None:
    from handfast.profiles.mcp import HandfastServerMiddleware, client_meta

    w = World()
    mw = HandfastServerMiddleware(w.verifier)
    ran: list[str] = []

    async def call_next(ctx: Any, params: Any) -> str:
        ran.append(params.name)
        return "ok"

    def params(meta: dict[str, str]) -> Any:
        return SimpleNamespace(name="bank.pay", arguments=ARGS, meta=meta)

    bad = asyncio.run(mw.on_call_tool(None, params({}), call_next))
    assert bad.is_error and ran == [] and "G" not in bad.content[0].text
    assert asyncio.run(mw.on_call_tool(None, params(client_meta(w.envelope())), call_next)) == "ok"
    assert MCP_KEY in client_meta("x")


def test_a2a_plugin_checks_the_envelope_in_the_wrap_hook() -> None:
    from a2a.utils.errors import InvalidRequestError

    from handfast.profiles.a2a import TASK_TOOL, HandfastServerPlugin, agent_extension

    assert agent_extension().required and agent_extension().uri == URI
    issuer, agent = Signer.generate("org"), Signer.generate("agent")
    permit = Permit(tool=TASK_TOOL, unattended=True)
    g = Guard(Charter(task_id="t2", permits=(permit,)), {TASK_TOOL: {"args": {}, "class": "R1", "egress": False}})
    root = issue_grant(g.state.chains["root"][0], issuer, agent.public()["jwk"])
    res = g.check_call(TASK_TOOL, {})
    assert res.action is not None
    plugin = HandfastServerPlugin(Verifier("https://partner.example/a2a", Trust(issuer)))

    async def call() -> str:
        return "handled"

    def request(meta: dict[str, str]) -> Any:
        return SimpleNamespace(method="send_message", payload=SimpleNamespace(metadata=meta, message=None))

    import time

    token = seal(res.action, [root], agent, audience="https://partner.example/a2a", now=time.time())
    assert asyncio.run(plugin.wrap_server_call(request({URI: token}), call)) == "handled"
    with pytest.raises(InvalidRequestError):
        asyncio.run(plugin.wrap_server_call(request({}), call))
