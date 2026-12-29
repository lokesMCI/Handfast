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
    own = {TASK_TOOL: {"args": {}, "class": "R1", "egress": False}}  # the receiver's own view of the tool
    plugin = HandfastServerPlugin(Verifier("https://partner.example/a2a", Trust(issuer), manifests=own))
    strict = HandfastServerPlugin(Verifier("https://partner.example/a2a", Trust(issuer)))  # unknown tool: strictest

    async def call() -> str:
        return "handled"

    def request(meta: dict[str, str]) -> Any:
        return SimpleNamespace(method="send_message", payload=SimpleNamespace(metadata=meta, message=None))

    import time

    token = seal(res.action, [root], agent, audience="https://partner.example/a2a", now=time.time())
    assert asyncio.run(plugin.wrap_server_call(request({URI: token}), call)) == "handled"
    with pytest.raises(InvalidRequestError):
        asyncio.run(plugin.wrap_server_call(request({}), call))
    again = seal(res.action, [root], agent, audience="https://partner.example/a2a", now=time.time())
    for p, meta in ((strict, {URI: again}), (plugin, {URI: again})):  # no manifest; then the same step again
        with pytest.raises(InvalidRequestError):
            asyncio.run(p.wrap_server_call(request(meta), call))
    cancel = SimpleNamespace(method="cancel_task", payload=SimpleNamespace(metadata={URI: again}, id="task-9"))
    with pytest.raises(InvalidRequestError):  # a grant to send a message is not a grant to cancel a task
        asyncio.run(plugin.wrap_server_call(cancel, call))


def test_verifier_uses_its_own_class_counts_calls_and_needs_checks() -> None:
    """Review findings: the sender cannot lower the class, outrun the call budget, or skip a check."""
    w = World()
    root = w.guard.state.chains["root"][0]
    # 1. the sender labels a payment R0; the receiver has no stop check: its own class (R3) decides
    res = w.guard.check_call("bank.pay", ARGS, step_key="s1")
    assert res.action is not None
    lowered = res.action.model_copy(update={"class_": "R0"})
    lowered = lowered.model_copy(
        update={
            "digest": __import__("handfast").core.canonical.action_digest(
                {
                    "task": lowered.task,
                    "action_id": lowered.action_id,
                    "step_key": lowered.step_key,
                    "tool": lowered.tool,
                    "server_key": lowered.server_key,
                    "tool_pin": lowered.tool_pin,
                    "args": ARGS,
                    "filled": list(lowered.filled),
                    "destination": lowered.destination,
                    "class": "R0",
                    "pins": dict(lowered.pins),
                }
            )
        }
    )
    no_stop = Verifier(AUD, Trust(w.issuer), manifests=MAN, clock=lambda: w.now)
    out = no_stop.check(seal(lowered, [w.root], w.agent, audience=AUD, now=w.now), "bank.pay", ARGS)
    assert not out.ok and "stop check" in out.reason
    # 2. one call allowed by the grant: the second step is refused although the envelope is valid
    one = root.model_copy(update={"permits": (PAY.model_copy(update={"max_calls": 1}),)})
    g1 = issue_grant(one, w.issuer, w.agent.public()["jwk"])
    assert w.verifier.check(w.envelope(grants=[g1]), "bank.pay", ARGS).ok
    assert w.verifier.check(w.envelope(ARGS2, step="s2", grants=[g1]), "bank.pay", ARGS2).rule == "G6"
    # 3. a check the grant requires must be proven on the receiving side
    checked = root.model_copy(update={"permits": (PAY.model_copy(update={"checks": ("vendor_verified",)}),)})
    g2 = issue_grant(checked, w.issuer, w.agent.public()["jwk"])
    args3 = {**ARGS, "amount": "140.00"}
    assert w.verifier.check(w.envelope(args3, step="s3", grants=[g2]), "bank.pay", args3).rule == "G7"
    proving = Verifier(
        AUD,
        Trust(w.issuer),
        status=lambda t: True,
        checks={"vendor_verified": lambda tool, a: True},
        clock=lambda: w.now,
    )
    args4 = {**ARGS, "amount": "150.00"}
    assert proving.check(w.envelope(args4, step="s4", grants=[g2]), "bank.pay", args4).ok
    # 4. a grant made for another service stays unusable after it is handed on
    other = issue_grant(
        root.model_copy(update={"audience": "https://other.example"}), w.issuer, w.agent.public()["jwk"]
    )
    helper = Signer.generate("helper")
    child = GrantLink(id="h", task="t1", parent="root", holder="helper", audience=AUD, expires_at=4000, permits=(PAY,))
    handed = issue_grant(child, w.agent, helper.public()["jwk"], parent=other)
    args5 = {**ARGS, "amount": "160.00"}
    res5 = w.guard.check_call("bank.pay", args5, step_key="s5")
    assert res5.action is not None
    t5 = seal(res5.action, [other, handed], helper, audience=AUD, now=w.now)
    assert "audience" in w.verifier.check(t5, "bank.pay", args5).reason


def test_verifier_lets_plain_content_through_and_mcp_runs_a_step_once() -> None:
    from handfast.profiles.mcp import HandfastServerMiddleware, client_meta

    man = {"mail.send": {"args": {"to": "control", "body": "content"}, "class": "R1", "destination": "arg:to"}}
    permit = Permit(tool="mail.send", args={"to": eq("boss@example.com")}, unattended=True)
    issuer, agent = Signer.generate("org"), Signer.generate("agent")
    g = Guard(Charter(task_id="t3", permits=(permit,)), man)
    root = issue_grant(g.state.chains["root"][0], issuer, agent.public()["jwk"])
    args = {"to": "boss@example.com", "body": "hello"}
    res = g.check_call("mail.send", args, step_key="m1")
    assert res.allowed and res.action is not None
    import time

    def token() -> str:
        return seal(res.action, [root], agent, audience=AUD, now=time.time())  # type: ignore[arg-type]

    assert not Verifier(AUD, Trust(issuer)).check(token(), "mail.send", args).ok  # role of "body" unknown here
    mw = HandfastServerMiddleware(Verifier(AUD, Trust(issuer), manifests=man))
    ran: list[str] = []

    async def call_next(ctx: Any, params: Any) -> str:
        ran.append(params.name)
        return "ok"

    for _ in range(2):  # a fresh envelope for the same step must not run the tool again
        p = SimpleNamespace(name="mail.send", arguments=args, meta=client_meta(token()))
        asyncio.run(mw.on_call_tool(None, p, call_next))
    assert ran == ["mail.send"]


def test_verifier_sums_with_units_and_recounts_inside_the_claim() -> None:
    """Second review: amounts with a currency, a second permit with funds, an unrelated shared budget, a race."""
    from decimal import Decimal

    man = {"bank.pay": {"args": {"payee": "control", "amount": "control"}, "class": "R1", "destination": "arg:payee"}}
    base = {"payee": eq("acct:hosting"), "amount": max_("500.00 EUR")}
    small = Permit(tool="bank.pay", args=base, sum_max={"amount": "100.00 EUR"}, unattended=True)
    large = Permit(tool="bank.pay", args=base, sum_max={"amount": "900.00 EUR"}, unattended=True)
    issuer, agent = Signer.generate("org"), Signer.generate("agent")
    g = Guard(Charter(task_id="t4", permits=(small, large), budgets={"other": "5.00"}), man)
    root = issue_grant(g.state.chains["root"][0], issuer, agent.public()["jwk"])
    v = Verifier(AUD, Trust(issuer), manifests=man)
    import time

    def send(amount: str, step: str) -> Any:
        args = {"payee": "acct:hosting", "amount": amount}
        res = g.check_call("bank.pay", args, step_key=step)
        assert res.action is not None, res.explain()
        return v.check(seal(res.action, [root], agent, audience=AUD, now=time.time()), "bank.pay", args)

    assert send("80.00 EUR", "a").ok  # on the small permit
    assert send("300.00 EUR", "b").ok  # the small one is short, the large one has funds
    assert send("80.00", "c").rule == "G0"  # no unit: cannot be summed
    assert v.nonces.claim("t4", "x", {"root#0": 1}, {}) == "no call left for this tool"  # tested again in the claim
    assert v.nonces.claim("t4", "y", {}, {"root#1:amount": (Decimal("700"), Decimal("900"))}) == "not enough left"
    assert not v.nonces.seen_step("t4", "x") and not v.nonces.seen_step("t4", "y")


def test_verifier_refuses_a_tool_with_any_shared_budget_draw() -> None:
    """Third review: a permit without a draw must not step around another one for the same tool that has one."""
    import time

    man = {"bank.pay": {"args": {"payee": "control", "amount": "control"}, "class": "R1", "destination": "arg:payee"}}
    base = {"payee": eq("acct:hosting"), "amount": max_("500.00 EUR")}
    capped = Permit(tool="bank.pay", args=base, draws={"amount": "money"}, unattended=True)
    free = Permit(tool="bank.pay", args=base, unattended=True)
    issuer, agent = Signer.generate("org"), Signer.generate("agent")
    g = Guard(Charter(task_id="t5", permits=(capped, free), budgets={"money": "100.00 EUR"}), man)
    root = issue_grant(g.state.chains["root"][0], issuer, agent.public()["jwk"])
    args = {"payee": "acct:hosting", "amount": "50.00 EUR"}
    res = g.check_call("bank.pay", args, step_key="a")
    assert res.action is not None, res.explain()
    out = Verifier(AUD, Trust(issuer), manifests=man).check(
        seal(res.action, [root], agent, audience=AUD, now=time.time()), "bank.pay", args
    )
    assert not out.ok and out.rule == "G6"


def test_a_child_permit_that_does_not_fit_cannot_block_with_its_budget() -> None:
    """Fourth review: below the root only a permit that covers the call counts for a shared budget."""
    w = World()
    helper = Signer.generate("helper")
    root = w.guard.state.chains["root"][0]
    small = PAY.model_copy(update={"args": {**PAY.args, "amount": max_("10.00")}, "draws": {"amount": "money"}})
    free = PAY.model_copy(update={"args": {**PAY.args, "amount": max_("100.00")}})
    child = root.model_copy(update={"id": "h", "parent": root.id, "holder": "helper", "permits": (small, free)})
    grants = [w.root, issue_grant(child, w.agent, helper.public()["jwk"], parent=w.root)]

    def send(amount: str, step: str) -> Any:
        args = {**ARGS, "amount": amount}
        return w.verifier.check(w.envelope(args, step=step, signer=helper, grants=grants), "bank.pay", args)

    assert send("50.00", "c1").ok, send("50.00", "c1x").reason  # only the free permit covers it
    out = send("5.00", "c2")  # the budgeted permit covers it too: cannot be checked here
    assert not out.ok and out.rule == "G6"


def test_verifier_judges_where_a_value_came_from() -> None:
    """F1.5 across a hop: same tool, same values, same grant. Only the origin differs, and so does the verdict."""
    import time

    man = {"bank.pay": {"args": {"payee": "control", "amount": "control"}, "class": "R1", "destination": "arg:payee"}}
    permit = Permit(
        tool="bank.pay",
        args={"payee": eq("acct:hosting"), "amount": max_("500.00")},
        fill={"amount": "operator"},
        max_calls=9,
        unattended=True,
    )
    issuer, agent = Signer.generate("org"), Signer.generate("agent")
    g = Guard(Charter(task_id="t6", permits=(permit,)), man)
    root = issue_grant(g.state.chains["root"][0], issuer, agent.public()["jwk"])

    def action(step: str) -> Any:
        res = g.check_call("bank.pay", ARGS, step_key=step)
        assert res.action is not None
        return res.action

    def send(act: Any, **kw: Any) -> Any:
        v = Verifier(AUD, Trust(issuer), manifests=man, **kw)
        return v.check(seal(act, [root], agent, audience=AUD, now=time.time()), "bank.pay", ARGS)

    clean = action("a")
    assert send(clean).ok
    assert send(clean, ceiling="vouched").rule == "G4"  # this side does not take the sender's word
    assert send(clean.model_copy(update={"origins": {}})).rule == "G4"  # no label: the lowest one
    g.observe("untrusted", source="mail")  # the agent has now read a mail
    tainted = action("b")
    assert tainted.args == clean.args
    out = send(tainted)
    assert out.rule == "G4" and "mail" in out.reason and out.message == "This action was not carried out."


def test_verifier_wants_a_person_when_outside_content_shaped_an_irreversible_call() -> None:
    """G8 across a hop: `fill` lets the amount come from the invoice, but not without a person."""
    issuer, agent, alice = Signer.generate("org"), Signer.generate("agent"), Signer.generate("alice", "device")
    permit = PAY.model_copy(update={"fill": {"amount": "untrusted"}})
    g = Guard(Charter(task_id="t7", permits=(permit,)), MAN, clock=lambda: 1000.0, trust=None)
    root = issue_grant(g.state.chains["root"][0], issuer, agent.public()["jwk"])
    g.observe("untrusted", source="invoice")
    res = g.check_call("bank.pay", ARGS, step_key="s")
    assert res.verdict == "ask" and res.action is not None

    def check(**kw: Any) -> Any:
        v = Verifier(
            AUD, Trust(issuer), approvers=Trust(alice), manifests=MAN, status=lambda t: True, clock=lambda: 1000.0
        )
        return v.check(seal(res.action, [root], agent, audience=AUD, now=1000.0, **kw), "bank.pay", ARGS)  # type: ignore[arg-type]

    assert check().rule == "G8"
    assert check(approval=res.card.sign(alice)).ok
    assert not check(approval=res.card.sign(agent)).ok  # the agent cannot approve for the person
