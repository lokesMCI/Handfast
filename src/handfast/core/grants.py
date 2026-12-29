"""Narrowing: a child grant may only be narrower than its parent (3.4, F3.1). No I/O."""

from __future__ import annotations

from decimal import Decimal

from handfast.core.labels import rank
from handfast.core.limits import narrower
from handfast.core.objects import Permit
from handfast.core.values import parse_quantity


def _amount(x: str) -> Decimal:
    q = parse_quantity(x)
    return q.amount if q else Decimal("Infinity")


def _within(child: Permit, parent: Permit) -> bool:
    return all(a in parent.args and narrower(c, parent.args[a]) for a, c in child.args.items())


def narrow(child: Permit, parents: list[Permit]) -> Permit | None:
    """Return the child permit with inherited checks, or None when it is wider than every parent permit."""
    same = [q for q in parents if q.tool == child.tool]
    if not same:
        return None
    inherited = tuple(sorted({c for q in same for c in q.checks} | set(child.checks)))
    child = child.model_copy(update={"checks": inherited})
    for q in same:
        if not _within(child, q) or set(q.args) - set(child.args):
            continue
        if q.max_calls is not None and (child.max_calls is None or child.max_calls > q.max_calls):
            continue
        if q.max_calls is None and child.calls > q.calls:
            continue
        if any(a not in child.sum_max or _amount(child.sum_max[a]) > _amount(n) for a, n in q.sum_max.items()):
            continue
        if any(child.draws.get(a) != b for a, b in q.draws.items()):
            child = child.model_copy(update={"draws": {**child.draws, **q.draws}})
        if child.unattended and not q.unattended:
            continue
        if any(rank(child.fill.get(a, "operator")) < rank(q.fill.get(a, "operator")) for a in child.args):
            continue
        if q.rows is not None and (child.rows is None or any(r not in q.rows for r in child.rows)):
            continue
        tainted = tuple(dict.fromkeys([*child.tainted_values, *q.tainted_values]))
        return child.model_copy(update={"tainted_values": tainted})
    return None
