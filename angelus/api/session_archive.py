"""HTTP transport for native Session archive export and staged import."""

from __future__ import annotations

from pathlib import Path
import re
import unicodedata
from urllib.parse import quote

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..modules.application_module.session_archive_service import (
    ARCHIVE_MEDIA_TYPE,
    ARCHIVE_SUFFIX,
    MAX_ARCHIVE_BYTES,
    SessionArchiveConflict,
    SessionArchiveError,
)
from .dependencies import get_core

router = APIRouter()


class ImportCommitRequest(BaseModel):
    """Optional display-name override when committing a previewed archive."""

    name: str | None = Field(default=None, min_length=1, max_length=200)


def _archive_content_disposition(filename: str) -> str:
    """Build an ASCII-safe Content-Disposition with an RFC 5987 UTF-8 name."""
    stem = filename[:-len(ARCHIVE_SUFFIX)] if filename.endswith(ARCHIVE_SUFFIX) else filename
    ascii_stem = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode("ascii")
    ascii_stem = re.sub(r"[^A-Za-z0-9._ -]+", "_", ascii_stem).strip(" .") or "session"
    fallback = f"{ascii_stem}{ARCHIVE_SUFFIX}"
    escaped = fallback.replace("\\", "\\\\").replace('"', '\\"')
    return f"attachment; filename=\"{escaped}\"; filename*=UTF-8''{quote(filename, safe='')}"


def _cleanup(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass


@router.get("/api/sessions/{session_id}/export")
def export_session_archive(session_id: str, request: Request) -> Response:
    """Download one portable ``.angelus-session`` archive."""
    core = get_core(request)
    try:
        archived = core.session_archive.export_session(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown session") from exc
    except SessionArchiveConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SessionArchiveError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(
        content=archived.data,
        media_type=ARCHIVE_MEDIA_TYPE,
        headers={
            "Content-Disposition": _archive_content_disposition(archived.filename),
            "Content-Length": str(len(archived.data)),
            "Cache-Control": "no-store",
            "X-Angelus-Sensitive-Content": "Archive may contain user-provided sensitive content",
        },
    )


@router.post("/api/sessions/import/preview")
async def preview_session_import(request: Request) -> dict:
    """Accept a raw archive upload, validate it, and return import preview."""
    core = get_core(request)
    service = core.session_archive
    import_id = service.new_import_id()
    pending = service.pending_upload_path(import_id)
    if pending.exists() or pending.is_symlink():
        raise HTTPException(status_code=409, detail="Import staging path already exists")
    declared = request.headers.get("content-length")
    if declared:
        try:
            if int(declared) > MAX_ARCHIVE_BYTES:
                raise HTTPException(status_code=413, detail="Archive upload exceeds the 512 MiB limit")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid Content-Length header") from None
    total = 0
    try:
        with pending.open("xb") as output:
            async for chunk in request.stream():
                total += len(chunk)
                if total > MAX_ARCHIVE_BYTES:
                    raise HTTPException(status_code=413, detail="Archive upload exceeds the 512 MiB limit")
                output.write(chunk)
        if total == 0:
            raise HTTPException(status_code=422, detail="Archive upload is empty")
        return service.stage_upload(import_id, pending)
    except HTTPException:
        _cleanup(pending)
        raise
    except SessionArchiveError as exc:
        _cleanup(pending)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except BaseException:
        _cleanup(pending)
        raise


@router.post("/api/sessions/import/{import_id}", status_code=201)
def commit_session_import(
    import_id: str,
    request: Request,
    payload: ImportCommitRequest | None = Body(default=None),
) -> dict:
    """Create one idle, unassigned local Session from a previewed archive."""
    core = get_core(request)
    try:
        return core.session_archive.import_staged(
            import_id,
            name=payload.name if payload is not None else None,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown import preview") from exc
    except SessionArchiveConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SessionArchiveError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/api/sessions/import/{import_id}")
def discard_session_import(import_id: str, request: Request) -> dict[str, bool]:
    """Discard an uncommitted staged archive."""
    core = get_core(request)
    try:
        core.session_archive.discard_staged(import_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown import preview") from exc
    except SessionArchiveError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"discarded": True}
