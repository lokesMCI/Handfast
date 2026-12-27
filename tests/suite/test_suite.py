"""The breakage suite: every decision must equal ``rules_give`` (spec/cases/README.md)."""

from pathlib import Path

import pytest

from handfast.suite import load_cases, run_case

SUITE = Path(__file__).parents[2] / "spec" / "cases" / "breakage-suite.json"
CASES = [c for c in load_cases(SUITE) if c["sim"]]


def test_suite_size() -> None:
    assert len(CASES) == 188
    assert sum(1 for c in CASES for s in c["steps"] if "rules_give" in s) == 466


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case_matches_rules_give(case: dict) -> None:  # type: ignore[type-arg]
    rows = run_case(case)
    wrong = [r for r in rows if r["got"] != r["want"]]
    assert not wrong, wrong


def test_reason_differences_are_reported_not_hidden() -> None:
    """Reasons may differ from the paper model; the count is pinned so a change is noticed."""
    diff = [
        (c["id"], r["step"], r["rules"], r["reasons"])
        for c in CASES
        for r in run_case(c)
        if sorted(r["rules"]) != sorted(r["reasons"])
    ]
    assert len(diff) <= 5, diff
