"""Cases found in review of the first build."""

from pathlib import Path

from handfast import Call, Charter, Guard, Permit, Signer, Trust, any_, eq, max_
from handfast.oversight.receipts import bundle, verify_bundle

MAN = {
    "bank.pay": {"args": {"payee": "control", "amount": "control"}, "class": "R3", "destination": "arg:payee"},
    "notes.read": {"args": {"name": "control"}, "class": "R0", "egress": False},
}
PAY = Permit(tool="bank.pay", args={"payee": eq("acct:hosting"), "amount": max_("500.00")}, max_calls=3)
READ = Permit(tool="notes.read", args={"name": any_()})
ARGS = {"payee": "acct:hosting", "amount": "120.00"}


def guard(*permits: Permit, store: str | None = None, **kw: object) -> Guard:
    charter = Charter(task_id="t", permits=permits or (PAY, READ))
    trust = kw.get("trust")
    if isinstance(trust, Trust):  # with keys in use, only a signed charter counts
        ops = Signer.generate("ops")
        trust.add(ops)
        charter = Charter.draft(goal="Pay", permits=list(charter.permits), task_id="t").sign(ops)
    return Guard(charter, MAN, store, **kw)  # type: ignore[arg-type]


def test_an_unrelated_allowed_call_keeps_the_pending_card() -> None:
    g = guard()
    assert g.check_call("bank.pay", ARGS, step_key="p").verdict == "ask"
    assert g.check_call("notes.read", {"name": "a"}, step_key="r").allowed
    assert g.card() is not None and g.approve("alice") is not None
    assert g.check_call("bank.pay", ARGS, step_key="p").allowed


def test_a_batch_with_a_replayed_step_is_not_denied() -> None:
    g = guard()
    assert g.check_call("notes.read", {"name": "a"}, step_key="r1").allowed
    out = g.check_batch(
        [
            Call(tool="notes.read", args={"name": "a"}, step_key="r1"),
            Call(tool="notes.read", args={"name": "b"}, step_key="r2"),
        ]
    )
    assert [r.verdict for r in out] == ["allow", "allow"] and out[0].replay


def test_on_ask_runs_and_only_a_signed_approval_counts() -> None:
    alice = Signer.generate("alice", "device")
    seen: list[str] = []
    g = guard(trust=Trust(alice))

    @g.on_ask
    def ask(card):  # type: ignore[no-untyped-def]
        seen.append(card.digest)
        return card.sign(alice) if len(seen) == 2 else "not a token"

    assert g.check_call("bank.pay", ARGS, step_key="p").verdict == "ask" and len(seen) == 1
    assert g.check_call("bank.pay", ARGS, step_key="p").allowed and len(seen) == 2


def test_a_permit_with_a_missing_limited_value_is_not_chosen() -> None:
    """Two permits for one tool: the call must not pass on the one whose limit it leaves out."""
    loose = Permit(tool="bank.pay", args={"payee": eq("acct:hosting"), "amount": max_("500.00"), "note": any_()})
    g = guard(PAY.model_copy(update={"args": {**PAY.args, "payee": eq("acct:other")}}), loose)
    r = g.check_call("bank.pay", ARGS, step_key="p")  # fits neither: wrong payee for one, no note for the other
    assert not r.allowed and "G3" in r.rules


def test_the_outcome_is_in_the_evidence() -> None:
    g = guard()
    g.run("notes.read", {"name": "a"}, lambda **k: "text")
    b = bundle(g)
    assert [r["outcome"] for r in b["receipts"]] == ["none", "done"]
    assert "BROKEN" not in [x.state for x in verify_bundle(b)]


def approval_line(b: dict, trust: Trust) -> str:  # type: ignore[type-arg]
    return next(x.state for x in verify_bundle(b, trust) if x.what.startswith("approval"))


def test_an_approval_claimed_as_signed_without_its_signature_is_not_shown() -> None:
    alice = Signer.generate("alice", "device")
    g = guard(trust=Trust(alice))
    g.check_call("bank.pay", ARGS, step_key="p")
    g.approve(signed=g.card().sign(alice))
    b = bundle(g)
    assert approval_line(b, Trust(alice)) == "shown"
    b["approvals"][0]["signature"] = ""
    assert approval_line(b, Trust(alice)) == "ABSENT"
    assert approval_line(bundle(g), Trust()) == "BROKEN"


def test_an_approval_from_another_process_reaches_the_running_guard(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'h.db'}"
    agent = guard(store=url)
    assert agent.check_call("bank.pay", ARGS, step_key="p").verdict == "ask"
    cli = guard(store=url)  # e.g. `handfast parked --approve`, or an approval service
    assert cli.approve("alice") is not None
    assert agent.check_call("bank.pay", ARGS, step_key="p").allowed
