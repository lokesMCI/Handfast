"""Evidence: a bundle of the charter, the approvals and the receipt chain, and a verifier
that says for each part whether it is shown or absent (F2.9, 8.13). It never says who pays."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from handfast.core.objects import Approval, Charter, Receipt
from handfast.oversight.signing import SignatureError, Signer, Trust, same_payload

if TYPE_CHECKING:
    from handfast.guard import Guard

VERSION = "handfast-bundle/1"


@dataclass(frozen=True)
class Line:
    what: str
    finding: str
    state: str  # shown | ABSENT | BROKEN

    def __str__(self) -> str:
        return f"{self.what:<22} {self.finding:<44} {self.state}"


def bundle(guard: Guard, signer: Signer | None = None) -> dict[str, Any]:
    from handfast.guard import record_hash

    rs = guard.receipts()
    out: dict[str, Any] = {
        "version": VERSION,
        "charter": guard.charter.model_dump(mode="json", by_alias=True),
        "approvals": [a.model_dump(mode="json", by_alias=True) for a in guard.state.approvals],
        "receipts": [r.model_dump(mode="json", by_alias=True) for r in rs],
        "head": record_hash(rs[-1]) if rs else None,
        "writer": guard.writer,
        "mode": guard.mode,
    }
    signer = signer or guard.signer
    if signer is not None and rs:
        out["head_signature"] = signer.sign({"task": guard.charter.task_id, "head": out["head"]}, "receipts")
    return out


def write_bundle(guard: Guard, path: str | Path, signer: Signer | None = None) -> Path:
    p = Path(path)
    p.write_text(json.dumps(bundle(guard, signer), indent=1))
    return p


def verify_bundle(b: dict[str, Any] | str | Path, trust: Trust | None = None) -> list[Line]:
    from handfast.guard import record_hash

    if not isinstance(b, dict):
        b = json.loads(Path(b).read_text())
    assert isinstance(b, dict)
    trust = trust or Trust()
    lines: list[Line] = []
    try:
        charter = Charter.model_validate(b["charter"])
        receipts = [Receipt.model_validate(r) for r in b["receipts"]]
        approvals = [Approval.model_validate(a) for a in b["approvals"]]
    except Exception:
        return [Line("bundle", "cannot be read", "BROKEN")]
    name = f"charter v{charter.version}"
    if not charter.signature:
        lines.append(Line(name, "not signed", "ABSENT"))
    else:
        try:
            v = same_payload(charter.signature, trust, "charter", charter.signing_body())
            lines.append(Line(name, f"signed by {v.name} ({v.level})", "shown"))
        except SignatureError as e:
            lines.append(Line(name, str(e), "BROKEN"))
    prev: str | None = None
    ok = True
    for r in receipts:
        ok = ok and r.prev == prev and r.task == charter.task_id
        prev = record_hash(r)
    if not ok or prev != b.get("head"):
        lines.append(Line("receipt chain", "a record is missing, changed or out of order", "BROKEN"))
    else:
        lines.append(Line("receipt chain", f"{len(receipts)} records, unbroken", "shown"))
    sig = b.get("head_signature")
    if not sig:
        lines.append(Line("chain signature", f"written {b.get('writer', 'in_process')}, not signed", "ABSENT"))
    else:
        try:
            v = same_payload(sig, trust, "receipts", {"task": charter.task_id, "head": b.get("head")})
            lines.append(Line("chain signature", f"signed by {v.name}", "shown"))
        except SignatureError as e:
            lines.append(Line("chain signature", str(e), "BROKEN"))
    digests = {r.digest for r in receipts}
    for a in approvals:
        where = "matches a recorded action" if a.digest in digests else "no matching action"
        level, note = "ABSENT", "unsigned, "
        if a.signature:
            try:
                v = same_payload(a.signature, trust, "approval", {"digest": a.digest, "display_hash": a.display_hash})
                level, note = "shown", f"signed by {v.name} ({v.level}), "
            except SignatureError as e:
                level, note = "BROKEN", f"{e}, "
        elif a.signer_level != "none":
            note = f"recorded as signed ({a.signer_level}) but the signature is not in this record, "
        lines.append(Line(f"approval {a.id[:10]}", f"by {a.approver}: {note}{where}", level))
    for r in receipts:
        if r.verdict == "allow" and r.outcome != "none":
            lines.append(Line(f"receipt {r.action_id[:10]}", f"{r.tool}: {r.outcome}, written {r.writer}", "shown"))
    lines.append(Line("other party's half", "not part of this record", "ABSENT"))
    lines.append(Line("who pays", "not decided by this record", "-"))
    return lines
