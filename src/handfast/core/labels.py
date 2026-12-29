"""Labels: where a value came from and who may read it. No I/O."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

IntegrityName = Literal["untrusted", "vouched", "operator", "principal"]
INTEGRITY: tuple[IntegrityName, ...] = ("untrusted", "vouched", "operator", "principal")
Readers = Literal["public"] | tuple[str, ...]


def rank(i: str) -> int:
    """Position in untrusted < vouched < operator < principal. Unknown names are lowest."""
    return INTEGRITY.index(i) if i in INTEGRITY else 0


class Label(BaseModel):
    """Integrity, readers and source of one piece of content."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    integrity: IntegrityName = "untrusted"
    readers: Readers = ()
    source: str = ""
    parents: tuple[str, ...] = ()

    @field_validator("readers", mode="before")
    @classmethod
    def _readers(cls, v: object) -> object:
        if v == "public":
            return "public"
        if isinstance(v, list | tuple | set | frozenset):
            return tuple(sorted({str(x) for x in v}))
        return v

    @field_validator("parents", mode="before")
    @classmethod
    def _parents(cls, v: object) -> object:
        return tuple(v) if isinstance(v, list) else v

    @property
    def untrusted(self) -> bool:
        return self.integrity == "untrusted"


CLEAN = Label(integrity="principal", readers="public", source="principal")
LOST = Label(integrity="untrusted", readers=(), source="lost")
"""What a value gets when its label is missing: lowest origin, nobody may read it."""


def join_readers(a: Readers, b: Readers) -> Readers:
    if a == "public":
        return b
    if b == "public":
        return a
    return tuple(sorted(set(a) & set(b)))


def join(a: Label, b: Label) -> Label:
    """Lowest integrity, intersection of readers. The result is never above either input."""
    low = a if rank(a.integrity) <= rank(b.integrity) else b
    return Label(
        integrity=low.integrity,
        readers=join_readers(a.readers, b.readers),
        source=low.source,
    )


def join_all(labels: Iterable[Label], start: Label = CLEAN) -> Label:
    out = start
    for lab in labels:
        out = join(out, lab)
    return out


def can_read(readers: Readers, destination: str | None) -> bool:
    """Is ``destination`` (service:account:object) among ``readers``?

    A reader names a destination exactly, or a prefix of whole parts: the reader
    ``bank:acme`` covers ``bank:acme:invoice-7``.
    """
    if readers == "public":
        return True
    if destination is None:
        return False
    return any(destination == r or destination.startswith(r + ":") for r in readers)


def cap(label: Label, ceiling: IntegrityName) -> Label:
    """Apply a receiver's ceiling. A label may be lowered, never raised."""
    if rank(label.integrity) <= rank(ceiling):
        return label
    return label.model_copy(update={"integrity": ceiling})
