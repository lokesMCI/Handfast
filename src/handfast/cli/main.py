"""The ``handfast`` command. Everything works on local files; nothing is sent anywhere."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import yaml

from handfast.core.objects import Charter, Manifest
from handfast.guard import Guard, load_manifests, tool_pin
from handfast.manifests import builtin_dir
from handfast.oversight.receipts import verify_bundle, write_bundle
from handfast.oversight.signing import Signer, Trust

CONFIG = "handfast.yaml"


def _config(path: str) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise SystemExit(f"{path} not found. Run `handfast init` first.")
    return dict(yaml.safe_load(p.read_text()) or {})


def _guard(args: argparse.Namespace) -> Guard:
    cfg = _config(args.config)
    charter = Charter.model_validate(json.loads(Path(cfg["charter"]).read_text()))
    if args.task and args.task != charter.task_id:
        raise SystemExit(f"the charter in {cfg['charter']} is for task {charter.task_id}, not {args.task}")
    return Guard(charter, cfg.get("manifests", "manifests/"), cfg.get("store", "sqlite:///handfast.db"))


def cmd_init(args: argparse.Namespace) -> int:
    root = Path(args.dir)
    (root / "manifests").mkdir(parents=True, exist_ok=True)
    for f in builtin_dir().glob("*.yaml"):
        if not (root / "manifests" / f.name).exists():
            shutil.copy(f, root / "manifests" / f.name)
    keys = root / ".handfast"
    keys.mkdir(exist_ok=True)
    trust = Trust()
    for name, level in (("person", "device"), ("operator", "operator"), ("agent", "operator")):
        path = keys / f"{name}.key.json"
        signer = Signer.load(path) if path.exists() else Signer.generate(name, level)  # type: ignore[arg-type]
        signer.save(path)
        trust.add(signer)
    trust.save(root / "issuers.json")
    Trust(Signer.load(keys / "person.key.json")).save(root / "person.pub.json")  # what a service needs to know
    (keys / ".gitignore").write_text("*\n")
    cfg = root / CONFIG
    if not cfg.exists():
        cfg.write_text("charter: charter.json\nmanifests: manifests/\nstore: sqlite:///handfast.db\nmode: advisory\n")
    print(
        f"Wrote {cfg}, manifests/, issuers.json, person.pub.json and development keys in {keys}/ "
        "(never use them in production)."
    )
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    d = _guard(args).doctor()
    print(d)
    return 1 if d.findings else 0


def cmd_manifest(args: argparse.Namespace) -> int:
    if args.action == "draft":
        schema = json.loads(Path(args.file).read_text())
        props = schema.get("inputSchema", schema.get("input_schema", schema)).get("properties", {})
        doc = {
            "tool": schema.get("name", Path(args.file).stem),
            "args": dict.fromkeys(props, "control"),  # the strictest role; a person relaxes it
            "class": "R3",
            "egress": True,
            "opaque": True,
        }
        print("# DRAFT: every argument is 'control' and the class is R3 until a person reviews it.")
        print(yaml.safe_dump(doc, sort_keys=False), end="")
        return 0
    old, new = load_manifests(args.file), load_manifests(args.other)
    changed = 0
    for name in sorted(set(old) | set(new)):
        a, b = old.get(name), new.get(name)
        if a is None or b is None:
            print(f"{name}: {'added' if a is None else 'removed'}")
            changed += 1
        elif tool_pin(a) != tool_pin(b):
            fields = [k for k in Manifest.model_fields if getattr(a, k) != getattr(b, k)]
            print(f"{name}: changed ({', '.join(fields)}). Review and sign again.")
            changed += 1
    print("no changes" if not changed else f"{changed} tool(s) differ")
    return 1 if changed else 0


def cmd_parked(args: argparse.Namespace) -> int:
    g = _guard(args)
    items = g.parked()
    for i, p in enumerate(items):
        print(f"[{i}] {p.tool} {p.args}  rules: {', '.join(p.rules)}  origin: {p.origin or '-'}")
    if not items:
        print("nothing is parked")
    if args.approve is not None:
        ap = g.approve_parked(args.approve, args.by)
        print("approved once" if ap else "refused")
        return 0 if ap else 1
    return 0


def cmd_stop(args: argparse.Namespace) -> int:
    rep = _guard(args).stop(args.grant, by=args.by)
    print(rep.state)
    for item in rep.open:
        print(f"  open: {item.where}: {item.why}" + (f" (undo: {item.undo})" if item.undo else ""))
    return 0 if rep.state == "CLOSED" else 2


def cmd_bundle(args: argparse.Namespace) -> int:
    key = Path(args.key) if args.key else None
    path = write_bundle(_guard(args), args.output, Signer.load(key) if key else None)
    print(f"wrote {path}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    lines = verify_bundle(args.file, Trust.load(args.trust) if args.trust else None)
    for line in lines:
        print(line)
    return 1 if any(x.state == "BROKEN" for x in lines) else 0


def cmd_suite(args: argparse.Namespace) -> int:
    from handfast.suite import load_cases, run_case

    total = wrong = 0
    path = Path(args.dir)
    if not path.exists():
        print(
            f"{path} not found. The cases are in the repository: https://github.com/lokesMCI/Handfast/tree/main/spec/cases"
        )
        return 2
    for case in load_cases(path / "breakage-suite.json" if path.is_dir() else path):
        if not case.get("sim"):
            continue
        for row in run_case(case):
            total += 1
            wrong += row["got"] != row["want"]
    print(f"{total - wrong}/{total} decisions match rules_give")
    return 1 if wrong else 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="handfast", description="A safety layer for AI agents.")
    p.add_argument("--config", default=CONFIG)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init", help="development keys, manifests/ and handfast.yaml")
    s.add_argument("dir", nargs="?", default=".")
    s.set_defaults(fn=cmd_init)
    s = sub.add_parser("doctor", help="which mode this setup really reaches")
    s.add_argument("task", nargs="?")
    s.set_defaults(fn=cmd_doctor)
    s = sub.add_parser("manifest", help="draft a manifest from a tool schema, or compare two folders")
    s.add_argument("action", choices=["draft", "diff"])
    s.add_argument("file")
    s.add_argument("other", nargs="?")
    s.set_defaults(fn=cmd_manifest)
    s = sub.add_parser("parked", help="refused actions a person may allow once")
    s.add_argument("task", nargs="?")
    s.add_argument("--approve", type=int)
    s.add_argument("--by", default="person")
    s.set_defaults(fn=cmd_parked)
    s = sub.add_parser("stop", help="stop a task or one branch")
    s.add_argument("task", nargs="?")
    s.add_argument("--grant")
    s.add_argument("--by", default="person")
    s.set_defaults(fn=cmd_stop)
    s = sub.add_parser("bundle", help="write the evidence of a task to a file")
    s.add_argument("task", nargs="?")
    s.add_argument("-o", "--output", default="case.hfb")
    s.add_argument("--key")
    s.set_defaults(fn=cmd_bundle)
    s = sub.add_parser("verify", help="check an evidence file")
    s.add_argument("file")
    s.add_argument("--trust")
    s.set_defaults(fn=cmd_verify)
    s = sub.add_parser("suite", help="run the 188 cases of the specification")
    s.add_argument("dir", nargs="?", default="spec/cases")
    s.set_defaults(fn=cmd_suite)
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.cmd == "manifest" and args.action == "diff" and not args.other:
        raise SystemExit("manifest diff needs two folders")
    return int(args.fn(args))


if __name__ == "__main__":
    sys.exit(main())
