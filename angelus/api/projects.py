"""HTTP projections for Project groups and persistent navigation pins."""

from __future__ import annotations

from typing import Any, Callable, Literal, TypeVar

from fastapi import APIRouter, Body, HTTPException, Request
from pydantic import BaseModel, Field

from ..modules.workspace_module import (
    NavigationPin,
    Project,
    ProjectAccessError,
    ProjectConflictError,
    ProjectError,
)
from ..modules.note_module.policy import NoteIndexPolicy
from .dependencies import get_core

router = APIRouter()
T = TypeVar("T")


class CreateProjectRequest(BaseModel):
    """Input for creating one project group."""

    model_config = {"extra": "forbid"}
    name: str = Field(min_length=1, max_length=200)
    project_id: str | None = Field(default=None, min_length=1, max_length=64)


class RenameProjectRequest(BaseModel):
    """Input for renaming one project group."""

    model_config = {"extra": "forbid"}
    name: str = Field(min_length=1, max_length=200)


class DeleteProjectRequest(BaseModel):
    """Explicit confirmation for deleting an empty project."""

    confirmation: str = Field(min_length=1, max_length=64)


class GlobalNotesAccessRequest(BaseModel):
    """Explicit Agent Global-note authorization toggles."""

    model_config = {"extra": "forbid"}
    read: bool | None = None
    write: bool | None = None


class PinRequest(BaseModel):
    """Input for pinning or unpinning one existing target."""

    model_config = {"extra": "forbid"}
    target_type: Literal["project", "session"]
    target_id: str = Field(min_length=1, max_length=80)
    pinned: bool = True


class PinItem(BaseModel):
    """One navigation pin identity used by a full-order update."""

    model_config = {"extra": "forbid"}
    target_type: Literal["project", "session"]
    target_id: str = Field(min_length=1, max_length=80)


class PinOrderRequest(BaseModel):
    """New order for every current navigation pin."""

    model_config = {"extra": "forbid"}
    items: list[PinItem] = Field(max_length=1000)


def _call(operation: Callable[[], T]) -> T:
    """Translate domain failures into stable HTTP status codes."""
    try:
        return operation()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc) or "Unknown project or session") from exc
    except ProjectAccessError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ProjectConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (ProjectError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _project(project: Project) -> dict[str, Any]:
    """Project one durable project record into the public response shape."""
    return {
        "id": project.project_id,
        "name": project.name,
        "created_at": project.created_at,
        "updated_at": project.updated_at,
        "archived_at": project.archived_at,
        "global_notes_read": project.global_notes_read,
        "global_notes_write": project.global_notes_write,
    }


def _pin(pin: NavigationPin) -> dict[str, Any]:
    """Project one navigation pin reference."""
    return {
        "target_type": pin.target_type,
        "target_id": pin.target_id,
        "position": pin.position,
        "pinned_at": pin.pinned_at,
    }


def _pins(pins: tuple[NavigationPin, ...]) -> dict[str, list[dict[str, Any]]]:
    """Wrap an ordered pin list in the shared response envelope."""
    return {"pins": [_pin(pin) for pin in pins]}


@router.get("/api/projects")
def list_projects(request: Request, include_archived: bool = True) -> dict[str, list[dict[str, Any]]]:
    """List durable project groups, active first."""
    core = get_core(request)
    projects = core.project_service.list_projects(include_archived=include_archived)
    return {"projects": [_project(project) for project in projects]}


@router.post("/api/projects", status_code=201)
def create_project(payload: CreateProjectRequest, request: Request) -> dict[str, object]:
    """Create one project group."""
    core = get_core(request)
    project = _call(lambda: core.project_service.create_project(payload.name, payload.project_id))
    return {"project": _project(project)}


@router.patch("/api/projects/{project_id}")
def rename_project(project_id: str, payload: RenameProjectRequest, request: Request) -> dict[str, object]:
    """Rename one project without changing its identity."""
    core = get_core(request)
    project = _call(lambda: core.project_service.rename_project(project_id, payload.name))
    return {"project": _project(project)}


@router.post("/api/projects/{project_id}/archive")
def archive_project(project_id: str, request: Request) -> dict[str, object]:
    """Archive one project so it accepts no new sessions."""
    core = get_core(request)
    project = _call(lambda: core.project_service.archive_project(project_id))
    return {"project": _project(project)}


@router.post("/api/projects/{project_id}/unarchive")
def unarchive_project(project_id: str, request: Request) -> dict[str, object]:
    """Restore one archived project."""
    core = get_core(request)
    project = _call(lambda: core.project_service.unarchive_project(project_id))
    return {"project": _project(project)}


@router.delete("/api/projects/{project_id}")
def delete_project(project_id: str, payload: DeleteProjectRequest, request: Request) -> dict[str, str]:
    """Delete one empty confirmed project and remove its navigation pin."""
    core = get_core(request)
    _call(lambda: core.project_service.delete_project(project_id, confirmation=payload.confirmation))
    return {"status": "deleted", "project_id": project_id}


@router.patch("/api/projects/{project_id}/global-notes-access")
def update_global_notes_access(project_id: str, payload: GlobalNotesAccessRequest, request: Request) -> dict[str, object]:
    """Explicitly grant or revoke Agent Global-note access for one project."""
    core = get_core(request)
    project = _call(lambda: core.project_service.set_global_notes_access(project_id, read=payload.read, write=payload.write))
    return {"project": _project(project)}


@router.get("/api/navigation/pins")
def list_navigation_pins(request: Request) -> dict[str, list[dict[str, Any]]]:
    """Return all persisted navigation pins in order."""
    return _pins(get_core(request).project_service.list_pins())


@router.post("/api/navigation/pins")
def set_navigation_pin(payload: PinRequest, request: Request) -> dict[str, list[dict[str, Any]]]:
    """Pin or unpin one existing project/session idempotently."""
    core = get_core(request)
    pins = _call(lambda: core.project_service.set_pin(payload.target_type, payload.target_id, payload.pinned))
    return _pins(pins)


@router.put("/api/navigation/pins/order")
def reorder_navigation_pins(payload: PinOrderRequest, request: Request) -> dict[str, list[dict[str, Any]]]:
    """Persist a new full ordering of the existing navigation pins."""
    core = get_core(request)
    items = tuple((item.target_type, item.target_id) for item in payload.items)
    pins = _call(lambda: core.project_service.reorder_pins(items))
    return _pins(pins)


def _project_policy(core, project_id: str) -> NoteIndexPolicy:
    """Bind a policy view to one existing Project's own notes directory."""
    project = core.project_service.get_project(project_id)
    return NoteIndexPolicy(
        core.state_root, None, None,
        project_id=project.project_id,
        project_root=core.project_service.project_notes_root(project.project_id),
    )


@router.get("/api/projects/{project_id}/note-index")
def project_note_index(project_id: str, request: Request) -> dict[str, object]:
    """Return the Project layer over Global note index defaults."""
    core = get_core(request)
    return _call(lambda: _project_policy(core, project_id).view())


@router.patch("/api/projects/{project_id}/note-index")
def update_project_note_index(project_id: str, request: Request, payload: object = Body(...)) -> dict[str, object]:
    """Write Project note index overrides; null inherits the Global default."""
    core = get_core(request)

    def operation() -> dict[str, object]:
        if not isinstance(payload, dict):
            raise ProjectError("note index payload must be an object")
        return _project_policy(core, project_id).update(payload, project_default=True)

    return _call(operation)


__all__ = ["router"]
