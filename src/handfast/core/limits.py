"""The closed vocabulary of limits (section 3.3), path comparison and narrowing. No I/O."""

from __future__ import annotations

import posixpath
import re
import urllib.parse
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, model_validator

from handfast.core.values import MAX_LIST, Value, check_value, parse_quantity, same_value

LimitKind = Literal["eq", "in", "max", "min", "under", "starts", "open", "any"]
KINDS: tuple[str, ...] = ("eq", "in", "max", "min", "under", "starts", "open", "any")
_PLAIN = re.compile(r"^[A-Za-z0-9_-]+$")
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")
_DEFAULT_PORT = {"http": 80, "https": 443}


class Limit(BaseModel):
    """One limit on one argument. ``kind`` is kept as text so an unknown kind can be denied."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: str
    value: Any = None

    @model_validator(mode="after")
    def _check(self) -> Limit:
        if self.kind in ("open", "any"):
            if self.value is not None:
                raise ValueError(f"{self.kind} takes no value")
            return self
        check_value(self.value)
        if self.kind == "in" and (not isinstance(self.value, list | tuple) or len(self.value) > MAX_LIST):
            raise ValueError(f"'in' needs a list of at most {MAX_LIST} values")
        if self.kind in ("max", "min") and parse_quantity(self.value) is None:
            raise ValueError(f"'{self.kind}' needs a number written as an integer or a decimal string")
        if self.kind in ("under", "starts") and not isinstance(self.value, str):
            raise ValueError(f"'{self.kind}' needs text")
        if self.kind == "starts" and not _PLAIN.match(self.value):
            raise ValueError("'starts' takes plain names only")
        return self

    @property
    def known(self) -> bool:
        return self.kind in KINDS

    @property
    def closed(self) -> bool:
        """Anything but ``any`` or ``open``."""
        return self.kind not in ("any", "open")

    def describe(self) -> str:
        words = {
            "eq": "exactly",
            "in": "one of",
            "max": "at most",
            "min": "at least",
            "under": "inside",
            "starts": "starting with",
        }
        if self.kind == "open":
            return "open: found by the agent, then checked with you"
        if self.kind == "any":
            return "any value"
        return f"{words.get(self.kind, self.kind)} {self.value}"

    def to_wire(self) -> Any:
        return self.kind if self.kind in ("open", "any") else {self.kind: self.value}

    @classmethod
    def from_wire(cls, w: Any) -> Limit:
        if isinstance(w, Limit):
            return w
        if isinstance(w, str):
            return cls(kind=w)
        if isinstance(w, dict) and set(w) == {"kind", "value"}:  # the stored form
            return cls(kind=str(w["kind"]), value=w["value"])
        if isinstance(w, dict) and len(w) == 1:
            ((k, v),) = w.items()
            if k in ("open", "any"):
                return cls(kind=k)
            if k == "prefix":  # older spelling of 'under'
                k = "under"
            return cls(kind=str(k), value=v)
        raise ValueError(f"not a limit: {w!r}")


def eq(v: Value) -> Limit:
    return Limit(kind="eq", value=v)


def in_(vs: list[Value]) -> Limit:
    return Limit(kind="in", value=list(vs))


def max_(v: Value) -> Limit:
    return Limit(kind="max", value=v)


def min_(v: Value) -> Limit:
    return Limit(kind="min", value=v)


def under(v: str) -> Limit:
    return Limit(kind="under", value=v)


def starts(v: str) -> Limit:
    return Limit(kind="starts", value=v)


def open_() -> Limit:
    return Limit(kind="open")


def any_() -> Limit:
    return Limit(kind="any")


# ---------------------------------------------------------------- paths and addresses


def _odd(s: str) -> bool:
    """Characters that make two parties read one path differently."""
    return any(ord(c) < 0x20 or c in "\\\x7f" for c in s) or not s.isascii()


def _split_url(s: str) -> tuple[str, str, int | None, str] | None:
    try:
        u = urllib.parse.urlsplit(s)
        port = u.port
    except ValueError:
        return None
    if not u.scheme or u.hostname is None or u.username is not None or u.password is not None:
        return None
    scheme = u.scheme.lower()
    host = u.hostname.lower().rstrip(".")
    if not host or not host.isascii():
        return None
    if port is None:
        port = _DEFAULT_PORT.get(scheme)
    return scheme, host, port, u.path or "/"


def _decode(path: str) -> str | None:
    """Percent-decode until stable. ``None`` if it hides an odd character."""
    for _ in range(4):
        nxt = urllib.parse.unquote(path)
        if nxt == path:
            break
        path = nxt
    else:
        return None
    return None if _odd(path) else path


def _parts(path: str) -> list[str]:
    return [p for p in posixpath.normpath(path).split("/") if p not in ("", ".")]


def _path_under(v: str, x: str) -> bool:
    if posixpath.isabs(v) != posixpath.isabs(x) and x not in ("/", "."):
        return False
    pv, px = _parts(v), _parts(x)
    if ".." in pv or ".." in px:
        return False
    return pv[: len(px)] == px


def is_under(v: Value, x: str) -> bool:
    """Permission test: ``v`` resolves to the same scheme and host as ``x`` and to a
    path whose whole parts start with those of ``x``. Anything odd is outside."""
    if not isinstance(v, str) or not isinstance(x, str):
        return False
    if _SCHEME.match(x):
        a, b = _split_url(v), _split_url(x)
        if a is None or b is None or a[:3] != b[:3]:
            return False
        va, vb = _decode(a[3]), _decode(b[3])
        return va is not None and vb is not None and _path_under(va, vb)
    if _SCHEME.match(v):
        return False
    dv = _decode(v)
    return dv is not None and not _odd(x) and _path_under(dv, x)


def may_be_under(v: Value, x: str) -> bool:
    """Prohibition test. Fails closed: an odd value that could point into ``x`` counts as inside."""
    if not isinstance(v, str) or not isinstance(x, str):
        return False
    if is_under(v, x):
        return True
    if _SCHEME.match(x):
        a, b = _split_url(v), _split_url(x)
        if a is None or b is None:
            return bool(_SCHEME.match(v)) and a is None
        if a[:3] != b[:3]:
            return False
        tail = "/".join(_parts(b[3]))
    else:
        tail = "/".join(_parts(x))
    # odd characters, traversal that cannot be resolved, or mixed encodings
    loose = urllib.parse.unquote(urllib.parse.unquote(v)).replace("\\", "/")
    loose = "".join(c for c in loose if ord(c) >= 0x20)
    lv = "/".join(_parts(loose.split("://", 1)[-1] if "://" in loose else loose))
    if _SCHEME.match(x) and "/" in lv:
        lv = lv.split("/", 1)[1]
    elif _SCHEME.match(x):
        lv = ""
    return bool(tail) and (lv == tail or lv.startswith(tail + "/") or lv.lower().startswith(tail.lower()))


# ---------------------------------------------------------------- checking


def passes(limit: Limit, v: Value) -> bool:
    """Does ``v`` pass ``limit``? Unknown kinds never pass. Lists pass if every entry does."""
    if not limit.known:
        return False
    if limit.kind in ("any", "open"):
        return True
    if isinstance(v, list | tuple):
        return len(v) <= MAX_LIST and all(passes(limit, e) for e in v)
    x = limit.value
    if limit.kind == "eq":
        return same_value(v, x)
    if limit.kind == "in":
        return any(same_value(v, e) for e in x)
    if limit.kind in ("max", "min"):
        a, b = parse_quantity(v), parse_quantity(x)
        if a is None or b is None or isinstance(v, bool):
            return False
        if a.unit != b.unit and a.unit is not None and b.unit is not None:
            return False
        return a.amount <= b.amount if limit.kind == "max" else a.amount >= b.amount
    if limit.kind == "under":
        return is_under(v, x)
    if limit.kind == "starts":
        return isinstance(v, str) and bool(_PLAIN.match(v)) and v.startswith(x)
    return False


def lists(limit: Limit | None, v: Value) -> bool:
    """Is ``v`` equal to a constant the limit lists (``eq`` or ``in``)?"""
    if limit is None:
        return False
    if limit.kind == "eq":
        return same_value(v, limit.value)
    if limit.kind == "in":
        return any(same_value(v, e) for e in limit.value)
    return False


def narrower(child: Limit, parent: Limit) -> bool:
    """Is every value ``child`` lets through also let through by ``parent``?"""
    if not child.known or not parent.known:
        return False
    if parent.kind == "any":
        return True
    if parent.kind == "open":
        return child.kind != "any"  # an open slot stays confirmed by a person below
    if child.kind in ("open", "any"):
        return False
    if child.kind == "eq":
        return passes(parent, child.value)
    if child.kind == "in":
        return all(passes(parent, e) for e in child.value)
    if child.kind != parent.kind:
        return False
    if child.kind in ("max", "min"):
        a, b = parse_quantity(child.value), parse_quantity(parent.value)
        if a is None or b is None or a.unit != b.unit:
            return False
        return a.amount <= b.amount if child.kind == "max" else a.amount >= b.amount
    if child.kind == "under":
        return is_under(child.value, parent.value)
    if child.kind == "starts":
        return str(child.value).startswith(str(parent.value))
    return False
