"""The seven objects of section 2.3 and their three supporting records. No I/O.

Charter, Label, Grant, Action, Approval, Receipt, Stop; Permit, Manifest, CheckResult.
All models refuse unknown fields. Money is a decimal string, never a float.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from handfast.core.canonical import action_digest, effect_fingerprint
from handfast.core.labels import IntegrityName, Label
from handfast.core.limits import Limit
from handfast.core.values import check_value, parse_quantity

EffectClass = Literal["R0", "R1", "R2", "R3"]
Verdict = Literal["allow", "ask", "hold", "deny"]
VERDICTS: tuple[Verdict, ...] = ("allow", "ask", "hold", "deny")
Role = Literal["control", "content"]
CheckState = Literal["proven", "failed", "unobserved"]
Mark = Literal["stated", "asked", "defaulted"]
WriterLevel = Literal["in_process", "gateway", "service"]
SignerLevel = Literal["device", "login", "operator", "none"]
Mode = Literal["shadow", "advisory", "enforced", "federated"]

DEFAULT_MAX_CALLS = 10
DEFAULT_MAX_ASKS = 5
DEFAULT_MAX_ASKS_PER_SOURCE = 2
APPROVAL_TTL = 600
HOLD_TTL = 24 * 3600
LEASE = 300
STATUS_AGE = {"R0": 300, "R1": 300, "R2": 30, "R3": 0}
GATE_TIMEOUT = 2.0
CLOCK_ALLOWANCE = 60
MAX_CHAIN = 8


def strictest(verdicts: list[Verdict]) -> Verdict:
    """deny > hold > ask > allow."""
    return max(verdicts, key=VERDICTS.index, default="allow")


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def _values(v: Any) -> Any:
    check_value(v)
    return v


class Permit(_Model):
    """One line of a charter or grant."""

    tool: str
    args: dict[str, Limit] = Field(default_factory=dict)
    rows: tuple[dict[str, Any], ...] | None = None
    fill: dict[str, IntegrityName] = Field(default_factory=dict)
    max_calls: int | None = Field(default=None, ge=0)
    sum_max: dict[str, str] = Field(default_factory=dict)
    draws: dict[str, str] = Field(default_factory=dict)
    checks: tuple[str, ...] = ()
    unattended: bool = False
    tainted_values: tuple[Any, ...] = ()
    marks: dict[str, Mark] = Field(default_factory=dict)

    @field_validator("args", mode="before")
    @classmethod
    def _args(cls, v: Any) -> Any:
        return {k: Limit.from_wire(x) for k, x in v.items()} if isinstance(v, dict) else v

    @field_validator("rows", "tainted_values", mode="before")
    @classmethod
    def _rows(cls, v: Any) -> Any:
        if v is None:
            return None
        check_value(v)
        return tuple(v)

    @field_validator("checks", mode="before")
    @classmethod
    def _checks(cls, v: Any) -> Any:
        return tuple(v) if isinstance(v, list | set) else v

    @field_validator("sum_max", mode="before")
    @classmethod
    def _sums(cls, v: Any) -> Any:
        out = {}
        for k, x in (v or {}).items():
            if isinstance(x, float) or parse_quantity(x) is None:
                raise ValueError(f"sum_max for {k!r} must be a decimal string")
            out[k] = str(x)
        return out

    @property
    def calls(self) -> int:
        return DEFAULT_MAX_CALLS if self.max_calls is None else self.max_calls

    def to_wire(self) -> dict[str, Any]:
        d = self.model_dump(exclude_defaults=True)
        d["tool"] = self.tool
        d["args"] = {k: v.to_wire() for k, v in self.args.items()}
        for k in ("rows", "checks", "tainted_values"):
            if k in d:
                d[k] = list(d[k])
        return d


class Charter(_Model):
    """What the person agreed to."""

    task_id: str
    version: int = 1
    goal: str = ""
    permits: tuple[Permit, ...] = ()
    prohibit: tuple[str, ...] = ()
    prohibit_under: tuple[str, ...] = ()
    budgets: dict[str, str] = Field(default_factory=dict)
    exclusive: tuple[tuple[str, ...], ...] = ()
    approvers: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    stoppers: tuple[str, ...] = ()
    subjects: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    steps: tuple[str, ...] = ()
    flows: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    max_asks: int = DEFAULT_MAX_ASKS
    max_asks_per_source: int | None = DEFAULT_MAX_ASKS_PER_SOURCE
    expires_at: int | None = None
    holder: str = "root"
    audience: str = "self"
    terms: str | None = None
    signature: str = ""
    signed_by: str = ""
    signer_level: SignerLevel = "none"

    def signing_body(self) -> dict[str, Any]:
        d = self.to_wire()
        d.pop("signature", None)
        return d

    @field_validator("budgets", mode="before")
    @classmethod
    def _budgets(cls, v: Any) -> Any:
        for k, x in (v or {}).items():
            if isinstance(x, float) or parse_quantity(x) is None:
                raise ValueError(f"budget {k!r} must be a decimal string with a currency")
        return {k: str(x) for k, x in (v or {}).items()}

    def to_wire(self) -> dict[str, Any]:
        d = self.model_dump(mode="json", exclude={"permits"})
        d["permits"] = [p.to_wire() for p in self.permits]
        return d


class EffectWhen(_Model):
    arg: str
    under: tuple[str, ...] = ()
    in_: tuple[Any, ...] = Field(default=(), alias="in")
    class_: EffectClass = Field(alias="class")

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)


class Manifest(_Model):
    """The operator's facts about one tool (section 2.4). Unknown means strictest."""

    tool: str
    server_key: str = ""
    description: str = ""
    input_schema: dict[str, Any] = Field(default_factory=dict)
    args: dict[str, Role] = Field(default_factory=dict)
    class_: EffectClass = Field(default="R3", alias="class")
    effect_when: tuple[EffectWhen, ...] = ()
    egress: bool = True
    destination: str | None = None
    refs: tuple[str, ...] = ()
    undo: str | None = None
    undo_until: int | None = None
    output_labels: dict[str, IntegrityName] = Field(default_factory=dict)
    output_readers: tuple[str, ...] | Literal["public"] | None = None
    checks: tuple[str, ...] = ()
    opaque: bool = False
    sandboxed: bool = False
    public: bool = False
    defaults: dict[str, Any] = Field(default_factory=dict)
    units: dict[str, str] = Field(default_factory=dict)
    redact: tuple[str, ...] = ()

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    def role(self, arg: str) -> Role:
        return self.args.get(arg, "control")

    def pin_body(self) -> dict[str, Any]:
        return self.model_dump(mode="json", by_alias=True)


class CheckResult(_Model):
    """proven, failed or unobserved, and who says so."""

    check: str
    state: CheckState = "unobserved"
    runner: str = ""
    kind: Literal["code", "model", "human"] = "code"
    version: str = ""
    at: float | None = None
    claim: bool = False


class GrantLink(_Model):
    """One link of a chain: a narrowed copy of the permits for one key and one audience."""

    id: str
    task: str = ""
    parent: str | None = None
    parent_hash: str | None = None
    holder: str = "root"
    audience: str = "self"
    permits: tuple[Permit, ...] = ()
    budgets: dict[str, str] = Field(default_factory=dict)
    expires_at: float | None = None
    lease: int = LEASE
    epoch: int = 0
    clean: bool = True
    """Narrowed before anything untrusted was read."""


class Action(_Model):
    """A tool call with exact values and the origin of each value."""

    task: str
    action_id: str
    step_key: str
    tool: str
    server_key: str = ""
    tool_pin: str = ""
    args: dict[str, Any] = Field(default_factory=dict)
    filled: tuple[str, ...] = ()
    destination: str | None = None
    class_: EffectClass = Field(default="R3", alias="class")
    pins: dict[str, str] = Field(default_factory=dict)
    origins: dict[str, Label] = Field(default_factory=dict)
    holder: str = "root"

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _check(self) -> Action:
        check_value(self.args)
        return self

    def digest_fields(self) -> dict[str, Any]:
        return {
            "task": self.task,
            "action_id": self.action_id,
            "step_key": self.step_key,
            "tool": self.tool,
            "server_key": self.server_key,
            "tool_pin": self.tool_pin,
            "args": self.args,
            "filled": list(self.filled),
            "destination": self.destination,
            "class": self.class_,
            "pins": self.pins,
        }

    @property
    def digest(self) -> str:
        return action_digest(self.digest_fields())

    @property
    def fingerprint(self) -> str:
        return effect_fingerprint(self.digest_fields(), self.holder)


class Approval(_Model):
    """One action ID and digest, the reasons it clears, who approved, expiry, one use."""

    id: str
    task: str
    action_id: str
    step_key: str
    digest: str
    clears: tuple[str, ...]
    display_hash: str = ""
    approver: str
    signer_level: SignerLevel = "none"
    expires_at: float
    exception: bool = False
    signature: str = ""  # the approver's token, kept so the evidence can be checked later


class Reason(_Model):
    rule: str
    verdict: Verdict
    text: str = ""
    parked: bool = False
    origin: str = ""
    remedy: str = ""


class Receipt(_Model):
    """Verdict, reasons, each check, the outcome, and who wrote it."""

    id: str
    task: str
    action_id: str
    step_key: str
    digest: str
    tool: str
    verdict: Verdict
    parked: bool = False
    reasons: tuple[Reason, ...] = ()
    permit: tuple[str, ...] = ()
    checks: tuple[CheckResult, ...] = ()
    unchecked: tuple[str, ...] = ()
    outcome: Literal["none", "intent", "done", "failed", "unknown", "pending"] = "none"
    writer: WriterLevel = "in_process"
    mode: Mode = "advisory"
    class_: EffectClass = Field(default="R3", alias="class")
    at: float = 0.0
    prev: str | None = None

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)


class Stop(_Model):
    """A task or branch, a new epoch, and who asked."""

    task: str
    grant: str | None = None
    epoch: int
    by: str
    at: float = 0.0


class OpenItem(_Model):
    where: str
    why: str
    undo: str | None = None


class ClosureReport(_Model):
    task: str
    state: Literal["CLOSED", "OPEN"]
    epoch: int
    open: tuple[OpenItem, ...] = ()
    attested: tuple[str, ...] = ()
    bound_seconds: int = 0
