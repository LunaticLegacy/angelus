"""Small atomic JSON primitives shared by Angelus persistence stores.

Documents are written as JSON objects and read back through a typed decoder.
The helpers below are the only place allowed to turn an untrusted ``object``
from ``json.loads`` into a value a dataclass field can accept, so every store
validates the same way.

Durability boundary: ``write_json`` fsyncs the temporary file and its parent
directory before ``os.replace`` publishes the document, so a reader always sees
one complete generation.  Reads are lock-free on POSIX, where a rename over an
open file is atomic.  On Windows a lock-free reader keeps the destination open
without ``FILE_SHARE_DELETE``, so publishing (and, rarely, a reader's own open)
fails with a transient sharing/access violation (WinError 32/5/33) for as long
as the overlap lasts; :func:`write_json` and :func:`read_json` retry those
codes a bounded number of times before reporting the error, so the generation
contract holds without a reader lock on both platforms.

Process boundary: writer serialization is *process-local*.  The per-path lock
from :func:`document_write_lock` is a ``threading.RLock`` pool, so two
processes sharing one state root can interleave a read-modify-write cycle and
silently drop one update (the last rename wins).  One state root must be owned
by a single Angelus process; no cross-process file lock is taken here.

The writer lock is a *leaf* lock that owns the fsync boundary.  No other lock
may be acquired while the writer lock is held, and stores release their state
lock before publishing.  Two acyclic exceptions (state lock -> writer lock) are
recorded in ``angelus/modules/LOCK_RELATION.md``: the plugin registry
(``PluginManager``) and ``MCPService.replace_bindings``.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from collections.abc import Collection, Mapping
from pathlib import Path

from ...lock_pool import LockPool, PooledLock


class JsonSchemaError(ValueError):
    """A decoded JSON document does not match the schema for its version."""


# Windows sharing violations: a lock-free reader holds the destination open
# without FILE_SHARE_DELETE, so publishing (or, rarely, a reader's own open)
# fails with one of these codes until the overlapping access ends.  WinError 5
# is also plain access-denied, so the retry budget is bounded and the original
# error is re-raised once it is spent.
_TRANSIENT_SHARING_WINERRORS = frozenset({5, 32, 33})
_RETRY_ATTEMPTS = 20
_RETRY_DELAY_SECONDS = 0.01


def _is_transient_sharing_error(error: OSError) -> bool:
    """Return whether *error* is a transient Windows sharing violation.

    Args:
        error: ``OSError`` raised by the filesystem.

    Returns:
        ``True`` only on Windows and only for the sharing/access codes a
        concurrent lock-free reader or writer can produce; every other failure
        (and everything on POSIX) is reported immediately.
    """
    return getattr(error, "winerror", None) in _TRANSIENT_SHARING_WINERRORS


def _replace_published(temporary: str, path: Path) -> None:
    """Publish *temporary* over *path*, retrying a transient Windows overlap.

    Args:
        temporary: Flushed sibling file to rename into place.
        path: Destination document.

    Raises:
        OSError: The last ``os.replace`` failure once retries are exhausted or
            the failure is not a transient sharing violation.
    """
    attempt = 0
    while True:
        attempt += 1
        try:
            os.replace(temporary, path)
            return
        except OSError as error:
            if attempt >= _RETRY_ATTEMPTS or not _is_transient_sharing_error(error):
                raise
            time.sleep(_RETRY_DELAY_SECONDS)


def _read_document_text(path: Path) -> str:
    """Read one document, retrying a transient Windows sharing violation.

    Args:
        path: Document location.

    Returns:
        Decoded UTF-8 document text.

    Raises:
        OSError: The last read failure once retries are exhausted or the
            failure is not a transient sharing violation.
    """
    attempt = 0
    while True:
        attempt += 1
        try:
            return path.read_text(encoding="utf-8")
        except OSError as error:
            if attempt >= _RETRY_ATTEMPTS or not _is_transient_sharing_error(error):
                raise
            time.sleep(_RETRY_DELAY_SECONDS)


def require_mapping(value: object, where: str) -> dict[str, object]:
    """Return ``value`` as a JSON object.

    Args:
        value: Decoded value from an untrusted document.
        where: Dotted path used in the failure message.

    Raises:
        JsonSchemaError: If the value is not a JSON object.
    """
    if not isinstance(value, dict):
        raise JsonSchemaError(f"{where} must be a JSON object")
    return value


def reject_unknown_keys(
    value: Mapping[str, object], allowed: Collection[str], where: str
) -> None:
    """Reject fields the writer never emits for this schema version.

    Raises:
        JsonSchemaError: If the object carries any field outside ``allowed``.
    """
    unknown = sorted(set(value) - set(allowed))
    if unknown:
        raise JsonSchemaError(f"{where} has unknown fields: {', '.join(unknown)}")


def require_string(value: object, where: str) -> str:
    """Return ``value`` as a string.

    Raises:
        JsonSchemaError: If the value is not a string.
    """
    if not isinstance(value, str):
        raise JsonSchemaError(f"{where} must be a string")
    return value


def optional_string(
    value: Mapping[str, object], key: str, default: str, where: str
) -> str:
    """Return one optional string field, falling back to ``default``."""
    if key not in value:
        return default
    return require_string(value[key], f"{where}.{key}")


def require_int(value: object, where: str) -> int:
    """Return ``value`` as an integer, rejecting booleans.

    Raises:
        JsonSchemaError: If the value is not an integer.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise JsonSchemaError(f"{where} must be an integer")
    return value


def require_number(value: object, where: str) -> float:
    """Return ``value`` as a float, rejecting booleans and strings.

    Raises:
        JsonSchemaError: If the value is not a JSON number.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise JsonSchemaError(f"{where} must be a number")
    return float(value)


def require_list(value: object, where: str) -> list[object]:
    """Return ``value`` as a JSON array.

    Raises:
        JsonSchemaError: If the value is not an array.
    """
    if not isinstance(value, list):
        raise JsonSchemaError(f"{where} must be a JSON array")
    return value


def string_list(value: object, where: str) -> list[str]:
    """Return an array whose every element is a string."""
    return [
        require_string(item, f"{where}[{index}]")
        for index, item in enumerate(require_list(value, where))
    ]


def string_map(value: object, where: str) -> dict[str, str]:
    """Return an object whose every value is a string."""
    raw = require_mapping(value, where)
    return {
        key: require_string(item, f"{where}.{key}") for key, item in raw.items()
    }


def string_list_map(value: object, where: str) -> dict[str, list[str]]:
    """Return an object mapping string keys to arrays of strings."""
    raw = require_mapping(value, where)
    return {
        key: string_list(item, f"{where}.{key}") for key, item in raw.items()
    }


def read_json(path: Path, default: object) -> object:
    """Read one JSON document, returning ``default`` only when it is absent.

    Args:
        path: Expected document location.
        default: Object returned for a missing file; it is not persisted.

    Raises:
        ValueError: If an existing document cannot be decoded.
    """
    try:
        return json.loads(_read_document_text(path))
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid settings document: {path}") from exc
    except OSError as exc:
        raise ValueError(f"cannot read settings document: {path}") from exc


# Bounded pool of per-document writer locks.  Keys whose lock nobody holds or
# waits for are evicted once the pool exceeds its limit; a key in use is never
# evicted, so one document can never be guarded by two locks at once.
_WRITER_LOCKS = LockPool("json_store.document_write_lock")


def document_write_lock(path: Path) -> PooledLock:
    """Return the handle for the process-local lock of one document's writers.

    Args:
        path: Document location, or the storage root that owns the documents a
            writer publishes.  Symlinks and relative segments are resolved, so
            every owner of the same file shares one lock.

    Returns:
        A handle for the key's reentrant leaf lock.  The handle proxies the
        underlying ``threading.RLock``, so it is used exactly like the lock
        itself, including ``with document_write_lock(path) as lock:``.  The
        handle pins its key only while this thread holds or awaits the lock,
        so a store may keep the handle for its own lifetime without keeping a
        pool entry alive, and eviction can never leave two locks in use for the
        same document.

        A store that reads, modifies and rewrites one document holds this lock
        for the whole cycle instead of holding its own state lock across disk
        I/O.  Because the rewrite happens inside the same lock as the read it
        was derived from, a superseded generation can never reach the disk
        afterwards, so no sequence ordinal is needed to discard stale
        snapshots.

    Ordering rule:
        This is a *leaf* lock: while it is held no other Angelus lock may be
        acquired, and a caller must release its state lock before taking it, so
        no state lock ever covers an fsync.  It is reentrant only so that one
        store method may delegate to another method writing the same document.
        Like every pooled mutex it is process-local: it serializes threads of
        one process and gives no cross-process exclusion (see the module
        docstring's process boundary).
    """
    return _WRITER_LOCKS.borrow(os.path.normcase(str(path.resolve())))


def write_json(path: Path, value: object) -> None:
    """Atomically replace one JSON document after flushing file and directory.

    A sibling temporary file is fsynced then renamed into place.  A failure
    removes only that temporary file and leaves the prior committed document.
    A transient Windows sharing violation from a concurrent lock-free reader is
    retried a bounded number of times before the rename failure surfaces.
    Callers must not hold a store state lock; see :func:`document_write_lock`.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            json.dump(value, file, ensure_ascii=False, indent=2, sort_keys=True)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        _replace_published(temporary, path)
        if os.name == "posix":
            # Directory fsync is a POSIX durability idiom; os.open() on a
            # directory raises PermissionError on Windows, after the content
            # has already been committed by os.replace above.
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


def publish_json(path: Path, value: object) -> None:
    """Durably replace one document under its per-path writer lock.

    Use this for a complete replacement that needs no prior document: the
    document is fsynced before returning and is serialized with every other
    writer of ``path`` in this process.  A read-modify-write store holds
    :func:`document_write_lock` around both its read and its
    :func:`write_json` call instead.
    """
    with document_write_lock(path):
        write_json(path, value)
