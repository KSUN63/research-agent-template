"""Typed boundary objects. Parse, don't validate.

Raw input is converted into one of these at the system boundary and the typed object is
passed inward. Downstream code cannot receive a malformed value, so it never has to
defensively re-check one.

Every model forbids unknown fields: silently ignoring an unrecognised key means a typo'd
parameter runs with a default and the results look fine.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

__all__ = [
    "EndpointContract",
    "FrozenConfigError",
    "LedgerRow",
    "Outcome",
    "RunConfig",
    "Strict",
    "ValidationError",
    "load_frozen",
]


class Strict(BaseModel):
    """Base for every boundary object. An unknown field is an error."""

    model_config = ConfigDict(extra="forbid", frozen=True, validate_assignment=True)


class RunConfig(Strict):
    """One unit of work. Add the fields of this project."""

    config_id: str = Field(min_length=1)
    unit_id: str = Field(min_length=1)
    seed: int = Field(ge=0)
    params: dict[str, Any] = Field(default_factory=dict)


class Outcome(Strict):
    """What a unit of work produced: a value, or an abstention with a reason.

    Exactly one of ``value`` and ``reason`` is set. An endpoint that cannot answer returns
    an outcome with a reason and no value, so a caller cannot receive a number that did not
    come from the computation.

    .. note::
       ``components`` holds the quantities that the value was computed from. A threshold
       applied later is then a query over stored rows, and no unit has to run again.
    """

    value: float | None = None
    reason: str | None = None
    components: dict[str, float] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _value_or_reason(self) -> Self:
        if (self.value is None) == (self.reason is None):
            raise ValueError("an outcome holds either a value or a reason, and never both")
        if self.value is not None and not math.isfinite(self.value):
            raise ValueError("value must be finite; abstain with a reason instead")
        if self.reason is not None and not self.reason.strip():
            raise ValueError("reason must not be blank")
        return self


class LedgerRow(Strict):
    """One append-only record. Provenance is required, and a blank value is rejected.

    .. note::
       ``code_version`` and ``frozen_hash`` come from :mod:`.provenance`. Where a value
       cannot be established, the caller writes ``not-verified``. It never writes a blank
       or a value that only looks like a hash.
    """

    row_id: str = Field(min_length=1)
    config_id: str = Field(min_length=1)
    unit_id: str = Field(min_length=1)
    seed: int
    call_index: int = Field(ge=0)
    outcome: Outcome
    cost_seconds: float = Field(ge=0)
    cost_other: dict[str, float] = Field(default_factory=dict)
    code_version: str = Field(min_length=1)
    frozen_hash: str = Field(min_length=1)
    status: Literal["ok", "rejected", "failed"] = "ok"
    recorded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class FrozenConfigError(RuntimeError):
    """A frozen config is unusable. Loading refuses to start, and never coerces a value."""


def _unpinned(node: Any, where: str = "") -> list[str]:
    """Return the key path of every value under *node* that is ``TODO`` or empty."""
    if isinstance(node, dict):
        return [
            path
            for key, value in node.items()
            for path in _unpinned(value, f"{where}.{key}" if where else str(key))
        ]
    if isinstance(node, list):
        return [path for i, value in enumerate(node) for path in _unpinned(value, f"{where}[{i}]")]
    if node is None or (isinstance(node, str) and node.strip().upper().startswith("TODO")):
        return [where]
    return []


def load_frozen(path: Path) -> dict[str, Any]:
    """Load a frozen configuration file.

    Parameters
    ----------
    path
        YAML file that holds the frozen values.

    Returns
    -------
        The parsed mapping.

    Raises
    ------
    FrozenConfigError
        The path is absent or is not a file, the content is not readable YAML, the content
        is not a non-empty mapping, or a value is ``TODO`` or empty.

    .. note::
       Only parsed values are checked. A comment that contains the word ``TODO`` does not
       prevent loading.
    """
    import yaml  # local import: only this path needs it

    if not path.is_file():
        raise FrozenConfigError(f"frozen config is absent or is not a file: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise FrozenConfigError(f"frozen config {path} cannot be read: {exc}") from exc
    if not isinstance(data, dict) or not data:
        raise FrozenConfigError(
            f"frozen config {path} must be a non-empty mapping, got {type(data).__name__}"
        )
    unpinned = _unpinned(data)
    if unpinned:
        raise FrozenConfigError(
            f"frozen config {path} has unpinned values; pin them before running: "
            + ", ".join(unpinned)
        )
    return data


class EndpointContract(Strict):
    """The six-part contract of one endpoint.

    Every part is required. See ``.claude/rules/endpoint-contracts.md`` Rule 1 for what
    each one must carry and why none may be omitted as obvious.

    .. note::
       An unestablished value is the string ``not-verified``. It is never left blank and
       never filled with a plausible default, because a default is indistinguishable from
       a measurement once written down.
    """

    # 1. Identity
    id: str = Field(min_length=1)
    owner_folder: str = Field(min_length=1)
    version: str = Field(min_length=1)

    # 2. Inputs - concrete formats, never categories
    inputs: list[dict[str, Any]] = Field(min_length=1)

    # 3. Outputs - format, units, orientation in words
    output_format: str = Field(min_length=1)
    output_units: str = Field(min_length=1)
    orientation: str = Field(min_length=1)
    one_value_is: str = Field(min_length=1)

    # 4. When to call it, and when not
    use_when: str = Field(min_length=1)
    do_not_use_when: str = Field(min_length=1)

    # 5. Failure and abstention - a fallback is a defect until declared here
    on_failure: Literal["raise", "abstain", "fallback"]
    failure_detail: str = Field(min_length=1)
    fallbacks_declared: list[str] = Field(default_factory=list)

    # 6. How to invoke it
    entrypoint: str = Field(min_length=1)
    environment: str = Field(min_length=1)
    side_channels: list[str] = Field(default_factory=list)
    needs_accelerator: bool | Literal["not-verified"] = "not-verified"
    cost_per_unit: str = "not-verified"
