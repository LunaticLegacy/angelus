# workspace_module/ — Session Identity and Project Ownership INDEX

| File | Responsibility |
|---|---|
| `project.py` | Durable `Project`/`NavigationPin` records, validation, state paths and safe domain errors. |
| `workspace.py` | Immutable session metadata record with optional single `project_id` ownership. |
| `workspace_catalog.py` | Atomic catalog CRUD for sessions, projects and pins; v1 read-compatible; one-time legacy import. |

This module does not own live Sessions, Agents or executions. It is the durable
source for which Session identities are selectable after process restart, and the
single authority for project groups, session ownership (`project_id`) and
navigation pins. `project_id` and `project_path` stay independent records.

## Class Map

| Source | Class | Semantics |
|---|---|---|
| `project.py` | `Project` | Durable project group and explicit Agent Global-note read/write grants. |
| `project.py` | `NavigationPin` | Durable reference and dense order for a pinned project or session. |
| `project.py` | `ProjectError` / `ProjectConflictError` / `ProjectAccessError` | Safe rejection, state conflict and cross-project access errors. |
| `workspace.py` | `Workspace` | Session ID, name, user project path, state path and single `project_id`. |
| `workspace_catalog.py` | `WorkspaceCatalog` | Lock-protected atomic catalog for sessions, projects and pins. |
| `workspace_catalog.py` | `WorkspaceCatalogDocument` | Complete durable `workspaces.json` document (schema version2). |

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [project.py](project.py#L21) | `validate_project_id` | `project_id: object` | `str` | Validate and return one filesystem-safe stable Project identity. |
| [project.py](project.py#L42) | `validate_project_name` | `name: object` | `str` | Normalize and validate a project display name. |
| [project.py](project.py#L60) | `project_state_path` | `state_root: Path, project_id: str` | `Path` | Resolve the Angelus-owned directory for one project's notes/policy. |
| [workspace_catalog.py](workspace_catalog.py#L51) | `WorkspaceCatalog.list` | `None` | `tuple[Workspace, ...]` | Return workspaces by most recent activity, then stable identity. |
| [workspace_catalog.py](workspace_catalog.py#L57) | `WorkspaceCatalog.get` | `session_id: str` | `Workspace` | Return one workspace or raise ``KeyError`` when it is unknown. |
| [workspace_catalog.py](workspace_catalog.py#L63) | `WorkspaceCatalog.add` | `workspace: Workspace` | `None` | Record a new workspace, refusing to overwrite another session. |
| [workspace_catalog.py](workspace_catalog.py#L74) | `WorkspaceCatalog.add_session` | `workspace: Workspace, default_project: bool, now: float \| None` | `Workspace` | Atomically add one Session and its single project ownership. |
| [workspace_catalog.py](workspace_catalog.py#L100) | `WorkspaceCatalog.replace` | `workspace: Workspace` | `None` | Replace one existing workspace binding without changing its identity. |
| [workspace_catalog.py](workspace_catalog.py#L121) | `WorkspaceCatalog.remove` | `session_id: str` | `Workspace` | Remove one durable workspace identity and any session pin atomically. |
| [workspace_catalog.py](workspace_catalog.py#L137) | `WorkspaceCatalog.rename` | `session_id: str, name: str` | `Workspace` | Rename one workspace display name without changing its identity. |
| [workspace_catalog.py](workspace_catalog.py#L163) | `WorkspaceCatalog.move_session` | `session_id: str, project_id: str \| None` | `Workspace` | Atomically change one Session's project ownership. |
| [workspace_catalog.py](workspace_catalog.py#L182) | `WorkspaceCatalog.require_active_project` | `project_id: str` | `Project` | Return one existing, non-archived Project or raise ``ProjectError``. |
| [workspace_catalog.py](workspace_catalog.py#L188) | `WorkspaceCatalog.list_projects` | `include_archived: bool` | `tuple[Project, ...]` | Return project records in deterministic order, active projects first. |
| [workspace_catalog.py](workspace_catalog.py#L198) | `WorkspaceCatalog.get_project` | `project_id: str` | `Project` | Return one project or raise ``KeyError`` when it is unknown. |
| [workspace_catalog.py](workspace_catalog.py#L204) | `WorkspaceCatalog.create_project` | `name: str, project_id: str \| None, now: float \| None` | `Project` | Create one durable project with an optional caller-selected ID. |
| [workspace_catalog.py](workspace_catalog.py#L224) | `WorkspaceCatalog.rename_project` | `project_id: str, name: str, now: float \| None` | `Project` | Rename one existing project without changing its identity. |
| [workspace_catalog.py](workspace_catalog.py#L237) | `WorkspaceCatalog.archive_project` | `project_id: str, now: float \| None` | `Project` | Archive one project; the default project can never be archived. |
| [workspace_catalog.py](workspace_catalog.py#L253) | `WorkspaceCatalog.unarchive_project` | `project_id: str, now: float \| None` | `Project` | Restore one archived project to active use. |
| [workspace_catalog.py](workspace_catalog.py#L267) | `WorkspaceCatalog.delete_project` | `project_id: str` | `Project` | Delete an empty non-default project and its navigation pin atomically. |
| [workspace_catalog.py](workspace_catalog.py#L290) | `WorkspaceCatalog.set_project_global_notes` | `project_id: str, read: bool \| None, write: bool \| None, now: float \| None` | `Project` | Update explicit Agent Global-note read/write authorization for a project. |
| [workspace_catalog.py](workspace_catalog.py#L311) | `WorkspaceCatalog.list_pins` | `None` | `tuple[NavigationPin, ...]` | Return persisted navigation pins in ascending order. |
| [workspace_catalog.py](workspace_catalog.py#L317) | `WorkspaceCatalog.set_pin` | `target_type: str, target_id: str, pinned: bool, now: float \| None` | `tuple[NavigationPin, ...]` | Pin or unpin one existing project/session idempotently. |
| [workspace_catalog.py](workspace_catalog.py#L349) | `WorkspaceCatalog.reorder_pins` | `items: tuple[tuple[str, str], ...]` | `tuple[NavigationPin, ...]` | Atomically reorder the existing pin set; items must be a permutation. |
| [workspace_catalog.py](workspace_catalog.py#L366) | `WorkspaceCatalog.import_legacy_sessions` | `path: Path, state_root: Path` | `tuple[Workspace, ...]` | Import old ``workspace/sessions.json`` identities once, without copying data. |
| [workspace_catalog.py](workspace_catalog.py#L413) | `WorkspaceCatalog.remove_legacy_session` | `path: Path, session_id: str` | `None` | Remove one legacy index entry after its confirmed session deletion. |
| [workspace_catalog.py](workspace_catalog.py#L431) | `WorkspaceCatalog._read_document` | `None` | `WorkspaceCatalogDocument` | Read and strictly decode the catalog envelope; v1 is read-only compatible. |
| [workspace_catalog.py](workspace_catalog.py#L472) | `WorkspaceCatalog._index` | `document: WorkspaceCatalogDocument` | `tuple[dict[str, Workspace], dict[str, Project], tuple[NavigationPin, ...]]` | Validate document invariants and index records by stable identity. |
| [workspace_catalog.py](workspace_catalog.py#L505) | `WorkspaceCatalog._require_project_reference` | `project_id: str \| None, projects: dict[str, Project]` | `None` | Reject a non-null ownership pointing at an unknown project. |
| [workspace_catalog.py](workspace_catalog.py#L511) | `WorkspaceCatalog._require_active_project` | `projects: dict[str, Project], project_id: str` | `Project` | Return one existing, non-archived Project or raise ``ProjectError``. |
| [workspace_catalog.py](workspace_catalog.py#L520) | `WorkspaceCatalog._save` | `records: dict[str, Workspace], projects: dict[str, Project], pins: tuple[NavigationPin, ...], legacy_workspace_imported: bool` | `None` | Atomically replace the catalog after flushing file and parent directory. |
| [workspace_catalog.py](workspace_catalog.py#L559) | `WorkspaceCatalog._write_legacy_index` | `path: Path, entries: list[object]` | `None` | Atomically replace the old list-shaped index during explicit deletion. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [project.py](project.py#L74) | `Project` | `project_id: str, name: str, created_at: float, updated_at: float, archived_at: float \| None, global_notes_read: bool, global_notes_write: bool` | `object` | One durable project group and its Agent-data access settings. |
| [project.py](project.py#L97) | `NavigationPin` | `target_type: Literal['project', 'session'], target_id: str, position: int, pinned_at: float` | `object` | One persisted navigation shortcut to an existing project or session. |
| [project.py](project.py#L116) | `ProjectError` | `None` | `ValueError` | Safe rejection of an invalid project or ownership operation. |
| [project.py](project.py#L120) | `ProjectConflictError` | `None` | `RuntimeError` | Rejection of an operation conflicting with current state or locks. |
| [project.py](project.py#L124) | `ProjectAccessError` | `None` | `PermissionError` | Rejection of a cross-project resource access attempt. |
| [workspace.py](workspace.py#L10) | `Workspace` | `session_id: str, name: str, project_path: Path \| None, state_path: Path, created_at: float, updated_at: float, last_activity_at: float \| None, project_id: str \| None` | `object` | Bind one session identity to its user project and Angelus state paths. |
| [workspace_catalog.py](workspace_catalog.py#L33) | `WorkspaceCatalogDocument` | `workspaces: tuple[Workspace, ...], projects: tuple[Project, ...], navigation_pins: tuple[NavigationPin, ...], schema_version: int, legacy_workspace_imported: bool` | `object` | The complete durable ``workspaces.json`` document. |
| [workspace_catalog.py](workspace_catalog.py#L43) | `WorkspaceCatalog` | `path: Path` | `object` | Persist project, session ownership and navigation metadata atomically. |

<!-- END GENERATED SYMBOL MAP -->
