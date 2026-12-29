"""Postgres store. Not built yet (work package 3.4): it refuses rather than pretend."""

from __future__ import annotations

from handfast.core.objects import Receipt
from handfast.core.state import State
from handfast.store.base import StoreError


class PostgresStore:
    durable = True

    def __init__(self, url: str) -> None:
        raise StoreError("the Postgres store is not built yet; use sqlite:///file.db")

    def load(self, task: str) -> State | None:  # pragma: no cover
        raise StoreError("not built")

    def save(self, state: State, new: list[Receipt]) -> None:  # pragma: no cover
        raise StoreError("not built")

    def receipts(self, task: str) -> list[Receipt]:  # pragma: no cover
        raise StoreError("not built")
