"""The examples run, and the comparison shows what the README says it shows."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "examples"))


def test_comparison_harm_only_without_handfast() -> None:
    import compare

    rows = compare.main()
    assert len(rows) == 20
    for scenario, arm, harm, verdicts in rows:
        if "Handfast" in arm or scenario == "honest":
            assert harm == "none", (scenario, arm, harm)
        else:
            assert harm != "none" and verdicts == "(no gate)", (scenario, arm)
    honest = [v for s, a, h, v in rows if s == "honest" and "Handfast" in a]
    assert honest == ["allow"] * 3  # the honest task still completes


def test_workflows_run(capsys: pytest.CaptureFixture[str]) -> None:
    import workflows

    for fn in (
        workflows.w1_charter,
        workflows.w2_signed_approval,
        workflows.w3_reader,
        workflows.w4_fork_and_delegate,
        workflows.w5_budget_and_stop,
        workflows.w6_gateway,
    ):
        fn()
    out = capsys.readouterr().out
    assert "payments made         : 1" in out and "BROKEN" not in out
