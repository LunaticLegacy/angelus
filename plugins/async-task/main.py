"""Background local command tasks for Angelus.

The plugin follows the current Angelus v1 plugin contract:

* Tool handlers are synchronous and only enqueue work; they never await.
* Daemon worker threads run subprocesses in their own process groups.
* Task metadata lives in the plugin-private ``tasks.sqlite3`` database.
* Stdout and stderr are drained continuously into per-task files so long
  running commands cannot block on a full pipe.
* Declarative panels call the same service for user-initiated submissions and
  status queries, so the user does not need an Agent to dispatch a task.
"""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import queue
import re
import select
import signal
import sqlite3
import subprocess
import threading
import time
from typing import Any
import uuid

if os.name == "posix":
    import fcntl
    import pty
    import struct
    import termios
else:  # pragma: no cover - Windows has no POSIX PTY module
    fcntl = None  # type: ignore[assignment]
    pty = None  # type: ignore[assignment]
    struct = None  # type: ignore[assignment]
    termios = None  # type: ignore[assignment]

from angelus.modules.plugin_module import (
    PluginRuntime,
    PluginToolCategory,
    PluginToolContribution,
    PluginToolDefinition,
    PluginUiActionRequest,
    PluginUiActionResult,
)
from llmfetcher import Tool, ToolParameter, ToolSchema


DEFAULT_TIMEOUT_SECONDS = 300
DEFAULT_MAX_OUTPUT_CHARS = 12_000
MIN_MAX_OUTPUT_CHARS = 256
MAX_MAX_OUTPUT_CHARS = 200_000
MAX_TIMEOUT_SECONDS = 86_400
MAX_COMMAND_CHARS = 32_000
STREAM_CHUNK_BYTES = 65_536
MAX_INPUT_CHARS = 16_000
INPUT_WRITE_TIMEOUT_SECONDS = 1.0
# Windows ``select`` accepts sockets only, so a blocked stdin pipe is polled.
WRITE_POLL_SECONDS = 0.01
PTY_COLS = 120
PTY_ROWS = 32
INPUT_MODES = ("none", "pipe", "pty")
TERMINAL_STATUSES = frozenset({"succeeded", "failed", "timed_out", "cancelled", "interrupted"})
TASK_STATUSES = (
    "queued",
    "running",
    "succeeded",
    "failed",
    "timed_out",
    "cancelled",
    "interrupted",
)


def _utc_iso(value: float | None) -> str | None:
    """Convert one epoch timestamp to an ISO-8601 UTC string.

    Args:
        value: Unix epoch seconds, or ``None`` for an unset timestamp.

    Returns:
        UTC timestamp with millisecond precision, or ``None``.
    """
    if value is None:
        return None
    return (
        datetime.fromtimestamp(value, timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _json(payload: object) -> str:
    """Serialize a tool result as compact UTF-8 JSON text.

    Args:
        payload: JSON-safe result payload.

    Returns:
        JSON text suitable for the Agent tool context.
    """
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _pretty_json(payload: object) -> str:
    """Format a panel result for the host's plain-text result viewer.

    Args:
        payload: JSON-safe result payload.

    Returns:
        Indented UTF-8 JSON text.
    """
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _int_setting(
    runtime: PluginRuntime,
    key: str,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    """Read one integer plugin setting with defensive bounds.

    Args:
        runtime: Host-owned plugin runtime.
        key: Manifest-declared setting key.
        default: Fallback when the setting is absent or malformed.
        minimum: Inclusive lower bound.
        maximum: Inclusive upper bound.

    Returns:
        Bounded integer setting.
    """
    value = runtime.setting(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return max(minimum, min(maximum, value))


def _clamp_output_chars(value: object) -> int:
    """Clamp a requested output view length to a safe range.

    Args:
        value: Requested maximum character count.

    Returns:
        Integer between ``MIN_MAX_OUTPUT_CHARS`` and ``MAX_MAX_OUTPUT_CHARS``.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return DEFAULT_MAX_OUTPUT_CHARS
    return max(MIN_MAX_OUTPUT_CHARS, min(MAX_MAX_OUTPUT_CHARS, int(value)))


def _read_tail(path: Path, max_chars: int) -> tuple[str, int, bool]:
    """Read the tail of one captured output file without loading it all.

    Args:
        path: Per-stream output file.
        max_chars: Maximum characters returned to the caller.

    Returns:
        Tuple of decoded tail text, total captured byte count, and whether the
        returned view was truncated either by file size or character limit.
    """
    try:
        with path.open("rb") as handle:
            size = os.fstat(handle.fileno()).st_size
            read_size = min(size, max_chars * 4 + 4)
            if read_size < size:
                handle.seek(size - read_size)
            raw = handle.read(read_size)
    except FileNotFoundError:
        return "", 0, False
    view_truncated = size > read_size
    if view_truncated:
        # Avoid manufacturing one replacement character when the tail starts
        # in the middle of a UTF-8 sequence.
        skip = 0
        while skip < min(3, len(raw)) and (raw[skip] & 0xC0) == 0x80:
            skip += 1
        raw = raw[skip:]
    text = raw.decode("utf-8", errors="replace")
    if len(text) > max_chars:
        text = text[-max_chars:]
        view_truncated = True
    return text, size, view_truncated


_ANSI_SEQUENCE_RE = re.compile(
    r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[()][A-Za-z0-9]|[@-Z\\-_])"
)


def _clean_terminal_text(text: str) -> str:
    """Strip ANSI escapes and carriage returns from PTY output for display.

    Args:
        text: Raw terminal text captured from a pseudo terminal.

    Returns:
        Text with ANSI control sequences removed and CRLF folded to LF.
    """
    stripped = _ANSI_SEQUENCE_RE.sub("", text)
    return stripped.replace("\r\n", "\n").replace("\r", "")


def _normalize_input_mode(value: object) -> str:
    """Validate one requested stdin interaction mode.

    Args:
        value: Caller-supplied input mode, or ``None`` for the default.

    Returns:
        One of ``none``, ``pipe`` or ``pty``.

    Raises:
        ValueError: If the mode is not a supported string.
    """
    if value is None:
        return "none"
    if not isinstance(value, str):
        raise ValueError("input_mode must be a string")
    mode = value.strip().lower()
    if not mode:
        return "none"
    if mode not in INPUT_MODES:
        raise ValueError("input_mode must be one of: none, pipe, pty")
    return mode


def _normalize_task_id(value: object) -> str:
    """Normalize a caller-supplied task identifier.

    Args:
        value: Candidate task ID.

    Returns:
        Stripped task ID, or an empty string when invalid.
    """
    if not isinstance(value, str):
        return ""
    return value.strip()


class _DescriptorLease:
    """Stable reference to one descriptor taken while a lock is held.

    ``os.dup`` binds the lease to the open file description instead of the
    integer descriptor number, so a worker that closes the original descriptor
    and a new task that reuses the freed number cannot redirect a pending
    write. The lease also remembers the number it was taken from so callers can
    re-check that their own registration is still the current one.
    """

    __slots__ = ("_fd", "_owned", "_source_fd", "_identity")

    def __init__(self, fd: int, *, owned: bool, source_fd: int) -> None:
        """Create one lease.

        Args:
            fd: Descriptor used for the blocking I/O.
            owned: Whether ``fd`` is a private duplicate to close on release.
            source_fd: Registered descriptor number the lease was taken from.
        """
        self._fd = fd
        self._owned = owned
        self._source_fd = source_fd
        try:
            stat = os.fstat(fd)
        except (OSError, ValueError):
            self._identity: tuple[int, int] | None = None
        else:
            self._identity = (stat.st_dev, stat.st_ino)

    @property
    def fd(self) -> int:
        """Descriptor to pass to ``select`` and ``os.write``."""
        return self._fd

    @property
    def source_fd(self) -> int:
        """Registered descriptor number this lease was taken from."""
        return self._source_fd

    @property
    def owned(self) -> bool:
        """Whether the lease owns a private duplicate."""
        return self._owned

    def verify(self) -> bool:
        """Report whether the leased descriptor still opens the same object.

        Returns:
            ``True`` while the descriptor is open and, on platforms that
            report a stable identity, still refers to the leased object.
        """
        try:
            stat = os.fstat(self._fd)
        except (OSError, ValueError):
            return False
        if self._identity is None:
            return True
        return (stat.st_dev, stat.st_ino) == self._identity

    def close(self) -> None:
        """Release an owned duplicate; borrowed descriptors stay untouched."""
        fd, self._fd = self._fd, -1
        if not self._owned or fd < 0:
            return
        try:
            os.close(fd)
        except OSError:
            pass


def _lease_descriptor(fd: int) -> _DescriptorLease | None:
    """Take a lease on a descriptor that another thread may close meanwhile.

    The caller must hold the lock that guards ``fd`` so the descriptor is still
    open here; everything after the lease may run outside that lock.

    Args:
        fd: Registered descriptor number.

    Returns:
        Descriptor lease, or ``None`` when the descriptor is already closed.

    Note:
        ``os.dup`` pins the open file description, so the lease survives a
        concurrent ``os.close`` and can never follow a reused descriptor
        number. POSIX PTY masters and pipe descriptors support it, and Windows
        CRT descriptors taken from ``os.pipe`` or ``Popen.stdin`` support it as
        well. Where duplication is unavailable or refused the lease falls back
        to the borrowed descriptor (``owned`` is ``False``): the previous
        behaviour, including the residual number-reuse hazard, is kept and only
        :meth:`_DescriptorLease.verify` can detect it. A live lease also keeps
        the underlying object open for at most ``INPUT_WRITE_TIMEOUT_SECONDS``,
        which is the longest any caller holds one.
    """
    try:
        duplicate = os.dup(fd)
    except (OSError, ValueError):
        pass
    else:
        return _DescriptorLease(duplicate, owned=True, source_fd=fd)
    try:
        os.fstat(fd)
    except (OSError, ValueError):
        return None
    return _DescriptorLease(fd, owned=False, source_fd=fd)


class _TaskStore:
    """SQLite metadata and output-file layout owned by one plugin instance."""

    def __init__(self, state_path: Path) -> None:
        """Create the plugin-private task schema and output directory.

        Args:
            state_path: Host-provided writable plugin state directory.
        """
        self.root = state_path
        self.db_path = state_path / "tasks.sqlite3"
        self.output_dir = state_path / "outputs"
        self._lock = threading.RLock()
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        """Open one short-lived SQLite connection.

        Returns:
            Connection configured with dict-like rows and a busy timeout.
        """
        connection = sqlite3.connect(self.db_path, timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _ensure_schema(self) -> None:
        """Create the task table and enable WAL journaling."""
        with self._lock:
            with closing(self._connect()) as connection:
                connection.execute("PRAGMA journal_mode = WAL")
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS tasks (
                        id TEXT PRIMARY KEY,
                        command TEXT NOT NULL,
                        cwd TEXT NOT NULL,
                        origin TEXT NOT NULL,
                        status TEXT NOT NULL,
                        timeout_seconds INTEGER NOT NULL,
                        exit_code INTEGER,
                        created_at REAL NOT NULL,
                        started_at REAL,
                        finished_at REAL,
                        error TEXT NOT NULL DEFAULT '',
                        stdout_bytes INTEGER NOT NULL DEFAULT 0,
                        stderr_bytes INTEGER NOT NULL DEFAULT 0,
                        stdout_truncated INTEGER NOT NULL DEFAULT 0,
                        stderr_truncated INTEGER NOT NULL DEFAULT 0,
                        pid INTEGER,
                        cancel_requested INTEGER NOT NULL DEFAULT 0,
                        input_mode TEXT NOT NULL DEFAULT 'none'
                    )
                    """
                )
                columns = {
                    row["name"]
                    for row in connection.execute("PRAGMA table_info(tasks)").fetchall()
                }
                if "input_mode" not in columns:
                    connection.execute(
                        "ALTER TABLE tasks ADD COLUMN input_mode TEXT NOT NULL DEFAULT 'none'"
                    )
                connection.commit()

    def output_paths(self, task_id: str) -> tuple[Path, Path]:
        """Return the stdout and stderr files for one trusted task ID.

        Args:
            task_id: Internally generated task identifier.

        Returns:
            Pair of output file paths.
        """
        return (
            self.output_dir / f"{task_id}.stdout",
            self.output_dir / f"{task_id}.stderr",
        )

    def recover_interrupted(self) -> None:
        """Mark tasks left unfinished by a previous host process as interrupted."""
        now = time.time()
        with self._lock:
            with closing(self._connect()) as connection:
                connection.execute(
                    """
                    UPDATE tasks
                       SET status = 'interrupted',
                           finished_at = ?,
                           error = 'Angelus stopped before this task completed.',
                           pid = NULL
                     WHERE status IN ('queued', 'running')
                    """,
                    (now,),
                )
                connection.commit()

    def create(
        self,
        command: str,
        cwd: str,
        origin: str,
        timeout_seconds: int,
        input_mode: str = "none",
    ) -> dict[str, Any] | None:
        """Create one queued task and its empty output files.

        Args:
            command: Local shell command.
            cwd: Resolved working directory.
            origin: Submitter label (``agent`` or ``user``).
            timeout_seconds: Per-task timeout.
            input_mode: Stdin interaction mode (``none``, ``pipe`` or ``pty``).

        Returns:
            Created task row, or ``None`` if an ID collision could not be
            resolved (practically impossible with 64 random bits).
        """
        created_at = time.time()
        for _ in range(5):
            task_id = f"task-{uuid.uuid4().hex[:16]}"
            stdout_path, stderr_path = self.output_paths(task_id)
            try:
                stdout_path.touch(exist_ok=False)
                stderr_path.touch(exist_ok=False)
            except FileExistsError:
                continue
            try:
                with self._lock:
                    with closing(self._connect()) as connection:
                        connection.execute(
                            """
                            INSERT INTO tasks (
                                id, command, cwd, origin, status, timeout_seconds,
                                created_at, input_mode
                            ) VALUES (?, ?, ?, ?, 'queued', ?, ?, ?)
                            """,
                            (
                                task_id,
                                command,
                                cwd,
                                origin,
                                timeout_seconds,
                                created_at,
                                input_mode,
                            ),
                        )
                        connection.commit()
            except Exception:
                stdout_path.unlink(missing_ok=True)
                stderr_path.unlink(missing_ok=True)
                raise
            return self.get(task_id)
        return None

    def get(self, task_id: str) -> dict[str, Any] | None:
        """Fetch one task by stable ID.

        Args:
            task_id: Task identifier.

        Returns:
            Task row, or ``None`` when no such task exists.
        """
        with self._lock:
            with closing(self._connect()) as connection:
                row = connection.execute(
                    "SELECT * FROM tasks WHERE id = ?",
                    (task_id,),
                ).fetchone()
        return dict(row) if row is not None else None

    def list(self, limit: int) -> list[dict[str, Any]]:
        """Return newest tasks first.

        Args:
            limit: Maximum rows to return.

        Returns:
            Task rows ordered by creation time descending.
        """
        with self._lock:
            with closing(self._connect()) as connection:
                rows = connection.execute(
                    "SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [dict(row) for row in rows]

    def mark_running(self, task_id: str) -> bool:
        """Atomically transition a queued, non-cancelled task to running.

        Args:
            task_id: Task identifier.

        Returns:
            ``True`` when this call moved the task to running.
        """
        with self._lock:
            with closing(self._connect()) as connection:
                cursor = connection.execute(
                    """
                    UPDATE tasks
                       SET status = 'running',
                           started_at = ?,
                           pid = NULL
                     WHERE id = ?
                       AND status = 'queued'
                       AND cancel_requested = 0
                    """,
                    (time.time(), task_id),
                )
                connection.commit()
                return cursor.rowcount == 1

    def set_pid(self, task_id: str, pid: int) -> None:
        """Record the OS process ID for a running task.

        Args:
            task_id: Task identifier.
            pid: Spawned subprocess PID.
        """
        with self._lock:
            with closing(self._connect()) as connection:
                connection.execute(
                    "UPDATE tasks SET pid = ? WHERE id = ?",
                    (pid, task_id),
                )
                connection.commit()

    def cancel_if_queued(self, task_id: str, message: str) -> bool:
        """Cancel a task that has not started yet.

        Args:
            task_id: Task identifier.
            message: User-safe termination reason.

        Returns:
            ``True`` if the task was queued and is now cancelled.
        """
        with self._lock:
            with closing(self._connect()) as connection:
                cursor = connection.execute(
                    """
                    UPDATE tasks
                       SET status = 'cancelled',
                           finished_at = ?,
                           error = ?,
                           cancel_requested = 1
                     WHERE id = ?
                       AND status = 'queued'
                    """,
                    (time.time(), message, task_id),
                )
                connection.commit()
                return cursor.rowcount == 1

    def request_cancel(self, task_id: str) -> None:
        """Persist a cancellation request for one running task.

        Args:
            task_id: Task identifier.
        """
        with self._lock:
            with closing(self._connect()) as connection:
                connection.execute(
                    """
                    UPDATE tasks
                       SET cancel_requested = 1
                     WHERE id = ?
                       AND status = 'running'
                    """,
                    (task_id,),
                )
                connection.commit()

    def finish(
        self,
        task_id: str,
        *,
        status: str,
        exit_code: int | None,
        error: str,
        stdout_bytes: int,
        stderr_bytes: int,
        stdout_truncated: bool,
        stderr_truncated: bool,
    ) -> None:
        """Store a task's terminal state and capture metadata.

        Args:
            task_id: Task identifier.
            status: Terminal task status.
            exit_code: Process exit code, when available.
            error: User-safe diagnostic text.
            stdout_bytes: Captured stdout bytes.
            stderr_bytes: Captured stderr bytes.
            stdout_truncated: Whether stdout hit the capture limit.
            stderr_truncated: Whether stderr hit the capture limit.
        """
        with self._lock:
            with closing(self._connect()) as connection:
                connection.execute(
                    """
                    UPDATE tasks
                       SET status = ?,
                           exit_code = ?,
                           finished_at = ?,
                           error = ?,
                           stdout_bytes = ?,
                           stderr_bytes = ?,
                           stdout_truncated = ?,
                           stderr_truncated = ?,
                           pid = NULL
                     WHERE id = ?
                    """,
                    (
                        status,
                        exit_code,
                        time.time(),
                        error,
                        stdout_bytes,
                        stderr_bytes,
                        int(stdout_truncated),
                        int(stderr_truncated),
                        task_id,
                    ),
                )
                connection.commit()

    def cancel_unfinished(self, message: str) -> None:
        """Cancel all queued or running tasks during plugin shutdown.

        Args:
            message: User-safe termination reason.
        """
        with self._lock:
            with closing(self._connect()) as connection:
                connection.execute(
                    """
                    UPDATE tasks
                       SET status = 'cancelled',
                           finished_at = ?,
                           error = ?,
                           cancel_requested = 1,
                           pid = NULL
                     WHERE status IN ('queued', 'running')
                    """,
                    (time.time(), message),
                )
                connection.commit()


class TaskService:
    """Run local commands asynchronously and expose persistent status queries."""

    def __init__(
        self,
        state_path: Path,
        *,
        max_workers: int,
        default_timeout_seconds: int,
        max_output_bytes: int,
    ) -> None:
        """Create a stopped task service.

        Args:
            state_path: Host-provided writable plugin state directory.
            max_workers: Number of daemon worker threads.
            default_timeout_seconds: Timeout used when a task omits one.
            max_output_bytes: Per-stream capture cap.
        """
        self._store = _TaskStore(state_path)
        self._max_workers = max(1, int(max_workers))
        self._default_timeout_seconds = max(1, int(default_timeout_seconds))
        self._max_output_bytes = max(4096, int(max_output_bytes))
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._workers: list[threading.Thread] = []
        self._lock = threading.RLock()
        self._active: dict[str, subprocess.Popen[bytes]] = {}
        self._pty_fds: dict[str, int] = {}
        self._cancel_events: dict[str, threading.Event] = {}
        self._shutdown = threading.Event()
        self._started = False

    def start(self) -> None:
        """Recover stale tasks and start the daemon worker pool."""
        if self._started:
            return
        self._store.recover_interrupted()
        for index in range(self._max_workers):
            worker = threading.Thread(
                target=self._worker_loop,
                name=f"angelus-async-task-{index + 1}",
                daemon=True,
            )
            worker.start()
            self._workers.append(worker)
        self._started = True

    def submit(
        self,
        command: object,
        cwd: object = "",
        timeout_seconds: object = None,
        *,
        origin: str = "agent",
        input_mode: object = "none",
    ) -> dict[str, Any]:
        """Validate and enqueue one command task.

        Args:
            command: Local shell command.
            cwd: Optional working directory; relative paths resolve from the
                current Angelus process directory.
            timeout_seconds: Optional per-task timeout; ``None`` or ``0`` uses
                the configured default.
            origin: Submitter label (``agent`` or ``user``).
            input_mode: Stdin interaction mode (``none``, ``pipe`` or ``pty``).

        Returns:
            JSON-safe result containing the new task summary.

        Raises:
            RuntimeError: If the plugin is shutting down.
            ValueError: If command, working directory, or timeout is invalid.
        """
        if self._shutdown.is_set():
            raise RuntimeError("plugin is shutting down")
        if not isinstance(command, str):
            raise ValueError("command must be a string")
        clean_command = command.strip()
        if not clean_command:
            raise ValueError("command must not be empty")
        if "\x00" in clean_command:
            raise ValueError("command must not contain NUL bytes")
        if len(clean_command) > MAX_COMMAND_CHARS:
            raise ValueError(f"command exceeds {MAX_COMMAND_CHARS} characters")

        if cwd is None:
            cwd = ""
        if not isinstance(cwd, str):
            raise ValueError("cwd must be a string")
        clean_cwd = cwd.strip()
        if "\x00" in clean_cwd:
            raise ValueError("cwd must not contain NUL bytes")
        try:
            workdir = (
                Path(clean_cwd).expanduser().resolve()
                if clean_cwd
                else Path.cwd().resolve()
            )
        except (OSError, RuntimeError) as exc:
            raise ValueError(f"invalid cwd: {exc}") from exc
        if not workdir.is_dir():
            raise ValueError(f"cwd is not a directory: {workdir}")

        timeout = self._normalize_timeout(timeout_seconds)
        mode = _normalize_input_mode(input_mode)
        if mode == "pty" and pty is None:
            raise ValueError("input_mode=pty is only available on POSIX platforms")
        row = self._store.create(
            clean_command,
            str(workdir),
            origin,
            timeout,
            input_mode=mode,
        )
        if row is None:
            raise RuntimeError("could not allocate a unique task id")
        task_id = row["id"]
        with self._lock:
            self._cancel_events[task_id] = threading.Event()
        self._queue.put(task_id)
        return {"ok": True, "task": self._summary(row)}

    def status(
        self,
        task_id: object,
        max_output_chars: object = DEFAULT_MAX_OUTPUT_CHARS,
    ) -> dict[str, Any]:
        """Read one task and its captured stdout/stderr tail.

        Args:
            task_id: Task identifier.
            max_output_chars: Maximum characters returned per stream.

        Returns:
            JSON-safe result payload.
        """
        clean_id = _normalize_task_id(task_id)
        if not clean_id:
            return {"ok": False, "error": "task_id is required"}
        row = self._store.get(clean_id)
        if row is None:
            return {"ok": False, "error": "task not found", "task_id": clean_id}
        max_chars = _clamp_output_chars(max_output_chars)
        stdout_path, stderr_path = self._store.output_paths(row["id"])
        stdout, stdout_size, stdout_view_truncated = _read_tail(stdout_path, max_chars)
        stderr, stderr_size, stderr_view_truncated = _read_tail(stderr_path, max_chars)
        if (row.get("input_mode") or "none") == "pty":
            stdout = _clean_terminal_text(stdout)
            stderr = _clean_terminal_text(stderr)
        stdout_capture_truncated = bool(row["stdout_truncated"]) or stdout_size >= self._max_output_bytes
        stderr_capture_truncated = bool(row["stderr_truncated"]) or stderr_size >= self._max_output_bytes
        task = self._summary(row)
        task.update(
            {
                "stdout": stdout,
                "stderr": stderr,
                "stdout_bytes": stdout_size,
                "stderr_bytes": stderr_size,
                "stdout_truncated": stdout_view_truncated or stdout_capture_truncated,
                "stderr_truncated": stderr_view_truncated or stderr_capture_truncated,
            }
        )
        return {"ok": True, "task": task}

    def list_tasks(self, limit: object = 20) -> dict[str, Any]:
        """List recent tasks without their output contents.

        Args:
            limit: Maximum number of task summaries (clamped to 1..100).

        Returns:
            JSON-safe result payload.
        """
        if isinstance(limit, bool) or not isinstance(limit, (int, float)):
            count = 20
        else:
            count = max(1, min(100, int(limit)))
        rows = self._store.list(count)
        return {"ok": True, "tasks": [self._summary(row) for row in rows]}

    def cancel(self, task_id: object) -> dict[str, Any]:
        """Cancel a queued task or request termination of a running task.

        Args:
            task_id: Task identifier.

        Returns:
            JSON-safe result payload.
        """
        clean_id = _normalize_task_id(task_id)
        if not clean_id:
            return {"ok": False, "error": "task_id is required"}
        process: subprocess.Popen[bytes] | None = None
        with self._lock:
            row = self._store.get(clean_id)
            if row is None:
                return {"ok": False, "error": "task not found", "task_id": clean_id}
            if row["status"] in TERMINAL_STATUSES:
                return {
                    "ok": True,
                    "cancelled": False,
                    "task": self._summary(row),
                    "message": f"task is already {row['status']}",
                }
            event = self._cancel_events.setdefault(clean_id, threading.Event())
            event.set()
            if row["status"] == "queued" and self._store.cancel_if_queued(
                clean_id, "Cancelled before start."
            ):
                updated = self._store.get(clean_id)
                return {
                    "ok": True,
                    "cancelled": True,
                    "task": self._summary(updated),
                    "message": "queued task cancelled",
                }
            if row["status"] == "running":
                self._store.request_cancel(clean_id)
                process = self._active.get(clean_id)
            else:
                updated = self._store.get(clean_id)
                return {
                    "ok": True,
                    "cancelled": False,
                    "task": self._summary(updated),
                    "message": f"task is already {updated['status']}",
                }
        # The OS termination request (on Windows taskkill waits up to 2s) is
        # issued outside self._lock so concurrent status/cancel callers are not
        # blocked; the process reference was snapshotted under the lock and the
        # cancellation is already persisted, so repeating this call stays
        # idempotent.
        if process is not None:
            self._signal_terminate(process)
        with self._lock:
            updated = self._store.get(clean_id)
        return {
            "ok": True,
            "cancelled": True,
            "task": self._summary(updated),
            "message": "cancellation requested; query task status for completion",
        }

    def write_input(
        self,
        task_id: object,
        text: object,
        *,
        newline: bool = True,
    ) -> dict[str, Any]:
        """Send interactive input to a running pipe or PTY task.

        Args:
            task_id: Task identifier.
            text: UTF-8 text to send to the task's standard input.
            newline: Append one line feed when the text does not end with one.

        Returns:
            JSON-safe result payload.
        """
        clean_id = _normalize_task_id(task_id)
        if not clean_id:
            return {"ok": False, "error": "task_id is required"}
        if not isinstance(text, str):
            return {"ok": False, "error": "input must be a string"}
        if "\x00" in text:
            return {"ok": False, "error": "input must not contain NUL bytes"}
        payload_text = text
        if newline and payload_text and not payload_text.endswith("\n"):
            payload_text += "\n"
        if not payload_text:
            return {"ok": False, "error": "input is empty"}
        if len(payload_text) > MAX_INPUT_CHARS:
            return {"ok": False, "error": f"input exceeds {MAX_INPUT_CHARS} characters"}
        row = self._store.get(clean_id)
        if row is None:
            return {"ok": False, "error": "task not found", "task_id": clean_id}
        mode = row.get("input_mode") or "none"
        if mode == "none":
            return {
                "ok": False,
                "error": "task does not accept input (input_mode=none)",
                "task": self._summary(row),
            }
        if row["status"] != "running":
            return {
                "ok": False,
                "error": f"task is not running (status={row['status']})",
                "task": self._summary(row),
            }
        data = payload_text.encode("utf-8")
        # The descriptor is leased under self._lock and the blocking
        # select/write runs outside it, so a worker that closes the descriptor
        # and a new task that reuses the number cannot steal these bytes.
        lease = self._lease_input_descriptor(clean_id, mode)
        if lease is None:
            return {
                "ok": False,
                "error": "task input is not available",
                "task": self._summary(row),
            }
        try:
            written = self._write_leased(clean_id, mode, lease, data)
        except (OSError, ValueError) as exc:
            return {
                "ok": False,
                "error": f"cannot write input: {exc}",
                "task": self._summary(row),
            }
        if written is None or written <= 0:
            return {
                "ok": False,
                "error": "task did not accept input in time",
                "task": self._summary(row),
            }
        return {
            "ok": True,
            "task_id": clean_id,
            "input_mode": mode,
            "written": written,
            "task": self._summary(row),
        }

    def interrupt(self, task_id: object) -> dict[str, Any]:
        """Send an interrupt to a running interactive task.

        PTY tasks receive a terminal Ctrl-C byte. Pipe tasks receive SIGINT on
        their process group on POSIX platforms.

        Args:
            task_id: Task identifier.

        Returns:
            JSON-safe result payload.
        """
        clean_id = _normalize_task_id(task_id)
        if not clean_id:
            return {"ok": False, "error": "task_id is required"}
        process: subprocess.Popen[bytes] | None = None
        with self._lock:
            row = self._store.get(clean_id)
            if row is None:
                return {"ok": False, "error": "task not found", "task_id": clean_id}
            if row["status"] != "running":
                return {
                    "ok": False,
                    "error": f"task is not running (status={row['status']})",
                    "task": self._summary(row),
                }
            mode = row.get("input_mode") or "none"
            if mode == "none":
                return {
                    "ok": False,
                    "error": "task does not accept input (input_mode=none)",
                    "task": self._summary(row),
                }
            if mode == "pty":
                if self._pty_fds.get(clean_id) is None:
                    return {
                        "ok": False,
                        "error": "task input is not available",
                        "task": self._summary(row),
                    }
            else:
                if os.name != "posix":
                    return {
                        "ok": False,
                        "error": "pipe interrupt is only available on POSIX platforms",
                        "task": self._summary(row),
                    }
                process = self._active.get(clean_id)
                if process is None or process.poll() is not None:
                    return {
                        "ok": False,
                        "error": "task input is not available",
                        "task": self._summary(row),
                    }
        # The blocking OS work -- select + write for a PTY descriptor, killpg
        # for a pipe task -- runs outside self._lock so a descriptor that is
        # not writable for INPUT_WRITE_TIMEOUT_SECONDS cannot stall status or
        # cancel calls. The process was snapshotted above and the PTY
        # descriptor is leased under the lock, so a worker that closes it and a
        # new task that reuses the number cannot steal the Ctrl-C byte.
        if mode == "pty":
            lease = self._lease_input_descriptor(clean_id, mode)
            if lease is None:
                return {
                    "ok": False,
                    "error": "task input is not available",
                    "task": self._summary(row),
                }
            written = self._write_leased(clean_id, mode, lease, b"\x03")
            if written is None or written <= 0:
                return {
                    "ok": False,
                    "error": "task did not accept interrupt in time",
                    "task": self._summary(row),
                }
            return {
                "ok": True,
                "task_id": clean_id,
                "input_mode": mode,
                "interrupted": True,
                "task": self._summary(row),
            }
        if process is None:  # pragma: no cover - the locked block returns above
            return {
                "ok": False,
                "error": "task input is not available",
                "task": self._summary(row),
            }
        try:
            os.killpg(process.pid, signal.SIGINT)
        except (OSError, ProcessLookupError) as exc:
            return {
                "ok": False,
                "error": f"cannot interrupt task: {exc}",
                "task": self._summary(row),
            }
        return {
            "ok": True,
            "task_id": clean_id,
            "input_mode": mode,
            "interrupted": True,
            "task": self._summary(row),
        }

    def _current_input_fd(self, task_id: str, mode: str) -> int | None:
        """Return the registered stdin-side descriptor of one task.

        Must be called with ``self._lock`` held.

        Args:
            task_id: Task identifier.
            mode: Input mode of the task (``pty`` or ``pipe``).

        Returns:
            Registered descriptor number, or ``None`` when the task has none.
        """
        if mode == "pty":
            return self._pty_fds.get(task_id)
        process = self._active.get(task_id)
        stream = getattr(process, "stdin", None) if process is not None else None
        if stream is None:
            return None
        try:
            return stream.fileno()
        except (OSError, ValueError):
            return None

    def _lease_input_descriptor(self, task_id: str, mode: str) -> _DescriptorLease | None:
        """Lease the stdin-side descriptor of one task while holding the lock.

        The lookup and the duplication share one critical section, so the lease
        is always taken from a descriptor the worker still owns. The blocking
        select/write that follows runs outside ``self._lock``.

        Args:
            task_id: Task identifier.
            mode: Input mode of the task (``pty`` or ``pipe``).

        Returns:
            Descriptor lease, or ``None`` when the task has no usable
            descriptor.
        """
        with self._lock:
            fd = self._current_input_fd(task_id, mode)
            if fd is None:
                return None
            return _lease_descriptor(fd)

    def _write_leased(
        self,
        task_id: str,
        mode: str,
        lease: _DescriptorLease,
        data: bytes,
    ) -> int | None:
        """Write to a leased descriptor outside the lock, then release it.

        Args:
            task_id: Task identifier.
            mode: Input mode of the task (``pty`` or ``pipe``).
            lease: Lease taken by :meth:`_lease_input_descriptor`.
            data: Encoded payload.

        Returns:
            Number of bytes written, or ``None`` when the registration was
            reclaimed before the write or the descriptor accepted nothing
            within ``INPUT_WRITE_TIMEOUT_SECONDS``.
        """
        try:
            with self._lock:
                current = self._current_input_fd(task_id, mode) == lease.source_fd
            if not current or not lease.verify():
                # The task finished between the snapshot and the write: report
                # failure instead of sending bytes to a retired descriptor.
                return None
            return self._write_fd(lease.fd, data)
        finally:
            lease.close()

    @staticmethod
    def _write_fd(fd: int, data: bytes) -> int | None:
        """Write bytes to a non-blocking descriptor, waiting for writability.

        Windows ``select`` accepts sockets only, so waiting for a pipe to
        become writable falls back to polling there.

        Args:
            fd: Non-blocking write descriptor.
            data: Encoded payload.

        Returns:
            Number of bytes written, or ``None`` when nothing could be written
            before the timeout.
        """
        written = 0
        view = memoryview(data)
        deadline = time.monotonic() + INPUT_WRITE_TIMEOUT_SECONDS
        while view:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            if os.name == "nt":
                # ``select`` on Windows accepts sockets only, so a task
                # stdin pipe can never report writability there. Sleep
                # briefly and retry the write instead.
                time.sleep(min(WRITE_POLL_SECONDS, remaining))
            else:
                try:
                    _, ready, _ = select.select([], [fd], [], remaining)
                except (OSError, ValueError):
                    break
                if not ready:
                    continue
            try:
                count = os.write(fd, view)
            except BlockingIOError:
                continue
            except OSError:
                break
            if count <= 0:
                break
            written += count
            view = view[count:]
        if written <= 0:
            return None
        return written

    def shutdown(self) -> None:
        """Stop workers and terminate all tasks owned by this plugin instance."""
        self._shutdown.set()
        with self._lock:
            events = list(self._cancel_events.values())
            processes = list(self._active.values())
        for event in events:
            event.set()
        for process in processes:
            self._signal_terminate(process)
        deadline = time.monotonic() + 3.0
        for worker in self._workers:
            worker.join(timeout=max(0.0, deadline - time.monotonic()))
        with self._lock:
            remaining = [
                process
                for process in self._active.values()
                if process.poll() is None
            ]
        for process in remaining:
            self._signal_kill(process)
        deadline = time.monotonic() + 0.5
        for worker in self._workers:
            worker.join(timeout=max(0.0, deadline - time.monotonic()))
        self._store.cancel_unfinished("Plugin unloaded before the task completed.")

    def _normalize_timeout(self, value: object) -> int:
        """Validate one optional task timeout.

        Args:
            value: Caller-supplied timeout.

        Returns:
            Effective integer timeout in seconds.

        Raises:
            ValueError: If a non-empty value is not a valid integer range.
        """
        if value is None or value == 0:
            return self._default_timeout_seconds
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("timeout_seconds must be an integer")
        if int(value) != value:
            raise ValueError("timeout_seconds must be an integer")
        timeout = int(value)
        if timeout < 1 or timeout > MAX_TIMEOUT_SECONDS:
            raise ValueError(f"timeout_seconds must be between 1 and {MAX_TIMEOUT_SECONDS}")
        return timeout

    def _worker_loop(self) -> None:
        """Consume queued task IDs until the plugin shuts down."""
        while not self._shutdown.is_set():
            try:
                task_id = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                if task_id is not None and not self._shutdown.is_set():
                    self._run(task_id)
            finally:
                self._queue.task_done()

    def _run(self, task_id: str) -> None:
        """Execute one queued task while streaming its captured output.

        Args:
            task_id: Task identifier.
        """
        with self._lock:
            cancel_event = self._cancel_events.setdefault(task_id, threading.Event())
            if self._shutdown.is_set() or cancel_event.is_set():
                self._store.cancel_if_queued(task_id, "Cancelled before start.")
                self._cancel_events.pop(task_id, None)
                return
            if not self._store.mark_running(task_id):
                self._cancel_events.pop(task_id, None)
                return
            row = self._store.get(task_id)
        if row is None:
            return

        mode = row.get("input_mode") or "none"
        stdout_path, stderr_path = self._store.output_paths(task_id)
        process: subprocess.Popen[bytes] | None = None
        master_fd: int | None = None
        stdout_handle = None
        stderr_handle = None
        stdout_reader: threading.Thread | None = None
        stderr_reader: threading.Thread | None = None
        results: list[tuple[int, bool]] = [(0, False), (0, False)]
        try:
            stdout_handle = stdout_path.open("wb", buffering=0)
            stderr_handle = stderr_path.open("wb", buffering=0)
            if mode == "pty":
                process, master_fd = self._spawn_pty(row["command"], row["cwd"])
            else:
                process = self._spawn(
                    row["command"],
                    row["cwd"],
                    interactive=(mode == "pipe"),
                )
                if mode == "pipe" and process.stdin is not None:
                    try:
                        os.set_blocking(process.stdin.fileno(), False)
                    except (OSError, ValueError):
                        pass
            with self._lock:
                self._active[task_id] = process
                if master_fd is not None:
                    self._pty_fds[task_id] = master_fd
                self._store.set_pid(task_id, process.pid)
            stopped = False
            if self._shutdown.is_set() or cancel_event.is_set():
                stopped = True
                self._terminate_and_wait(process, grace=1.0)

            if master_fd is not None:
                stdout_reader = threading.Thread(
                    target=self._drain_pty,
                    args=(
                        master_fd,
                        stdout_handle,
                        self._max_output_bytes,
                        results,
                        0,
                    ),
                    name=f"angelus-async-task-{task_id}-pty",
                    daemon=True,
                )
            else:
                stdout_reader = threading.Thread(
                    target=self._drain_stream,
                    args=(
                        process.stdout,
                        stdout_handle,
                        self._max_output_bytes,
                        results,
                        0,
                    ),
                    name=f"angelus-async-task-{task_id}-stdout",
                    daemon=True,
                )
                stderr_reader = threading.Thread(
                    target=self._drain_stream,
                    args=(
                        process.stderr,
                        stderr_handle,
                        self._max_output_bytes,
                        results,
                        1,
                    ),
                    name=f"angelus-async-task-{task_id}-stderr",
                    daemon=True,
                )
            stdout_reader.start()
            if stderr_reader is not None:
                stderr_reader.start()

            timed_out = False
            started = time.monotonic()
            deadline = started + float(row["timeout_seconds"])
            while process.poll() is None:
                if self._shutdown.is_set() or cancel_event.is_set():
                    stopped = True
                    self._terminate_and_wait(process, grace=1.5)
                    break
                if time.monotonic() >= deadline:
                    timed_out = True
                    self._terminate_and_wait(process, grace=1.5)
                    break
                time.sleep(0.05)

            exit_code = process.returncode
            stdout_reader.join(timeout=5.0)
            if stderr_reader is not None:
                stderr_reader.join(timeout=5.0)
            if stopped or self._shutdown.is_set() or cancel_event.is_set():
                status = "cancelled"
                error = "Task was cancelled."
            elif timed_out:
                status = "timed_out"
                error = f"Task exceeded timeout of {row['timeout_seconds']} seconds."
            elif exit_code == 0:
                status = "succeeded"
                error = ""
            else:
                status = "failed"
                error = ""
            self._store.finish(
                task_id,
                status=status,
                exit_code=exit_code,
                error=error,
                stdout_bytes=results[0][0],
                stderr_bytes=results[1][0],
                stdout_truncated=results[0][1],
                stderr_truncated=results[1][1],
            )
        except Exception as exc:
            if process is not None and process.poll() is None:
                self._terminate_and_wait(process, grace=1.0)
            if stdout_reader is not None:
                stdout_reader.join(timeout=2.0)
            if stderr_reader is not None:
                stderr_reader.join(timeout=2.0)
            self._store.finish(
                task_id,
                status="failed",
                exit_code=process.returncode if process is not None else None,
                error=f"{type(exc).__name__}: {exc}",
                stdout_bytes=results[0][0],
                stderr_bytes=results[1][0],
                stdout_truncated=results[0][1],
                stderr_truncated=results[1][1],
            )
        finally:
            with self._lock:
                self._active.pop(task_id, None)
                self._cancel_events.pop(task_id, None)
                fd = self._pty_fds.pop(task_id, None)
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
            if process is not None and process.stdin is not None:
                try:
                    process.stdin.close()
                except (OSError, ValueError):
                    pass
            for handle in (stdout_handle, stderr_handle):
                if handle is not None:
                    try:
                        handle.close()
                    except OSError:
                        pass

    def _spawn(
        self,
        command: str,
        cwd: str,
        *,
        interactive: bool = False,
    ) -> subprocess.Popen[bytes]:
        """Start one shell subprocess in its own process group.

        Args:
            command: Command string executed by the system shell.
            cwd: Validated working directory.
            interactive: Whether stdin is a writable pipe instead of DEVNULL.

        Returns:
            Running subprocess with piped stdout and stderr.
        """
        options: dict[str, Any] = {
            "shell": True,
            "cwd": cwd,
            "stdin": subprocess.PIPE if interactive else subprocess.DEVNULL,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
        }
        if os.name == "nt":
            options["creationflags"] = getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
        else:
            options["start_new_session"] = True
        return subprocess.Popen(command, **options)

    def _spawn_pty(
        self,
        command: str,
        cwd: str,
    ) -> tuple[subprocess.Popen[bytes], int]:
        """Start one shell command attached to a POSIX pseudo terminal.

        Args:
            command: Command string executed by the system shell.
            cwd: Validated working directory.

        Returns:
            Running subprocess and its non-blocking PTY master descriptor.

        Raises:
            RuntimeError: If the platform has no POSIX PTY support.
        """
        if pty is None or fcntl is None or termios is None or struct is None:
            raise RuntimeError("PTY input mode is only available on POSIX platforms")
        master_fd, slave_fd = pty.openpty()
        try:
            try:
                fcntl.ioctl(
                    slave_fd,
                    termios.TIOCSWINSZ,
                    struct.pack("HHHH", PTY_ROWS, PTY_COLS, 0, 0),
                )
            except OSError:
                pass
            process = subprocess.Popen(
                command,
                shell=True,
                cwd=cwd,
                stdin=slave_fd,
                stdout=slave_fd,
                stderr=slave_fd,
                start_new_session=True,
                close_fds=True,
            )
        except Exception:
            try:
                os.close(master_fd)
            except OSError:
                pass
            raise
        finally:
            try:
                os.close(slave_fd)
            except OSError:
                pass
        os.set_blocking(master_fd, False)
        return process, master_fd

    @staticmethod
    def _persist_chunk(
        handle: Any,
        chunk: bytes,
        written: int,
        limit: int,
    ) -> tuple[int, bool]:
        """Persist one captured chunk and report whether it exceeded the cap.

        Args:
            handle: Output file opened for unbuffered writes.
            chunk: Bytes read from the process or PTY.
            written: Bytes persisted before this chunk.
            limit: Maximum bytes persisted for this stream.

        Returns:
            Updated byte count and whether this chunk was truncated.
        """
        if written >= limit:
            return written, True
        room = limit - written
        part = chunk[:room]
        if part:
            view = memoryview(part)
            while view:
                count = handle.write(view)
                if not count:
                    break
                written += count
                view = view[count:]
        return written, len(chunk) > room

    @staticmethod
    def _drain_stream(
        stream: Any,
        handle: Any,
        limit: int,
        results: list[tuple[int, bool]],
        index: int,
    ) -> None:
        """Drain one process pipe into a file up to a capture limit.

        Args:
            stream: Subprocess pipe stream.
            handle: Output file opened for unbuffered writes.
            limit: Maximum bytes persisted for this stream.
            results: Shared result list updated after the stream closes.
            index: Position in ``results`` (0 for stdout, 1 for stderr).
        """
        written = 0
        truncated = False
        try:
            fd = stream.fileno()
            while True:
                chunk = os.read(fd, STREAM_CHUNK_BYTES)
                if not chunk:
                    break
                written, extra = TaskService._persist_chunk(
                    handle, chunk, written, limit
                )
                truncated = truncated or extra
        except (OSError, ValueError):
            # ``ValueError`` means the worker closed the capture file after a
            # join timeout; the task is already finished, so drop the rest.
            pass
        finally:
            try:
                stream.close()
            except OSError:
                pass
            try:
                handle.close()
            except OSError:
                pass
            results[index] = (written, truncated)

    @staticmethod
    def _drain_pty(
        fd: int,
        handle: Any,
        limit: int,
        results: list[tuple[int, bool]],
        index: int,
    ) -> None:
        """Drain one PTY master descriptor into a file up to a capture limit.

        Args:
            fd: Non-blocking PTY master descriptor.
            handle: Output file opened for unbuffered writes.
            limit: Maximum bytes persisted for this stream.
            results: Shared result list updated after the descriptor closes.
            index: Position in ``results`` (0 for the merged PTY stream).
        """
        written = 0
        truncated = False
        try:
            while True:
                try:
                    ready, _, _ = select.select([fd], [], [], 0.2)
                except (OSError, ValueError):
                    break
                if not ready:
                    continue
                try:
                    chunk = os.read(fd, STREAM_CHUNK_BYTES)
                except BlockingIOError:
                    continue
                except OSError:
                    # Linux raises EIO once the child closes the slave side.
                    break
                if not chunk:
                    break
                written, extra = TaskService._persist_chunk(
                    handle, chunk, written, limit
                )
                truncated = truncated or extra
        except (OSError, ValueError):
            pass
        finally:
            try:
                handle.close()
            except OSError:
                pass
            results[index] = (written, truncated)

    @staticmethod
    def _signal_terminate(process: subprocess.Popen[bytes]) -> None:
        """Ask one process group to stop.

        Args:
            process: Running subprocess.
        """
        if process.poll() is not None:
            return
        if os.name == "nt":
            # Windows console children have no graceful stop: ``taskkill``
            # without ``/F`` only posts WM_CLOSE to GUI windows, and
            # ``Popen.terminate`` stops the shell while the real command keeps
            # running with its pipes open. Kill the whole tree instead.
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=2,
                    check=False,
                )
            except (OSError, subprocess.SubprocessError):
                pass
            try:
                process.kill()
            except OSError:
                pass
            return
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            try:
                process.terminate()
            except OSError:
                pass

    @staticmethod
    def _signal_kill(process: subprocess.Popen[bytes]) -> None:
        """Force one process group to stop.

        Args:
            process: Running subprocess.
        """
        if process.poll() is not None:
            return
        if os.name == "nt":
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=2,
                    check=False,
                )
            except (OSError, subprocess.SubprocessError):
                pass
            try:
                process.kill()
            except OSError:
                pass
            return
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            try:
                process.kill()
            except OSError:
                pass

    def _terminate_and_wait(
        self,
        process: subprocess.Popen[bytes],
        *,
        grace: float,
    ) -> None:
        """Terminate a process group, escalating to kill after a grace period.

        Args:
            process: Running subprocess.
            grace: Seconds to wait after SIGTERM before SIGKILL.
        """
        self._signal_terminate(process)
        deadline = time.monotonic() + grace
        while time.monotonic() < deadline:
            if process.poll() is not None:
                return
            time.sleep(0.05)
        self._signal_kill(process)
        try:
            process.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            pass

    @staticmethod
    def _summary(row: dict[str, Any]) -> dict[str, Any]:
        """Project one task row into a stable JSON summary.

        Args:
            row: SQLite task row.

        Returns:
            JSON-safe task summary without output text.
        """
        started_at = row.get("started_at")
        finished_at = row.get("finished_at")
        if started_at is not None:
            end = finished_at if finished_at is not None else time.time()
            duration = round(end - started_at, 3)
        else:
            duration = None
        return {
            "id": row["id"],
            "status": row["status"],
            "command": row["command"],
            "cwd": row["cwd"],
            "origin": row["origin"],
            "timeout_seconds": row["timeout_seconds"],
            "exit_code": row["exit_code"],
            "created_at": _utc_iso(row["created_at"]),
            "started_at": _utc_iso(started_at),
            "finished_at": _utc_iso(finished_at),
            "duration_seconds": duration,
            "error": row.get("error") or "",
            "cancel_requested": bool(row.get("cancel_requested")),
            "input_mode": row.get("input_mode") or "none",
        }


class AsyncTaskProvider:
    """Materialize the plugin's four namespaced Agent tools."""

    def __init__(self, plugin: "AsyncTaskPlugin") -> None:
        """Retain the owning plugin whose service handles each tool call.

        Args:
            plugin: Active async task plugin instance.
        """
        self._plugin = plugin

    def materialize(self, session_id: str, policy: object, role: str) -> list[Tool]:
        """Create the async task tools for coordinator and worker roles.

        Args:
            session_id: Owning Session identity; unused by the local runner.
            policy: Current host tool policy; enforced by the host.
            role: Receiving Agent role.

        Returns:
            Tool list for supported roles, otherwise an empty list.
        """
        if role not in {"coordinator", "worker"}:
            return []
        return [
            Tool(
                name="plugin.async-task.submit_task",
                description=(
                    "Submit a local shell command as a background task and "
                    "immediately return its task ID. Query the ID later with "
                    "task_status for status, exit code, stdout, and stderr."
                ),
                schemas=ToolSchema(
                    properties=[
                        ToolParameter(
                            "command",
                            "string",
                            "Local shell command to run in the background.",
                        ),
                        ToolParameter(
                            "cwd",
                            "string",
                            "Optional working directory; defaults to the Angelus process directory.",
                            False,
                        ),
                        ToolParameter(
                            "timeout_seconds",
                            "integer",
                            "Optional timeout from 1 to 86400 seconds; omit or pass 0 to use the plugin setting.",
                            False,
                        ),
                        ToolParameter(
                            "input_mode",
                            "string",
                            "Optional stdin mode: none (default), pipe for interactive stdin, pty for a POSIX pseudo terminal.",
                            False,
                            enum=list(INPUT_MODES),
                            default="none",
                        ),
                    ]
                ),
                handler=self._submit_task,
            ),
            Tool(
                name="plugin.async-task.task_status",
                description=(
                    "Query one background task by ID. Returns status, exit code, "
                    "timestamps, and captured stdout/stderr tails."
                ),
                schemas=ToolSchema(
                    properties=[
                        ToolParameter(
                            "task_id",
                            "string",
                            "Task ID returned by submit_task.",
                        ),
                        ToolParameter(
                            "max_output_chars",
                            "integer",
                            "Maximum characters returned per output stream.",
                            False,
                            default=DEFAULT_MAX_OUTPUT_CHARS,
                        ),
                    ]
                ),
                handler=self._task_status,
            ),
            Tool(
                name="plugin.async-task.write_input",
                description=(
                    "Send text to the standard input of a running task submitted "
                    "with input_mode=pipe or pty, for example gdb commands."
                ),
                schemas=ToolSchema(
                    properties=[
                        ToolParameter(
                            "task_id",
                            "string",
                            "Running task ID returned by submit_task.",
                        ),
                        ToolParameter(
                            "text",
                            "string",
                            "Text to send to the task's standard input.",
                        ),
                        ToolParameter(
                            "newline",
                            "boolean",
                            "Append a line feed when the text does not already end with one.",
                            False,
                            default=True,
                        ),
                    ]
                ),
                handler=self._write_input,
            ),
            Tool(
                name="plugin.async-task.list_tasks",
                description="List recent background tasks without their output contents.",
                schemas=ToolSchema(
                    properties=[
                        ToolParameter(
                            "limit",
                            "integer",
                            "Maximum task summaries to return, from 1 to 100.",
                            False,
                            default=20,
                        ),
                    ]
                ),
                handler=self._list_tasks,
            ),
            Tool(
                name="plugin.async-task.cancel_task",
                description=(
                    "Cancel a queued task or terminate a running task by ID."
                ),
                schemas=ToolSchema(
                    properties=[
                        ToolParameter(
                            "task_id",
                            "string",
                            "Task ID to cancel.",
                        ),
                    ]
                ),
                handler=self._cancel_task,
            ),
        ]

    def _submit_task(
        self,
        command: str,
        cwd: str = "",
        timeout_seconds: int = 0,
        input_mode: str = "none",
    ) -> str:
        """Enqueue one Agent-submitted task and return JSON text.

        Args:
            command: Local shell command.
            cwd: Optional working directory.
            timeout_seconds: Optional timeout; 0 uses the configured default.
            input_mode: Optional stdin mode (``none``, ``pipe`` or ``pty``).

        Returns:
            JSON result payload.
        """
        try:
            payload = self._plugin.service.submit(
                command,
                cwd,
                timeout_seconds,
                origin="agent",
                input_mode=input_mode,
            )
        except (RuntimeError, ValueError) as exc:
            payload = {"ok": False, "error": str(exc)}
        return _json(payload)

    def _write_input(
        self,
        task_id: str,
        text: str,
        newline: bool = True,
    ) -> str:
        """Send input to a running interactive task and return JSON text.

        Args:
            task_id: Running task ID.
            text: Text for the task's standard input.
            newline: Append a line feed when missing.

        Returns:
            JSON result payload.
        """
        return _json(
            self._plugin.service.write_input(task_id, text, newline=newline)
        )

    def _task_status(
        self,
        task_id: str,
        max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS,
    ) -> str:
        """Return one task status and output as JSON text.

        Args:
            task_id: Task ID.
            max_output_chars: Maximum characters returned per stream.

        Returns:
            JSON result payload.
        """
        return _json(self._plugin.service.status(task_id, max_output_chars))

    def _list_tasks(self, limit: int = 20) -> str:
        """Return recent task summaries as JSON text.

        Args:
            limit: Maximum summaries to return.

        Returns:
            JSON result payload.
        """
        return _json(self._plugin.service.list_tasks(limit))

    def _cancel_task(self, task_id: str) -> str:
        """Cancel or terminate one task and return JSON text.

        Args:
            task_id: Task ID.

        Returns:
            JSON result payload.
        """
        return _json(self._plugin.service.cancel(task_id))


class AsyncTaskPlugin:
    """Angelus tool plugin that hosts background command tasks."""

    def __init__(self) -> None:
        """Create an inactive plugin with no service until setup runs."""
        self._runtime: PluginRuntime | None = None
        self._service: TaskService | None = None

    @property
    def service(self) -> TaskService:
        """Return the active task service.

        Returns:
            Active service instance.

        Raises:
            RuntimeError: If the plugin is not currently set up.
        """
        if self._service is None:
            raise RuntimeError("async-task plugin is not active")
        return self._service

    def setup(self, runtime: PluginRuntime) -> None:
        """Create the task service and publish tools and user panels.

        Args:
            runtime: Host-owned plugin runtime.
        """
        state_path = Path(runtime.state_path)
        state_path.mkdir(parents=True, exist_ok=True)
        max_workers = _int_setting(runtime, "max_workers", 2, 1, 16)
        default_timeout = _int_setting(
            runtime,
            "default_timeout_seconds",
            DEFAULT_TIMEOUT_SECONDS,
            1,
            MAX_TIMEOUT_SECONDS,
        )
        max_output_bytes = _int_setting(
            runtime,
            "max_output_bytes",
            1_048_576,
            4096,
            16_777_216,
        )
        service = TaskService(
            state_path,
            max_workers=max_workers,
            default_timeout_seconds=default_timeout,
            max_output_bytes=max_output_bytes,
        )
        service.start()
        self._runtime = runtime
        self._service = service
        runtime.register_tool_provider(
            PluginToolContribution(
                provider=AsyncTaskProvider(self),
                categories=(
                    PluginToolCategory(
                        "tasks",
                        "Async tasks",
                        "Background local command submission and task inspection.",
                    ),
                ),
                definitions=(
                    PluginToolDefinition(
                        "submit_task",
                        "tasks",
                        "Submit background task",
                        "Submit one local command as a background task and receive a task ID.",
                        frozenset({"coordinator", "worker"}),
                    ),
                    PluginToolDefinition(
                        "task_status",
                        "tasks",
                        "Read task status",
                        "Query one task's state, exit code, stdout, and stderr by ID.",
                        frozenset({"coordinator", "worker"}),
                    ),
                    PluginToolDefinition(
                        "write_input",
                        "tasks",
                        "Send task input",
                        "Send text to the standard input of a running pipe or PTY task.",
                        frozenset({"coordinator", "worker"}),
                    ),
                    PluginToolDefinition(
                        "list_tasks",
                        "tasks",
                        "List tasks",
                        "List recent task summaries.",
                        frozenset({"coordinator", "worker"}),
                    ),
                    PluginToolDefinition(
                        "cancel_task",
                        "tasks",
                        "Cancel task",
                        "Cancel a queued task or terminate a running task.",
                        frozenset({"coordinator", "worker"}),
                    ),
                ),
            )
        )
        runtime.register_ui_action("console", self._ui_console)

    def teardown(self) -> None:
        """Terminate plugin-owned tasks and release the runtime reference."""
        service = self._service
        self._service = None
        self._runtime = None
        if service is not None:
            service.shutdown()

    def _ui_console(self, request: PluginUiActionRequest) -> PluginUiActionResult:
        """Dispatch one operation from the combined user panel.

        Args:
            request: Validated transient panel request with an ``operation``
                field and operation-specific fields.

        Returns:
            Host-renderable result for the selected operation.
        """
        operation = request.value("operation", "提交任务")
        if operation in {"提交任务", "submit"}:
            return self._ui_submit(request)
        if operation in {"查询任务", "status"}:
            return self._ui_status(request)
        if operation in {"任务列表", "list"}:
            return self._ui_list(request)
        if operation in {"取消任务", "cancel"}:
            return self._ui_cancel(request)
        if operation in {"写入输入", "input", "write_input"}:
            return self._ui_input(request)
        if operation in {"中断任务", "interrupt"}:
            return self._ui_interrupt(request)
        return PluginUiActionResult(
            "未知操作",
            f"不支持的操作：{operation}",
            "error",
        )

    def _ui_submit(self, request: PluginUiActionRequest) -> PluginUiActionResult:
        """Handle one user-submitted task from the declarative panel.

        Args:
            request: Validated transient panel request.

        Returns:
            Host-renderable result.
        """
        command = request.value("command", "")
        cwd = request.value("cwd", "")
        timeout = request.value("timeout_seconds", 0)
        input_mode = request.value("input_mode", "none")
        try:
            payload = self.service.submit(
                command,
                cwd,
                timeout,
                origin="user",
                input_mode=input_mode,
            )
        except (RuntimeError, ValueError) as exc:
            return PluginUiActionResult("提交失败", str(exc), "error")
        return PluginUiActionResult(
            "任务已提交",
            _pretty_json(payload),
            "success",
        )

    def _ui_status(self, request: PluginUiActionRequest) -> PluginUiActionResult:
        """Handle one user status query from the declarative panel.

        Args:
            request: Validated transient panel request.

        Returns:
            Host-renderable result with the task's output.
        """
        task_id = request.value("task_id", "")
        max_chars = request.value("max_output_chars", DEFAULT_MAX_OUTPUT_CHARS)
        payload = self.service.status(task_id, max_chars)
        if not payload.get("ok"):
            return PluginUiActionResult(
                "查询失败",
                _pretty_json(payload),
                "error",
            )
        status = payload["task"]["status"]
        if status == "succeeded":
            tone = "success"
        elif status in {"failed", "timed_out", "cancelled", "interrupted"}:
            tone = "error"
        else:
            tone = "info"
        return PluginUiActionResult(
            f"任务状态：{status}",
            _pretty_json(payload),
            tone,
        )

    def _ui_list(self, request: PluginUiActionRequest) -> PluginUiActionResult:
        """Handle one user task-list query from the declarative panel.

        Args:
            request: Validated transient panel request.

        Returns:
            Host-renderable list result.
        """
        limit = request.value("limit", 20)
        payload = self.service.list_tasks(limit)
        return PluginUiActionResult("任务列表", _pretty_json(payload), "info")

    def _ui_cancel(self, request: PluginUiActionRequest) -> PluginUiActionResult:
        """Handle one user cancellation request from the declarative panel.

        Args:
            request: Validated transient panel request.

        Returns:
            Host-renderable cancellation result.
        """
        task_id = request.value("task_id", "")
        payload = self.service.cancel(task_id)
        if not payload.get("ok"):
            return PluginUiActionResult("取消失败", _pretty_json(payload), "error")
        if payload.get("cancelled"):
            return PluginUiActionResult(
                "已请求取消",
                _pretty_json(payload),
                "success",
            )
        return PluginUiActionResult("任务未取消", _pretty_json(payload), "info")

    def _ui_input(self, request: PluginUiActionRequest) -> PluginUiActionResult:
        """Send one line of interactive input to a running task.

        Args:
            request: Validated transient panel request.

        Returns:
            Host-renderable result.
        """
        task_id = request.value("task_id", "")
        text = request.value("input", "")
        payload = self.service.write_input(task_id, text)
        if not payload.get("ok"):
            return PluginUiActionResult("输入未发送", _pretty_json(payload), "error")
        return PluginUiActionResult("输入已发送", _pretty_json(payload), "success")

    def _ui_interrupt(self, request: PluginUiActionRequest) -> PluginUiActionResult:
        """Send an interrupt to a running interactive task.

        Args:
            request: Validated transient panel request.

        Returns:
            Host-renderable result.
        """
        task_id = request.value("task_id", "")
        payload = self.service.interrupt(task_id)
        if not payload.get("ok"):
            return PluginUiActionResult("中断未发送", _pretty_json(payload), "error")
        return PluginUiActionResult("已发送中断", _pretty_json(payload), "success")


angelus_plugin = AsyncTaskPlugin()
