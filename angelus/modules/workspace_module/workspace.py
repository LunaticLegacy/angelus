"""The durable locations associated with one logical session."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Workspace:
    """Bind one session identity to its user project and Angelus state paths.

    ``project_path`` belongs to the user and is never deleted by this object.
    ``state_path`` is Angelus-owned durable state, containing execution
    journals, checkpoints, and future projections for this session.

    ``project_id`` is the session's single project-group ownership. The
    default ``None`` marks a legacy, explicitly unassigned session; new
    sessions always receive a real project identity. ``project_id`` and
    ``project_path`` are independent: equal paths never imply one group.
    """

    session_id: str
    name: str
    project_path: Path | None
    state_path: Path
    created_at: float =0.0
    updated_at: float =0.0
    last_activity_at: float | None = None
    project_id: str | None = None
