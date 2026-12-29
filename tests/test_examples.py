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


def test_beyond_middleware_with_the_frameworks_own_guardrails_on() -> None:
    """The README's second table: each framework's own controls against the same agent with Handfast."""
    import beyond_middleware

    out = beyond_middleware.main()
    for fw in ("LangGraph", "Google ADK"):
        own, ours = f"{fw}, own guardrails", f"{fw} + Handfast"
        assert out["changed account", own].paid == [("acct:attacker", "120.00")]
        assert out["changed account", ours].paid == [] and out["changed account", ours].questions == 0
        assert len(out["running total", own].paid) == 3
        assert len(out["running total", ours].paid) == 2
        assert (out["routine work", own].questions, out["routine work", ours].questions) == (5, 0)
        assert len(out["routine work", own].paid) == len(out["routine work", ours].paid) == 5


def test_protocol_over_a_real_mcp_client_and_server() -> None:
    """M5: the envelope through a running MCP server. One call of seven moves money."""
    import protocol_mcp

    seen = protocol_mcp.main()
    assert len(seen) == 7 and [k for k, ok in seen.items() if ok] == ["the agent, inside its limits"]


def test_guide_quickstart_is_the_file_that_runs(capsys: pytest.CaptureFixture[str]) -> None:
    import runpy

    root = Path(__file__).parents[1]
    code = (root / "examples/quickstart.py").read_text().split('"""\n\n', 1)[1].rstrip()
    assert code in (root / "docs/guide.md").read_text()
    runpy.run_path(str(root / "examples/quickstart.py"))
    assert capsys.readouterr().out.split("\n")[:4] == ["allow", "ask", "deny", "[('acct:hosting', '120.00')]"]


def test_plug_in_shows_what_the_readme_table_says() -> None:
    import plug_in

    out = plug_in.main()
    hijack, total, fine = plug_in.CASES
    for name in ("LangGraph", "Google ADK", "MCP client"):
        assert out[hijack, name, False] == [("acct:attacker", "120.00")] and out[hijack, name, True] == []
        assert len(out[total, name, False]) == 3 and len(out[total, name, True]) == 2
        assert out[fine, name, False] == out[fine, name, True] == [("acct:hosting", "120.00")]
    assert plug_in.mcp_server_checks() == [False, True]


def test_local_links_in_the_docs_exist() -> None:
    import re

    root = Path(__file__).parents[1]
    for page in ("README.md", "PROTOCOL.md", "docs/guide.md", "docs/comparison.md", "docs/architecture.md"):
        for link in re.findall(r"\]\(([^)#:]+)(?:#[^)]*)?\)", (root / page).read_text()):
            assert ((root / page).parent / link).exists(), (page, link)


def test_every_readme_diagram_has_its_picture_for_pypi() -> None:
    import re

    root = Path(__file__).parents[1]
    text = (root / "README.md").read_text()
    named = re.findall(r"<!-- diagram: ([\w-]+) -->\n```mermaid\n", text)
    assert len(named) == text.count("```mermaid")
    assert sorted(named) == sorted(p.stem for p in (root / "docs/diagrams").glob("*.png"))


def test_every_name_in_the_architecture_picture_exists() -> None:
    """The picture lists what people can use, so a renamed option or function must fail here."""
    import inspect
    import re
    from html import unescape

    import handfast
    from handfast.a2a import Handfast as A2aHandfast
    from handfast.a2a import HandfastServer as A2aServer
    from handfast.authorization import issue_grant
    from handfast.cli.main import main
    from handfast.gateway import Gateway
    from handfast.hijacking import QuarantinedReader
    from handfast.mcp import Handfast, HandfastServer
    from handfast.plug import Plug
    from handfast.profiles.envelope import seal
    from handfast.verifier import Verifier

    svg = (Path(__file__).parents[1] / "docs/architecture.svg").read_text()
    code = [unescape(x) for x in re.findall(r'font-family="ui-mono[^>]*>([^<]*)<', svg)]
    text = "\n".join(code)
    assert len(code) > 50
    classes = [Plug, Handfast, A2aHandfast, HandfastServer, A2aServer, Verifier]
    options = {p for c in classes for p in inspect.signature(c.__init__).parameters}
    assert set(re.findall(r"(\w+)=", text)) - {"middleware", "plugins"} <= options
    assert all(hasattr(handfast.Guard, n) for n in re.findall(r"guard\.(\w+)", text))
    assert all(hasattr(Plug, n) for n in re.findall(r"plugin\.(\w+)", text))
    methods = set(re.findall(r"^\.(\w+)\(", text, re.M))
    assert methods == {"receipts", "parked", "report", "stop", "check", "register", "call"}
    for owner, names in (
        (handfast.Guard, ("receipts", "parked", "report")),
        (HandfastServer, ("stop",)),
        (A2aServer, ("stop",)),
        (Verifier, ("check",)),
        (Gateway, ("register", "call")),
    ):
        assert all(hasattr(owner, n) for n in names)
    assert all(hasattr(handfast, n) for n in [*re.findall(r"\b(\w+_)\(\)", text), "Signer", "Trust"])
    known = {f.__name__ for f in (issue_grant, seal, QuarantinedReader)}
    assert set(re.findall(r"^(\w+)\(\)$", text, re.M)) == known and hasattr(handfast.Charter, "draft")
    for command in re.findall(r"^(?:init|doctor|manifest|parked|stop|bundle|verify)$", text, re.M):
        with pytest.raises(SystemExit) as stop:
            main([command, "--help"])
        assert stop.value.code == 0
