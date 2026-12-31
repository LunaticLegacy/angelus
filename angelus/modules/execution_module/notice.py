"""Durable runtime notices shared by every execution participant."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


RUNTIME_WARNING_EVENT = "runtime:warning"


class RuntimeSeverity(StrEnum):
    """User-visible severity carried by a runtime notice."""

    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True)
class RuntimeNotice:
    """One structured, non-terminal notice persisted in an attempt journal.

    Attributes:
        severity: User-visible severity of the notice.
        code: Stable machine-readable reason owned by the emitting subsystem.
        source: Subsystem that produced the notice, such as ``mcp`` or ``plugin``.
        message: Human-readable detail for the warning card and Trace.
        agent: Agent associated with the notice, when one exists.
        details: Small structured fields used by localized titles and Trace.
    """

    severity: RuntimeSeverity
    code: str
    source: str
    message: str
    agent: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.severity, RuntimeSeverity):
            raise ValueError("runtime notice severity must be RuntimeSeverity")
        if not isinstance(self.code, str) or not self.code.strip():
            raise ValueError("runtime notice code must be a nonempty string")
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("runtime notice source must be a nonempty string")
        if not isinstance(self.message, str):
            raise ValueError("runtime notice message must be a string")
        if not isinstance(self.agent, str):
            raise ValueError("runtime notice agent must be a string")
        if not isinstance(self.details, dict):
            raise ValueError("runtime notice details must be an object")

    def as_data(self) -> dict[str, Any]:
        """Return the durable event payload for this notice."""
        return {
            "severity": self.severity.value,
            "code": self.code,
            "source": self.source,
            "message": self.message,
            "details": dict(self.details),
        }
