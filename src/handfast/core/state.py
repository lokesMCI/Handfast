"""The records of one task, as plain data. The guard changes it; a store keeps it. No I/O."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from handfast.core.labels import CLEAN, Label
from handfast.core.objects import Approval, GrantLink, Receipt


class Pending(BaseModel):
    """An action waiting for a person."""

    agent: str
    digest: str
    step_key: str
    action_id: str
    tool: str
    rules: list[str]
    args: dict[str, Any] = Field(default_factory=dict)
    destination: str | None = None
    class_: str = "R3"
    origin: str = ""
    parked: bool = False
    at: float = 0.0
    display_hash: str = ""
    shape: str = ""


class Sent(BaseModel):
    """An effect that was started: the row the sink and the stop report read."""

    step_key: str
    tool: str
    digest: str
    grant: str
    class_: str
    outcome: str = "intent"
    undo: str | None = None
    where: str = ""


class State(BaseModel):
    task: str
    epoch: int = 0
    stopped: set[str] = Field(default_factory=set)
    frozen: list[tuple[str, list[str]]] = Field(default_factory=list)
    chains: dict[str, tuple[GrantLink, ...]] = Field(default_factory=dict)
    contexts: dict[str, Label] = Field(default_factory=dict)
    lease: dict[str, float] = Field(default_factory=dict)
    handles: dict[str, tuple[Any, Label]] = Field(default_factory=dict)
    memory: dict[str, Label] = Field(default_factory=dict)
    calls: dict[str, int] = Field(default_factory=dict)
    sums: dict[str, str] = Field(default_factory=dict)
    budgets: dict[str, str] = Field(default_factory=dict)
    steps: dict[str, str] = Field(default_factory=dict)
    step_receipts: dict[str, str] = Field(default_factory=dict)
    action_ids: dict[str, str] = Field(default_factory=dict)
    asked: dict[str, tuple[str, str]] = Field(default_factory=dict)
    fingerprints: set[str] = Field(default_factory=set)
    approvals: list[Approval] = Field(default_factory=list)
    used_approvals: set[str] = Field(default_factory=set)
    asks: int = 0
    source_asks: dict[str, int] = Field(default_factory=dict)
    touched: set[str] = Field(default_factory=set)
    pending: dict[str, Pending] = Field(default_factory=dict)
    parked: list[Pending] = Field(default_factory=list)
    changed: set[str] = Field(default_factory=set)
    faults: set[str] = Field(default_factory=set)
    sent: list[Sent] = Field(default_factory=list)
    paused: bool = False
    last_receipt: str | None = None
    receipts: list[Receipt] = Field(default_factory=list, exclude=True)

    def context(self, agent: str) -> Label:
        return self.contexts.get(agent, CLEAN)
