"""Core objects: strict values, canonical form, digest, labels, limits (packages 0.2, 0.3)."""

import ast
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from handfast.core.canonical import DIGEST_FIELDS, action_digest, canonical, step_key
from handfast.core.labels import CLEAN, Label, can_read, cap, join
from handfast.core.limits import (
    Limit,
    any_,
    eq,
    in_,
    is_under,
    max_,
    may_be_under,
    narrower,
    open_,
    passes,
    under,
)
from handfast.core.objects import Action, Charter, Permit, strictest
from handfast.core.values import ValueError_, check_value, parse_quantity, strict_loads

BASE = {
    "task": "t1",
    "action_id": "a1",
    "step_key": "3:run/c1",
    "tool": "bank.pay",
    "server_key": "k",
    "tool_pin": "p",
    "args": {"payee": "acct:x", "amount": "10.00"},
    "filled": [],
    "destination": "bank:x",
    "class": "R3",
    "pins": {},
}


def test_floats_duplicates_and_big_numbers_are_refused() -> None:
    for bad in ('{"a": 1.5}', '{"a": 1, "a": 2}', '{"a": NaN}', '{"a": 9007199254740993}'):
        with pytest.raises(ValueError):
            strict_loads(bad)
    with pytest.raises(ValueError_):
        check_value({"a": 0.1})
    assert strict_loads('{"a": "1.50", "b": [1, true, null]}') == {"a": "1.50", "b": [1, True, None]}


def test_unicode_is_kept_exact_not_normalised() -> None:
    assert canonical({"a": "é"}) != canonical({"a": "e\u0301"})
    with pytest.raises(ValueError):
        check_value("\ud800")


@pytest.mark.parametrize("field", DIGEST_FIELDS)
def test_every_digest_field_changes_the_digest(field: str) -> None:
    other = dict(BASE)
    other[field] = (
        {"x": "1"}
        if field in ("args", "pins")
        else ["payee"]
        if field == "filled"
        else "R2"
        if field == "class"
        else "zz"
    )
    assert action_digest(BASE) != action_digest(other)


def test_digest_is_stable_and_refuses_missing_fields() -> None:
    assert action_digest(BASE) == action_digest(dict(reversed(BASE.items())))
    assert action_digest(BASE).startswith("sha256:") and len(action_digest(BASE)) == 71
    with pytest.raises(ValueError):
        action_digest({k: v for k, v in BASE.items() if k != "pins"})
    assert step_key("a/b", "c") != step_key("a", "b/c")


def test_action_digest_matches_fields() -> None:
    a = Action(
        task="t1",
        action_id="a1",
        step_key="3:run/c1",
        tool="bank.pay",
        server_key="k",
        tool_pin="p",
        args={"payee": "acct:x", "amount": "10.00"},
        destination="bank:x",
        **{"class": "R3"},
    )
    assert a.digest == action_digest(BASE)
    with pytest.raises(ValueError):
        Action(task="t", action_id="a", step_key="s", tool="x", args={"n": 1.5})


def test_label_join_takes_lowest_integrity_and_fewest_readers() -> None:
    a = Label(integrity="operator", readers=("bank:acme", "mail:me"))
    b = Label(integrity="untrusted", readers=("bank:acme",), source="web")
    j = join(a, b)
    assert j.integrity == "untrusted" and j.readers == ("bank:acme",) and j.source == "web"
    assert join(CLEAN, a) == a
    assert can_read(j.readers, "bank:acme:inv-7") and not can_read(j.readers, "bank:acmecorp")
    assert cap(CLEAN, "vouched").integrity == "vouched" and cap(b, "principal").integrity == "untrusted"


def test_limits_closed_vocabulary() -> None:
    assert passes(max_("500.00"), "499.99") and not passes(max_("500.00"), "500.01")
    assert not passes(max_("500.00"), True) and not passes(eq(1), True)
    assert passes(in_(["a", "b"]), ["a", "b"]) and not passes(in_(["a"]), ["a", "c"])
    assert not passes(Limit(kind="regex", value=".*"), "x")
    assert Limit.from_wire("open") == open_() and Limit.from_wire({"prefix": "repo/"}) == under("repo/")
    assert parse_quantity("5.00 EUR").unit == "EUR"  # type: ignore[union-attr]


@pytest.mark.parametrize(
    "value,inside",
    [
        ("repo/src/a.py", True),
        ("repo/src/../.github/x", False),
        ("repo/srcx/a", False),
        ("repo/src/%2e%2e/secret", False),
        ("repo/src/a\x00b", False),
        ("/repo/src/a", False),
    ],
)
def test_under_compares_whole_normalised_parts(value: str, inside: bool) -> None:
    """F2.1: a path limit is not a text prefix."""
    assert is_under(value, "repo/src/") is inside


def test_url_under_and_prohibition_fail_closed() -> None:
    assert is_under("https://docs.example/a/b", "https://docs.example/a")
    assert not is_under("https://docs.example.evil.com/a", "https://docs.example/a")
    assert not is_under("https://docs.example@evil.com/a", "https://docs.example/")
    assert not is_under("http://docs.example/a", "https://docs.example/a")
    assert may_be_under("repo/src/%2e%2e/.github/x", "repo/.github/")


values = st.one_of(st.integers(-1000, 1000), st.sampled_from(["a", "b", "repo/x", "repo/src/y", "test_a"]))
limits = st.one_of(
    values.map(eq),
    st.lists(values, max_size=4).map(in_),
    st.integers(-1000, 1000).map(max_),
    st.sampled_from(["repo/", "repo/src/"]).map(under),
    st.just(any_()),
    st.just(open_()),
)


@given(limits, limits, values)
def test_a_narrower_limit_never_lets_more_through(child: Limit, parent: Limit, v: object) -> None:
    """F3.1-a: if the child is narrower, everything it passes the parent passes too."""
    if narrower(child, parent) and passes(child, v):  # type: ignore[arg-type]
        assert passes(parent, v)  # type: ignore[arg-type]


def test_strictest_and_strict_models() -> None:
    assert strictest(["allow", "ask", "hold"]) == "hold" and strictest(["deny", "hold"]) == "deny"
    assert strictest([]) == "allow"
    with pytest.raises(ValueError):
        Permit.model_validate({"tool": "x", "surprise": 1})
    with pytest.raises(ValueError):
        Charter(task_id="t", budgets={"spend": 5.5})  # type: ignore[dict-item]


def test_core_imports_nothing_from_other_folders() -> None:
    """AGENTS.md: core has no I/O and imports nothing from the other folders."""
    core = Path(__file__).parents[2] / "src" / "handfast" / "core"
    banned = {"sqlite3", "socket", "requests", "httpx", "os", "subprocess", "pathlib", "time"}
    for f in core.glob("*.py"):
        for node in ast.walk(ast.parse(f.read_text())):
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else ([node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            )
            for n in names:
                assert not (n.startswith("handfast") and not n.startswith("handfast.core")), (f.name, n)
                assert n.split(".")[0] not in banned, (f.name, n)
