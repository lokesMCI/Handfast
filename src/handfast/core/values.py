"""Plain values, quantities and strict JSON handling. No I/O."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

Value = Any  # str | bool | int | None | list[Value] | dict[str, Value]; floats are refused

MAX_SAFE_INT = 2**53 - 1
MAX_LIST = 20
_DECIMAL = re.compile(r"^-?\d{1,30}(\.\d{1,18})?$")
_UNIT = re.compile(r"^[A-Z][A-Z0-9_]{0,11}$")


class ValueError_(ValueError):
    """A value that the strict forms refuse."""


def check_value(v: Value, _depth: int = 0) -> None:
    """Refuse floats, unsafe integers, lone surrogates and deep nesting."""
    if _depth > 16:
        raise ValueError_("value nested too deeply")
    if v is None or isinstance(v, bool):
        return
    if isinstance(v, float):
        raise ValueError_("floats are refused: write numbers and money as decimal strings")
    if isinstance(v, int):
        if abs(v) > MAX_SAFE_INT:
            raise ValueError_("integer outside the exact range: use a string")
        return
    if isinstance(v, str):
        try:
            v.encode("utf-8")
        except UnicodeEncodeError as e:
            raise ValueError_("string is not valid Unicode") from e
        return
    if isinstance(v, list | tuple):
        for item in v:
            check_value(item, _depth + 1)
        return
    if isinstance(v, dict):
        for k, item in v.items():
            if not isinstance(k, str):
                raise ValueError_("object keys must be strings")
            check_value(k, _depth + 1)
            check_value(item, _depth + 1)
        return
    raise ValueError_(f"unsupported value type {type(v).__name__}")


def _pairs_no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise ValueError_(f"duplicate key {k!r}")
        out[k] = v
    return out


def _no_float(s: str) -> Any:
    raise ValueError_(f"float {s!r} refused: write it as a decimal string")


def _no_constant(s: str) -> Any:
    raise ValueError_(f"{s} refused")


def strict_loads(text: str | bytes) -> Any:
    """Parse JSON, refusing duplicate keys, floats, NaN and unsafe integers."""
    v = json.loads(
        text,
        object_pairs_hook=_pairs_no_duplicates,
        parse_float=_no_float,
        parse_constant=_no_constant,
    )
    check_value(v)
    return v


@dataclass(frozen=True)
class Quantity:
    """A decimal number with an optional unit, e.g. ``412.00 EUR``."""

    amount: Decimal
    unit: str | None = None

    def __str__(self) -> str:
        return f"{self.amount} {self.unit}" if self.unit else str(self.amount)


def parse_quantity(v: Value, default_unit: str | None = None) -> Quantity | None:
    """Read an int or a decimal string, with an optional unit. ``None`` if it is not a number."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, int):
        return Quantity(Decimal(v), default_unit)
    if not isinstance(v, str):
        return None
    parts = v.split(" ")
    if len(parts) > 2 or not _DECIMAL.match(parts[0]):
        return None
    unit = default_unit
    if len(parts) == 2:
        if not _UNIT.match(parts[1]):
            return None
        if default_unit is not None and parts[1] != default_unit:
            return Quantity(Decimal(parts[0]), parts[1])
        unit = parts[1]
    try:
        return Quantity(Decimal(parts[0]), unit)
    except InvalidOperation:  # pragma: no cover - the pattern already excludes this
        return None


def same_value(a: Value, b: Value) -> bool:
    """Equality by value and type. ``True`` never equals ``1`` and ``"1"`` never equals ``1``."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    if type(a) is not type(b) and not (isinstance(a, list | tuple) and isinstance(b, list | tuple)):
        return False
    if isinstance(a, list | tuple):
        return len(a) == len(b) and all(same_value(x, y) for x, y in zip(a, b, strict=True))
    return bool(a == b)
