"""The command line: init, doctor, manifest, parked, stop, bundle, verify, suite."""

import json
from pathlib import Path

import pytest

from handfast import Charter, Guard, Permit, eq
from handfast.cli.main import main
from handfast.manifests import builtin_manifests


def test_ten_tool_families_ship_and_load() -> None:
    m = builtin_manifests()
    families = {name.split(".")[0] for name in m}
    assert families == {"files", "git", "mail", "calendar", "web", "http", "bank", "db", "shell"}
    assert {"web.fetch", "web.search"} <= set(m) and m["shell.run"].opaque and m["bank.pay"].class_ == "R3"


def test_cli_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["init"]) == 0 and (tmp_path / "manifests" / "bank.pay.yaml").exists()
    charter = Charter(task_id="t1", permits=(Permit(tool="mail.send", args={"to": eq("boss@example.com")}),))
    (tmp_path / "charter.json").write_text(charter.model_dump_json(by_alias=True))
    g = Guard(charter, "manifests/", "sqlite:///handfast.db")
    g.observe("untrusted", source="web page")  # outside text was read: an off-charter call is refused and parked
    assert g.check_call("mail.send", {"to": "evil@example.com", "body": "x"}).verdict == "deny"
    assert main(["doctor"]) == 0
    assert main(["parked"]) == 0 and "mail.send" in capsys.readouterr().out
    assert main(["bundle", "-o", "case.hfb", "--key", ".handfast/operator.key.json"]) == 0
    assert main(["verify", "case.hfb", "--trust", "issuers.json"]) == 0
    out = capsys.readouterr().out
    assert "receipt chain" in out and "who pays" in out
    b = json.loads((tmp_path / "case.hfb").read_text())
    b["receipts"][0]["tool"] = "other"
    (tmp_path / "bad.hfb").write_text(json.dumps(b))
    assert main(["verify", "bad.hfb", "--trust", "issuers.json"]) == 1
    assert main(["stop", "t1"]) == 0 and "CLOSED" in capsys.readouterr().out
    assert (
        Guard(charter, "manifests/", "sqlite:///handfast.db")
        .check_call("mail.send", {"to": "boss@example.com"})
        .verdict
        == "deny"
    )


def test_manifest_draft_is_strict_and_diff_sees_a_change(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    schema = tmp_path / "tool.json"
    schema.write_text(json.dumps({"name": "crm.update", "inputSchema": {"properties": {"id": {}, "note": {}}}}))
    assert main(["manifest", "draft", str(schema)]) == 0
    out = capsys.readouterr().out
    assert "class: R3" in out and "note: control" in out
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        d.mkdir()
        (d / "t.yaml").write_text("tool: t\nargs: {x: control}\nclass: R1\negress: false\n")
    assert main(["manifest", "diff", str(a), str(b)]) == 0
    (b / "t.yaml").write_text("tool: t\nargs: {x: content}\nclass: R1\negress: false\n")
    assert main(["manifest", "diff", str(a), str(b)]) == 1


def test_suite_without_the_cases_says_where_they_are(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The installed package does not carry the design cases."""
    assert main(["suite", str(tmp_path / "none")]) == 2
    assert "spec/cases" in capsys.readouterr().out
