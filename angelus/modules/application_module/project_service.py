"""Application use cases for project groups, session ownership and pins."""

from __future__ import annotations

from pathlib import Path
import shutil
from typing import TYPE_CHECKING

from ..execution_module import ExecutionState
from ..workspace_module import (
    NavigationPin,
    Project,
    ProjectAccessError,
    ProjectConflictError,
    ProjectError,
    Workspace,
    project_state_path,
)

if TYPE_CHECKING:
    from ...core import AngelusCore

_ACTIVE_EXECUTION_STATES = frozenset({
    ExecutionState.QUEUED,
    ExecutionState.PREPARING,
    ExecutionState.MATERIALIZING_TOOLS,
    ExecutionState.CONNECTING_MCP,
    ExecutionState.MATERIALIZING_SWARM,
    ExecutionState.LOADING_CONTEXT,
    ExecutionState.RUNNING,
    ExecutionState.STOPPING,
    ExecutionState.FORCE_STOPPING,
})


class ProjectAccess:
    """Single server-side resolver for Session ownership, notes and Global grants."""

    def __init__(self, workspaces, state_root: Path | None = None) -> None:
        """Bind the resolver to the authoritative workspace catalog.

        Args:
            workspaces: Catalog owning Project records and Session ownership.
            state_root: Application state root locating Project note folders.
        """
        self._workspaces = workspaces
        self._state_root = Path(state_root) if state_root is not None else None

    def project_of(self, session_id: str) -> str | None:
        """Return the Session's unique project id, or ``None`` when unassigned."""
        return self._workspaces.get(session_id).project_id

    def assert_same_project(self, caller_session_id: str, target_session_id: str) -> str | None:
        """Require both Sessions to share one real project.

        A Session always matches itself. Two different Sessions match only when both
        carry the same non-null ``project_id``; an unassigned Session never matches
        another Session, so legacy data neither leaks nor becomes implicitly shared.
        """
        caller = self.project_of(caller_session_id)
        if caller_session_id == target_session_id:
            return caller
        target = self.project_of(target_session_id)
        if caller is None or target is None or caller != target:
            raise ProjectAccessError("target session is outside the current project")
        return caller

    def require_project(self, session_id: str) -> Project:
        """Resolve the owning Project or reject an unassigned Session."""
        project_id = self.project_of(session_id)
        if project_id is None:
            raise ProjectAccessError("Session is not assigned to a project")
        try:
            return self._workspaces.get_project(project_id)
        except KeyError as exc:
            raise ProjectAccessError("Session project is unavailable") from exc

    def notes_root(self, session_id: str) -> Path | None:
        """Resolve the Project notes directory owned through this Session.

        The caller passes only its Session identity; Project storage always follows
        the catalog's single ownership, so a frontend or model cannot select
        another Project's notes. Returns ``None`` for an unassigned Session or an
        unavailable Project record, which callers treat as scope denial.

        Args:
            session_id: Live Session whose ownership locates Project storage.

        Returns:
            Resolved ``<state_root>/projects/<project_id>`` directory, or ``None``.
        """
        try:
            project_id = self.project_of(session_id)
            if project_id is None or self._state_root is None:
                return None
            self._workspaces.get_project(project_id)
            return project_state_path(self._state_root, project_id)
        except (KeyError, ValueError):
            return None

    def can_read_global(self, session_id: str) -> bool:
        """Return whether Agents in this Session's project may read Global notes."""
        try:
            return bool(self.require_project(session_id).global_notes_read)
        except (ProjectAccessError, KeyError):
            return False

    def can_write_global(self, session_id: str) -> bool:
        """Return whether Agents in this Session's project may write Global notes."""
        try:
            return bool(self.require_project(session_id).global_notes_write)
        except (ProjectAccessError, KeyError):
            return False


class ProjectService:
    """Coordinate project lifecycle, session ownership and navigation pins."""

    def __init__(self, core: "AngelusCore", *, access: ProjectAccess | None = None) -> None:
        """Bind project use cases to the composition root and access resolver."""
        self._core = core
        self.access = access or ProjectAccess(core.workspaces, core.state_root)

    def project_notes_root(self, project_id: str) -> Path:
        """Return the validated Angelus-owned notes directory for one Project.

        Args:
            project_id: Existing Project identity.

        Returns:
            ``<state_root>/projects/<project_id>``, rejecting unsafe identities.

        Raises:
            KeyError: If the Project record does not exist.
        """
        project = self.get_project(project_id)
        return project_state_path(self._core.state_root, project.project_id)

    def list_projects(self, *, include_archived: bool = True) -> tuple[Project, ...]:
        """List project records including archived ones by default."""
        return self._core.workspaces.list_projects(include_archived=include_archived)

    def get_project(self, project_id: str) -> Project:
        """Return one project or raise ``KeyError`` when unknown."""
        return self._core.workspaces.get_project(project_id)

    def create_project(self, name: str, project_id: str | None = None) -> Project:
        """Create one durable project, generating an identity when omitted."""
        return self._core.workspaces.create_project(name, project_id)

    def rename_project(self, project_id: str, name: str) -> Project:
        """Rename one existing project."""
        return self._core.workspaces.rename_project(project_id, name)

    def archive_project(self, project_id: str) -> Project:
        """Archive one project so it accepts no new Sessions."""
        return self._core.workspaces.archive_project(project_id)

    def unarchive_project(self, project_id: str) -> Project:
        """Restore one archived project to active use."""
        return self._core.workspaces.unarchive_project(project_id)

    def set_global_notes_access(self, project_id: str, *, read: bool | None = None, write: bool | None = None) -> Project:
        """Explicitly grant or revoke Agent Global-note read/write access."""
        return self._core.workspaces.set_project_global_notes(project_id, read=read, write=write)

    def delete_project(self, project_id: str, *, confirmation: str | None = None) -> Project:
        """Delete an empty project after confirmation and clean its state dir."""
        if confirmation is not None and confirmation != project_id:
            raise ProjectError("confirmation must equal the project ID")
        project = self._core.workspaces.delete_project(project_id)
        self._remove_project_directory(project_id)
        return project

    def move_session(self, session_id: str, project_id: str | None) -> Workspace:
        """Move one idle Session to an active Project or to the unassigned state.

        ``project_id=None`` removes the Session from its project group; a
        non-null target must exist and not be archived. A same-target request is
        an idempotent no-op. Any real ownership change first clears the Session's
        Project-scope note pins so note ids from the old project cannot resolve
        in the new one. Existing cross-session grants are revalidated at access
        time and therefore stop crossing the new project boundary automatically.

        Args:
        session_id: Existing Session identity.
        project_id: Active Project identity, or ``None`` for unassigned.

        Returns:
        The updated durable Workspace record.

        Raises:
        KeyError: If the Session does not exist.
        ProjectError: If the target Project is unknown or archived.
        ProjectConflictError: If the Session is running.
        """
        workspace = self._core.workspaces.get(session_id)
        if workspace.project_id == project_id:
            return workspace
        if project_id is not None:
            self._core.workspaces.require_active_project(project_id)
        self._ensure_session_idle(session_id)
        self._clear_project_note_pins(workspace)
        updated = self._core.workspaces.move_session(session_id, project_id)
        # Project-scoped tools and context providers are materialized into
        # reusable Agents.  Mark the live Session dirty so the next run rebuilds
        # the coordinator and workers against the new ownership boundary.
        if self._core.sessions.exists(session_id):
            self._core.sessions.get(session_id).runtime_agents_dirty = True
        return updated

    def _ensure_session_idle(self, session_id: str) -> None:
        """Reject cross-project moves while the Session has an active execution."""
        if not self._core.sessions.exists(session_id):
            return
        session = self._core.sessions.get(session_id)
        executor = session.execution
        if executor is None:
            return
        if executor.snapshot().state in _ACTIVE_EXECUTION_STATES:
            raise ProjectConflictError("cannot move a running Session")

    @staticmethod
    def _clear_project_note_pins(workspace: Workspace) -> None:
        """Remove project-scope note body pins before leaving the old project."""
        try:
            from ..note_module.store import NoteStore
        except ImportError:
            return
        NoteStore.clear_scope_pins(workspace.state_path, "project")

    def _remove_project_directory(self, project_id: str) -> None:
        """Best-effort removal of one project's Angelus-owned state directory."""
        root = (Path(self._core.state_root) / "projects").resolve()
        target = project_state_path(self._core.state_root, project_id).resolve()
        if target.parent != root:
            raise ProjectError("invalid project directory")
        if target.exists():
            try:
                shutil.rmtree(target)
            except OSError:
                pass

    def project_for_session(self, session_id: str) -> Project:
        """Return the Session's owning project or reject an unassigned Session."""
        return self.access.require_project(session_id)

    def list_pins(self) -> tuple[NavigationPin, ...]:
        """Return navigation pins in persisted order."""
        return self._core.workspaces.list_pins()

    def set_pin(self, target_type: str, target_id: str, pinned: bool = True) -> tuple[NavigationPin, ...]:
        """Pin or unpin one existing project/session idempotently."""
        return self._core.workspaces.set_pin(target_type, target_id, pinned)

    def reorder_pins(self, items: tuple[tuple[str, str], ...]) -> tuple[NavigationPin, ...]:
        """Persist a permutation-based ordering of all current pins."""
        return self._core.workspaces.reorder_pins(items)
