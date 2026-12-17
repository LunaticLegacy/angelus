"""Durable Project and navigation-pin records owned by the workspace catalog.

A project is the organizational and Angelus-data access boundary for sessions.
It is deliberately distinct from ``Workspace.project_path`` (the user's working
directory): identical paths never imply the same project.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Literal

PROJECT_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
DEFAULT_PROJECT_ID = "personal"
DEFAULT_PROJECT_NAME = "个人"
PIN_TARGET_TYPES = ("project", "session")


def validate_project_id(project_id: object) -> str:
    """Validate and return one filesystem-safe stable Project identity.

    Args:
        project_id: Candidate identifier from a request or catalog record.

    Returns:
        The unchanged validated identifier.

    Raises:
        ValueError: If the identifier is blank, too long, or unsafe for a
        single directory-name component.
    """
    if not isinstance(project_id, str) or not PROJECT_ID_PATTERN.fullmatch(project_id):
        raise ValueError(
            "project_id must use1-64 letters, numbers, underscores, or hyphens"
            " and cannot start with punctuation"
        )
    return project_id


def validate_project_name(name: object) -> str:
    """Normalize and validate a project display name.

    Args:
        name: User-supplied project name.

    Returns:
        Trimmed display name between one and200 characters.

    Raises:
        ValueError: If the normalized name is empty or too long.
    """
    normalized = str(name or "").strip()
    if not normalized or len(normalized) >200:
        raise ValueError("name must contain1 to200 characters")
    return normalized


def project_state_path(state_root: Path, project_id: str) -> Path:
    """Resolve the Angelus-owned directory for one project's notes/policy.

    Args:
        state_root: Application-owned durable state root.
        project_id: Stable project identifier.

    Returns:
        ``<state_root>/projects/<project_id>`` with the identifier validated.
    """
    return Path(state_root) / "projects" / validate_project_id(project_id)


@dataclass(frozen=True)
class Project:
    """One durable project group and its Agent-data access settings.

    Attributes:
        project_id: Stable identity, independent from display name and paths.
        name: User-facing project name.
        created_at: Creation time in seconds since the epoch.
        updated_at: Last metadata update time.
        archived_at: Archive timestamp; archived projects accept no new sessions.
        global_notes_read: Explicit Agent read authorization for Global notes.
        global_notes_write: Explicit Agent write authorization for Global notes.
    """

    project_id: str
    name: str
    created_at: float =0.0
    updated_at: float =0.0
    archived_at: float | None = None
    global_notes_read: bool = False
    global_notes_write: bool = False


@dataclass(frozen=True)
class NavigationPin:
    """One persisted navigation shortcut to an existing project or session.

    A pin is only a reference and ordering; it copies no content, changes no
    ownership and grants no permission. It is independent from NoteStore pins.

    Attributes:
        target_type: ``"project"`` or ``"session"``.
        target_id: Identifier of the pinned target.
        position: Dense zero-based ordering value across the pin list.
        pinned_at: Creation time in seconds since the epoch.
    """

    target_type: Literal["project", "session"]
    target_id: str
    position: int
    pinned_at: float


class ProjectError(ValueError):
    """Safe rejection of an invalid project or ownership operation."""


class ProjectConflictError(RuntimeError):
    """Rejection of an operation conflicting with current state or locks."""


class ProjectAccessError(PermissionError):
    """Rejection of a cross-project resource access attempt."""
