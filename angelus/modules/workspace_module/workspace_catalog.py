"""Atomic registry for Angelus workspace, project and navigation metadata."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
import threading
import time
from uuid import uuid4

from ..settings_module.json_schema import decode_record, encode_record
from ..settings_module.json_store import JsonSchemaError
from .project import (
    DEFAULT_PROJECT_ID,
    DEFAULT_PROJECT_NAME,
    NavigationPin,
    PIN_TARGET_TYPES,
    Project,
    ProjectConflictError,
    ProjectError,
    validate_project_id,
    validate_project_name,
)
from .workspace import Workspace

CATALOG_SCHEMA_VERSION =2


@dataclass(frozen=True)
class WorkspaceCatalogDocument:
    """The complete durable ``workspaces.json`` document."""

    workspaces: tuple[Workspace, ...]
    projects: tuple[Project, ...] = ()
    navigation_pins: tuple[NavigationPin, ...] = ()
    schema_version: int = CATALOG_SCHEMA_VERSION
    legacy_workspace_imported: bool = False


class WorkspaceCatalog:
    """Persist project, session ownership and navigation metadata atomically."""

    def __init__(self, path: Path) -> None:
        """Create a catalog backed by one JSON file at ``path``."""
        self.path = path
        self._lock = threading.RLock()

    def list(self) -> tuple[Workspace, ...]:
        """Return workspaces by most recent activity, then stable identity."""
        with self._lock:
            records, _, _ = self._index(self._read_document())
        return tuple(sorted(records.values(), key=lambda item: (-(item.last_activity_at or item.updated_at or item.created_at), item.name, item.session_id)))

    def get(self, session_id: str) -> Workspace:
        """Return one workspace or raise ``KeyError`` when it is unknown."""
        with self._lock:
            records, _, _ = self._index(self._read_document())
            return records[session_id]

    def add(self, workspace: Workspace) -> None:
        """Record a new workspace, refusing to overwrite another session."""
        with self._lock:
            document = self._read_document()
            records, projects, pins = self._index(document)
            if workspace.session_id in records:
                raise ValueError(f"Workspace already exists: {workspace.session_id}")
            self._require_project_reference(workspace.project_id, projects)
            records[workspace.session_id] = workspace
            self._save(records, projects, pins, document.legacy_workspace_imported)

    def add_session(self, workspace: Workspace, *, default_project: bool = False, now: float | None = None) -> Workspace:
        """Atomically add one Session and its single project ownership.

        When ``workspace.project_id`` is absent and ``default_project`` is true,
        the durable default project is created in the same catalog commit.
        """
        with self._lock:
            document = self._read_document()
            records, projects, pins = self._index(document)
            if workspace.session_id in records:
                raise ValueError(f"Workspace already exists: {workspace.session_id}")
            current = workspace
            if current.project_id is None and default_project:
                stamp = time.time() if now is None else float(now)
                project = projects.get(DEFAULT_PROJECT_ID)
                if project is None:
                    project = Project(DEFAULT_PROJECT_ID, DEFAULT_PROJECT_NAME, stamp, stamp)
                    projects[project.project_id] = project
                if project.archived_at is not None:
                    raise ProjectError("default project is archived")
                current = replace(current, project_id=project.project_id)
            self._require_active_project(projects, current.project_id)
            records[current.session_id] = current
            self._save(records, projects, pins, document.legacy_workspace_imported)
            return current

    def replace(self, workspace: Workspace) -> None:
        """Replace one existing workspace binding without changing its identity.

        Args:
            workspace: Updated durable workspace record with the same Session ID.

        Returns:
            ``None`` after atomically committing the replacement.

        Raises:
            KeyError: If no current workspace has the supplied Session ID.
        """
        with self._lock:
            document = self._read_document()
            records, projects, pins = self._index(document)
            if workspace.session_id not in records:
                raise KeyError(workspace.session_id)
            self._require_project_reference(workspace.project_id, projects)
            records[workspace.session_id] = workspace
            self._save(records, projects, pins, document.legacy_workspace_imported)

    def remove(self, session_id: str) -> Workspace:
        """Remove one durable workspace identity and any session pin atomically."""
        with self._lock:
            document = self._read_document()
            records, projects, pins = self._index(document)
            workspace = records.pop(session_id)
            remaining = tuple(
                replace(pin, position=index)
                for index, pin in enumerate(
                    pin for pin in pins
                    if not (pin.target_type == "session" and pin.target_id == session_id)
                )
            )
            self._save(records, projects, remaining, document.legacy_workspace_imported)
            return workspace

    def rename(self, session_id: str, name: str) -> Workspace:
        """Rename one workspace display name without changing its identity.

        Args:
            session_id: Stable Session identity to rename.
            name: New display name, trimmed to one through200 characters.

        Returns:
            The updated workspace record after the atomic write.

        Raises:
            KeyError: If no current workspace has the supplied Session ID.
            ValueError: If the normalized name is empty or too long.
        """
        normalized = name.strip()
        if not normalized or len(normalized) >200:
            raise ValueError("name must contain1 to200 characters")
        with self._lock:
            document = self._read_document()
            records, projects, pins = self._index(document)
            workspace = records[session_id]
            updated = replace(workspace, name=normalized)
            records[session_id] = updated
            self._save(records, projects, pins, document.legacy_workspace_imported)
            return updated

    def move_session(self, session_id: str, project_id: str | None) -> Workspace:
        """Atomically change one Session's project ownership.

        ``project_id=None`` moves the Session to the explicit unassigned state.
        A non-null target must name an existing, non-archived Project. Running
        state checks and project-note pin pruning belong to the application
        service; this method owns target validation and the atomic commit.
        """
        with self._lock:
            document = self._read_document()
            records, projects, pins = self._index(document)
            workspace = records[session_id]
            if project_id is not None:
                self._require_active_project(projects, project_id)
            updated = replace(workspace, project_id=project_id, updated_at=time.time())
            records[session_id] = updated
            self._save(records, projects, pins, document.legacy_workspace_imported)
            return updated

    def require_active_project(self, project_id: str) -> Project:
        """Return one existing, non-archived Project or raise ``ProjectError``."""
        with self._lock:
            _, projects, _ = self._index(self._read_document())
            return self._require_active_project(projects, project_id)

    def list_projects(self, *, include_archived: bool = True) -> tuple[Project, ...]:
        """Return project records in deterministic order, active projects first."""
        with self._lock:
            _, projects, _ = self._index(self._read_document())
        values = [
            project for project in projects.values()
            if include_archived or project.archived_at is None
        ]
        return tuple(sorted(values, key=lambda item: (item.archived_at is not None, item.created_at, item.name, item.project_id)))

    def get_project(self, project_id: str) -> Project:
        """Return one project or raise ``KeyError`` when it is unknown."""
        with self._lock:
            _, projects, _ = self._index(self._read_document())
            return projects[project_id]

    def create_project(self, name: str, project_id: str | None = None, *, now: float | None = None) -> Project:
        """Create one durable project with an optional caller-selected ID."""
        normalized = validate_project_name(name)
        with self._lock:
            document = self._read_document()
            records, projects, pins = self._index(document)
            if project_id is None:
                project_id = f"project_{uuid4().hex[:12]}"
                while project_id in projects:
                    project_id = f"project_{uuid4().hex[:12]}"
            else:
                validate_project_id(project_id)
            if project_id in projects:
                raise ProjectConflictError("project already exists")
            stamp = time.time() if now is None else float(now)
            project = Project(project_id, normalized, stamp, stamp)
            projects[project_id] = project
            self._save(records, projects, pins, document.legacy_workspace_imported)
            return project

    def rename_project(self, project_id: str, name: str, *, now: float | None = None) -> Project:
        """Rename one existing project without changing its identity."""
        normalized = validate_project_name(name)
        with self._lock:
            document = self._read_document()
            records, projects, pins = self._index(document)
            project = projects[project_id]
            stamp = time.time() if now is None else float(now)
            updated = replace(project, name=normalized, updated_at=stamp)
            projects[project_id] = updated
            self._save(records, projects, pins, document.legacy_workspace_imported)
            return updated

    def archive_project(self, project_id: str, *, now: float | None = None) -> Project:
        """Archive one project; the default project can never be archived."""
        if project_id == DEFAULT_PROJECT_ID:
            raise ProjectError("default project cannot be archived")
        with self._lock:
            document = self._read_document()
            records, projects, pins = self._index(document)
            project = projects[project_id]
            if project.archived_at is not None:
                return project
            stamp = time.time() if now is None else float(now)
            updated = replace(project, archived_at=stamp, updated_at=stamp)
            projects[project_id] = updated
            self._save(records, projects, pins, document.legacy_workspace_imported)
            return updated

    def unarchive_project(self, project_id: str, *, now: float | None = None) -> Project:
        """Restore one archived project to active use."""
        with self._lock:
            document = self._read_document()
            records, projects, pins = self._index(document)
            project = projects[project_id]
            if project.archived_at is None:
                return project
            stamp = time.time() if now is None else float(now)
            updated = replace(project, archived_at=None, updated_at=stamp)
            projects[project_id] = updated
            self._save(records, projects, pins, document.legacy_workspace_imported)
            return updated

    def delete_project(self, project_id: str) -> Project:
        """Delete an empty non-default project and its navigation pin atomically."""
        if project_id == DEFAULT_PROJECT_ID:
            raise ProjectError("default project cannot be deleted")
        with self._lock:
            document = self._read_document()
            records, projects, pins = self._index(document)
            project = projects.get(project_id)
            if project is None:
                raise KeyError(project_id)
            if any(workspace.project_id == project_id for workspace in records.values()):
                raise ProjectConflictError("project is not empty")
            del projects[project_id]
            remaining = tuple(
                replace(pin, position=index)
                for index, pin in enumerate(
                    pin for pin in pins
                    if not (pin.target_type == "project" and pin.target_id == project_id)
                )
            )
            self._save(records, projects, remaining, document.legacy_workspace_imported)
            return project

    def set_project_global_notes(self, project_id: str, *, read: bool | None = None, write: bool | None = None, now: float | None = None) -> Project:
        """Update explicit Agent Global-note read/write authorization for a project."""
        if read is not None and type(read) is not bool:
            raise ProjectError("global_notes_read must be a boolean")
        if write is not None and type(write) is not bool:
            raise ProjectError("global_notes_write must be a boolean")
        with self._lock:
            document = self._read_document()
            records, projects, pins = self._index(document)
            project = projects[project_id]
            stamp = time.time() if now is None else float(now)
            updated = replace(
                project,
                global_notes_read=project.global_notes_read if read is None else read,
                global_notes_write=project.global_notes_write if write is None else write,
                updated_at=stamp,
            )
            projects[project_id] = updated
            self._save(records, projects, pins, document.legacy_workspace_imported)
            return updated

    def list_pins(self) -> tuple[NavigationPin, ...]:
        """Return persisted navigation pins in ascending order."""
        with self._lock:
            _, _, pins = self._index(self._read_document())
        return pins

    def set_pin(self, target_type: str, target_id: str, pinned: bool, *, now: float | None = None) -> tuple[NavigationPin, ...]:
        """Pin or unpin one existing project/session idempotently."""
        if target_type not in PIN_TARGET_TYPES:
            raise ProjectError("invalid pin target type")
        if type(pinned) is not bool:
            raise ProjectError("pinned must be a boolean")
        with self._lock:
            document = self._read_document()
            records, projects, pins = self._index(document)
            if target_type == "project":
                if target_id not in projects:
                    raise KeyError(target_id)
            elif target_id not in records:
                raise KeyError(target_id)
            key = (target_type, target_id)
            present = any((pin.target_type, pin.target_id) == key for pin in pins)
            if pinned == present:
                return pins
            if pinned:
                stamp = time.time() if now is None else float(now)
                updated = (*pins, NavigationPin(target_type, target_id, len(pins), stamp))
            else:
                updated = tuple(
                    replace(pin, position=index)
                    for index, pin in enumerate(
                        pin for pin in pins
                        if (pin.target_type, pin.target_id) != key
                    )
                )
            self._save(records, projects, updated, document.legacy_workspace_imported)
            return updated

    def reorder_pins(self, items: tuple[tuple[str, str], ...]) -> tuple[NavigationPin, ...]:
        """Atomically reorder the existing pin set; items must be a permutation."""
        with self._lock:
            document = self._read_document()
            records, projects, pins = self._index(document)
            current = {(pin.target_type, pin.target_id): pin for pin in pins}
            if len(items) != len(current) or len(set(items)) != len(items):
                raise ProjectError("pin order must list every current pin exactly once")
            if any(item not in current for item in items):
                raise ProjectError("pin order contains an unknown pin")
            updated = tuple(
            replace(current[item], position=index)
            for index, item in enumerate(items)
            )
            self._save(records, projects, updated, document.legacy_workspace_imported)
            return updated

    def import_legacy_sessions(self, path: Path, state_root: Path) -> tuple[Workspace, ...]:
        """Import old ``workspace/sessions.json`` identities once, without copying data.

        The former backend kept its session index outside the new state root.
        This migration runs once. Thereafter this catalog is the only
        authority, so a deleted Session cannot be resurrected by the old
        index on a later application startup.
        A missing or stale legacy project path becomes ``None``: the Session
        remains selectable but is deliberately not granted an arbitrary host
        directory as its project workspace.
        """
        if not path.is_file():
            return ()
        try:
            entries = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read legacy workspace index: {path}") from exc
        if not isinstance(entries, list):
            raise ValueError(f"invalid legacy workspace index: {path}")
        with self._lock:
            document = self._read_document()
            if document.legacy_workspace_imported:
                return ()
            records, projects, pins = self._index(document)
            imported: list[Workspace] = []
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                session_id = str(entry.get("id") or "").strip()
                if not session_id or session_id in records or "/" in session_id or "\\" in session_id:
                    continue
                name = str(entry.get("name") or session_id).strip() or session_id
                raw_project = entry.get("project_path")
                project_path = Path(str(raw_project)).expanduser().resolve() if raw_project else None
                if project_path is not None and not project_path.is_dir():
                    project_path = None
                workspace = Workspace(
                    session_id=session_id,
                    name=name,
                    project_path=project_path,
                    state_path=state_root / session_id,
                )
                records[session_id] = workspace
                imported.append(workspace)
            self._save(records, projects, pins, True)
            return tuple(imported)

    def remove_legacy_session(self, path: Path, session_id: str) -> None:
        """Remove one legacy index entry after its confirmed session deletion."""
        if not path.is_file():
            return
        try:
            entries = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot update legacy workspace index: {path}") from exc
        if not isinstance(entries, list):
            raise ValueError(f"invalid legacy workspace index: {path}")
        retained = [
            entry for entry in entries
            if not (isinstance(entry, dict) and str(entry.get("id") or "") == session_id)
        ]
        if len(retained) == len(entries):
            return
        self._write_legacy_index(path, retained)

    def _read_document(self) -> WorkspaceCatalogDocument:
        """Read and strictly decode the catalog envelope; v1 is read-only compatible."""
        if not self.path.exists():
            return WorkspaceCatalogDocument(workspaces=())
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read workspace catalog: {self.path}") from exc
        if not isinstance(raw, dict):
            raise ValueError(f"Invalid workspace catalog: {self.path}")
        raw.setdefault("legacy_workspace_imported", False)
        raw.setdefault("projects", [])
        raw.setdefault("navigation_pins", [])
        version = raw.get("schema_version",1)
        if version not in (1, CATALOG_SCHEMA_VERSION):
            raise ValueError(f"Unsupported workspace catalog: {self.path}")
        raw["schema_version"] = version
        raw_workspaces = raw.get("workspaces", [])
        if isinstance(raw_workspaces, list):
            migrated_workspaces: list[object] = []
            for item in raw_workspaces:
                if isinstance(item, dict):
                    migrated = dict(item)
                    created_at = float(migrated.get("created_at",0.0) or 0.0)
                    updated_at = float(migrated.get("updated_at", created_at) or created_at)
                    migrated.setdefault("created_at", created_at)
                    migrated.setdefault("updated_at", updated_at)
                    migrated.setdefault("last_activity_at", updated_at or created_at or None)
                    migrated.setdefault("project_id", None)
                    migrated_workspaces.append(migrated)
                else:
                    migrated_workspaces.append(item)
            raw["workspaces"] = migrated_workspaces
        try:
            document = decode_record(WorkspaceCatalogDocument, raw, "workspace catalog")
        except JsonSchemaError as exc:
            raise ValueError(f"Invalid workspace catalog: {self.path}") from exc
        if document.schema_version not in (1, CATALOG_SCHEMA_VERSION):
            raise ValueError(f"Unsupported workspace catalog: {self.path}")
        return document

    def _index(self, document: WorkspaceCatalogDocument) -> tuple[dict[str, Workspace], dict[str, Project], tuple[NavigationPin, ...]]:
        """Validate document invariants and index records by stable identity."""
        records: dict[str, Workspace] = {}
        for workspace in document.workspaces:
            if workspace.session_id in records:
                raise ValueError(f"Duplicate workspace: {workspace.session_id}")
            records[workspace.session_id] = workspace
        projects: dict[str, Project] = {}
        for project in document.projects:
            if project.project_id in projects:
                raise ValueError(f"Duplicate project: {project.project_id}")
            projects[project.project_id] = project
        for workspace in document.workspaces:
            if workspace.project_id is not None and workspace.project_id not in projects:
                raise ValueError(f"Workspace references unknown project: {workspace.project_id}")
        ordered = sorted(document.navigation_pins, key=lambda item: item.position)
        if [pin.position for pin in ordered] != list(range(len(ordered))):
            raise ValueError("Navigation pins must have dense positions")
        seen: set[tuple[str, str]] = set()
        for pin in ordered:
            key = (pin.target_type, pin.target_id)
            if pin.target_type not in PIN_TARGET_TYPES:
                raise ValueError(f"Invalid navigation pin target type: {pin.target_type}")
            if key in seen:
                raise ValueError(f"Duplicate navigation pin: {key}")
            seen.add(key)
            if pin.target_type == "project" and pin.target_id not in projects:
                raise ValueError(f"Navigation pin references unknown project: {pin.target_id}")
            if pin.target_type == "session" and pin.target_id not in records:
                raise ValueError(f"Navigation pin references unknown session: {pin.target_id}")
        return records, projects, tuple(ordered)

    @staticmethod
    def _require_project_reference(project_id: str | None, projects: dict[str, Project]) -> None:
        """Reject a non-null ownership pointing at an unknown project."""
        if project_id is not None and project_id not in projects:
            raise ProjectError("project does not exist")

    @staticmethod
    def _require_active_project(projects: dict[str, Project], project_id: str) -> Project:
        """Return one existing, non-archived Project or raise ``ProjectError``."""
        project = projects.get(project_id)
        if project is None:
            raise ProjectError("project does not exist")
        if project.archived_at is not None:
            raise ProjectError("project is archived")
        return project

    def _save(
        self,
        records: dict[str, Workspace],
        projects: dict[str, Project],
        pins: tuple[NavigationPin, ...],
        legacy_workspace_imported: bool,
    ) -> None:
        """Atomically replace the catalog after flushing file and parent directory."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = encode_record(
            WorkspaceCatalogDocument(
                workspaces=tuple(records.values()),
                projects=tuple(projects.values()),
                navigation_pins=tuple(sorted(pins, key=lambda item: item.position)),
                schema_version=CATALOG_SCHEMA_VERSION,
                legacy_workspace_imported=legacy_workspace_imported,
            )
        )
        descriptor, temporary = tempfile.mkstemp(prefix=f".{self.path.name}.", dir=self.path.parent)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as file:
                json.dump(payload, file, ensure_ascii=False, indent=2, sort_keys=True)
                file.write("\n")
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, self.path)
            if os.name == "posix":
                directory = os.open(self.path.parent, os.O_RDONLY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
        except BaseException:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
            raise

    def _write_legacy_index(self, path: Path, entries: list[object]) -> None:
        """Atomically replace the old list-shaped index during explicit deletion."""
        descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as file:
                json.dump(entries, file, ensure_ascii=False, indent=2)
                file.write("\n")
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, path)
            if os.name == "posix":
                directory = os.open(path.parent, os.O_RDONLY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
        except BaseException:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
            raise
