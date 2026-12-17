"""HTTP CRUD projection for Session and Project notes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Request

from ..core import AngelusCore
from ..modules.note_module import NoteError, NoteStore

router = APIRouter()


def _store(request: Request, session_id: str, agent: str | None = None) -> NoteStore:
    agent = None if agent in (None, "", "all") else agent
    core = request.app.state.angelus_core
    if not isinstance(core, AngelusCore) or not core.sessions.exists(session_id):
        raise HTTPException(status_code=404, detail="Unknown session")
    workspace = core.workspaces.get(session_id)
    if agent:
        known={"coordinator",*core.sessions.get(session_id).console.blueprint().workers}
        if agent not in known:raise HTTPException(404,"Unknown Agent")
    return NoteStore(workspace.state_path, core.state_root / "global", agent_name=agent)


def _payload(payload: object) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="note payload must be an object")
    return payload


@router.get("/api/sessions/{session_id}/notes")
def list_notes(session_id: str, request: Request, scope: str = "session", query: str = "", include_inactive: bool = False, agent: str | None = None) -> dict[str, object]:
    try:
        store = _store(request, session_id, agent)
        notes = store.search(scope, query) if query.strip() else store.list(scope, include_inactive=include_inactive)
        from ..modules.note_module.policy import NoteIndexPolicy
        core=request.app.state.angelus_core
        policy=NoteIndexPolicy(core.state_root,core.workspaces.get(session_id).state_path,store.agent_name).view()
        return {"session_id": session_id, "scope": scope, "notes": [note.as_dict() for note in notes],
                "pins":store.pinned(store.agent_name) if store.agent_name else [], "index_enabled":policy["effective"].get(scope,False)}
    except NoteError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/api/sessions/{session_id}/notes", status_code=201)
def create_note(session_id: str, request: Request, payload: object = Body(...), agent: str | None = None) -> dict[str, object]:
    value = _payload(payload)
    try:
        note = _store(request, session_id, agent).create(value.get("scope", "session"), value.get("title"), value.get("content"), value.get("tags", []))
        return note.as_dict()
    except NoteError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.patch("/api/sessions/{session_id}/notes/{scope}/{note_id}")
def update_note(session_id: str, scope: str, note_id: str, request: Request, payload: object = Body(...), agent: str | None = None) -> dict[str, object]:
    value = _payload(payload)
    try:
        note = _store(request, session_id, agent).update(scope, note_id, title=value.get("title"), content=value.get("content"), tags=value.get("tags"), status=value.get("status"), revision=value.get("revision"))
        return note.as_dict()
    except NoteError as exc:
        status = 409 if "conflict" in str(exc) else 422
        raise HTTPException(status_code=status, detail=str(exc)) from exc


@router.delete("/api/sessions/{session_id}/notes/{scope}/{note_id}")
def delete_note(session_id: str, scope: str, note_id: str, request: Request, revision: int | None = None, agent: str | None = None) -> dict[str, object]:
    try:
        return _store(request, session_id, agent).delete(scope, note_id, revision).as_dict()
    except NoteError as exc:
        status = 409 if "conflict" in str(exc) else 422
        raise HTTPException(status_code=status, detail=str(exc)) from exc


@router.get("/api/sessions/{session_id}/note-index")
def note_index(session_id: str, request: Request, agent: str | None = None):
    store = _store(request,session_id,agent)
    from ..modules.note_module.policy import NoteIndexPolicy
    core=request.app.state.angelus_core
    return NoteIndexPolicy(core.state_root,core.workspaces.get(session_id).state_path,store.agent_name).view()

@router.patch("/api/sessions/{session_id}/note-index")
def update_note_index(session_id: str, request: Request, payload: object = Body(...), agent: str | None = None, global_default: bool = False):
    store = _store(request,session_id,agent)
    from ..modules.note_module.policy import NoteIndexPolicy
    core=request.app.state.angelus_core
    try:return NoteIndexPolicy(core.state_root,core.workspaces.get(session_id).state_path,store.agent_name).update(_payload(payload),global_default=global_default)
    except NoteError as exc:raise HTTPException(422,str(exc)) from exc

@router.post("/api/sessions/{session_id}/notes/{scope}/{note_id}/pin")
def pin_note(session_id: str,scope: str,note_id: str,request: Request,agent: str, pinned: bool = True):
    try:
        store=_store(request,session_id,agent)
        if store.agent_name is None:raise HTTPException(422,"Select a concrete Agent for pins")
        return {"pins":store.pin(agent,scope,note_id) if pinned else store.unpin(agent,scope,note_id)}
    except NoteError as exc:raise HTTPException(422,str(exc)) from exc
