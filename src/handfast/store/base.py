"""Stores keep the records of a task. A store that cannot write makes the guard refuse."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Protocol

from handfast.core.objects import Receipt
from handfast.core.state import State


class StoreError(RuntimeError):
    pass


class Store(Protocol):
    def load(self, task: str) -> State | None: ...
    def save(self, state: State, new: list[Receipt]) -> None: ...
    def receipts(self, task: str) -> list[Receipt]: ...


class MemoryStore:
    """For tests and shadow mode. Lost when the process ends, and the doctor says so."""

    durable = False

    def __init__(self) -> None:
        self._states: dict[str, str] = {}
        self._receipts: dict[str, list[Receipt]] = {}

    def load(self, task: str) -> State | None:
        raw = self._states.get(task)
        return State.model_validate_json(raw) if raw else None

    def save(self, state: State, new: list[Receipt]) -> None:
        self._states[state.task] = state.model_dump_json()
        self._receipts.setdefault(state.task, []).extend(new)

    def receipts(self, task: str) -> list[Receipt]:
        return list(self._receipts.get(task, []))


class SqliteStore:
    """One file. State and new receipts are written in one transaction (F2.9, F3.2)."""

    durable = True

    def __init__(self, path: str | Path) -> None:
        p = str(path)
        for prefix in ("sqlite:///", "sqlite://"):
            if p.startswith(prefix):
                p = p[len(prefix) :]
                break
        self.path = p or ":memory:"
        self._lock = threading.Lock()
        try:
            self._db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=FULL")
            self._db.execute("CREATE TABLE IF NOT EXISTS state (task TEXT PRIMARY KEY, body TEXT NOT NULL)")
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS receipts (n INTEGER PRIMARY KEY AUTOINCREMENT,"
                " task TEXT NOT NULL, id TEXT NOT NULL UNIQUE, body TEXT NOT NULL)"
            )
        except sqlite3.Error as e:
            raise StoreError(str(e)) from e

    def load(self, task: str) -> State | None:
        try:
            with self._lock:
                row = self._db.execute("SELECT body FROM state WHERE task=?", (task,)).fetchone()
        except sqlite3.Error as e:
            raise StoreError(str(e)) from e
        return State.model_validate_json(row[0]) if row else None

    def save(self, state: State, new: list[Receipt]) -> None:
        try:
            with self._lock:
                self._db.execute("BEGIN IMMEDIATE")
                try:
                    self._db.execute(
                        "INSERT INTO state(task, body) VALUES(?, ?) ON CONFLICT(task) DO UPDATE SET body=excluded.body",
                        (state.task, state.model_dump_json()),
                    )
                    self._db.executemany(
                        "INSERT INTO receipts(task, id, body) VALUES(?, ?, ?)",
                        [(r.task, r.id, r.model_dump_json(by_alias=True)) for r in new],
                    )
                    self._db.execute("COMMIT")
                except BaseException:
                    self._db.execute("ROLLBACK")
                    raise
        except sqlite3.Error as e:
            raise StoreError(str(e)) from e

    def receipts(self, task: str) -> list[Receipt]:
        try:
            with self._lock:
                rows = self._db.execute("SELECT body FROM receipts WHERE task=? ORDER BY n", (task,)).fetchall()
        except sqlite3.Error as e:
            raise StoreError(str(e)) from e
        return [Receipt.model_validate_json(r[0]) for r in rows]

    def close(self) -> None:
        self._db.close()


def open_store(spec: str | Store | None) -> Store:
    if spec is None:
        return MemoryStore()
    if isinstance(spec, str):
        if spec in ("memory", "memory://"):
            return MemoryStore()
        if spec.startswith("postgres"):
            from handfast.store.postgres import PostgresStore

            return PostgresStore(spec)
        return SqliteStore(spec)
    return spec
