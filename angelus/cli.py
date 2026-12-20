"""Angelus command-line host for the same Core used by the HTTP API."""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Callable
import http.client
import importlib.util
import inspect
import json
import os
from pathlib import Path
import signal
import threading
import time
from typing import Any, NoReturn
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

# Kept as a module attribute so tests and alternate hosts can inject a
# lightweight core factory without importing the full composition root.
AngelusCore: Any = None

#: Path every Angelus HTTP host answers with runtime version metadata.
_VERSION_PATH = "/api/version"
#: Short reachability probes; an unreachable --attach host must fail promptly.
_ATTACH_PROBE_TIMEOUT = 1.0
_LOCAL_PROBE_TIMEOUT = 0.5
#: How long an embedded host may take to answer before the TUI gives up.
_READY_TIMEOUT = 10.0
_READY_POLL_INTERVAL = 0.1
_SERVER_JOIN_TIMEOUT = 5.0
_STARTING_HOST_HINT = "starting host…"
#: Message shown whenever the optional Textual/httpx dependency group is absent.
_MISSING_TUI_MESSAGE = 'TUI dependencies are unavailable: install with pip install "angelus[tui]"'

#: Local probes never consult environment proxies: an attached or embedded
#: Angelus host is always addressed directly.
_PROBE_OPENER = build_opener(ProxyHandler({}))

CoreFactory = Callable[[Path], Any]


def _parser() -> argparse.ArgumentParser:
    """Build the CLI without importing FastAPI or Uvicorn for local commands."""
    parser = argparse.ArgumentParser(prog="angelus", description="Angelus local agent control plane")
    configured_state_dir = os.environ.get("ANGELUS_STATE_DIR", "").strip()
    parser.add_argument(
        "--state-dir",
        type=Path,
        default=Path(configured_state_dir) if configured_state_dir else Path.cwd() / ".angelus-state",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    session = commands.add_parser("session", help="Create and inspect durable session workspaces")
    session_commands = session.add_subparsers(dest="session_command", required=True)
    session_commands.add_parser("list", help="List known sessions")
    create = session_commands.add_parser("create", help="Create an empty session workspace")
    create.add_argument("session_id", help="Stable session identifier")
    create.add_argument("name", help="Display name")
    create.add_argument("project_path", type=Path, help="Existing user project directory")

    web = commands.add_parser("web", help="Start the local Angelus HTTP API host")
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", default=8765, type=int)

    tui = commands.add_parser("tui", help="Open the terminal workbench (requires the tui extra)")
    tui.add_argument(
        "--attach",
        metavar="URL",
        default=None,
        help="Attach to an already running Angelus host, e.g. http://127.0.0.1:8765",
    )
    tui.add_argument("--host", default="127.0.0.1", help="Host for the embedded Angelus HTTP server")
    tui.add_argument("--port", default=8765, type=int, help="Port for the embedded Angelus HTTP server")
    tui.add_argument("--session", metavar="SESSION", default=None, help="Session id selected at launch")
    return parser


def _cmd_session(args: argparse.Namespace, core: Any) -> int:
    """Run the durable workspace-only session commands."""
    if args.session_command == "list":
        for workspace in core.session_service.list():
            print(f"{workspace.session_id}\t{workspace.name}\t{workspace.project_path}")
        return 0
    workspace = core.session_service.create(args.session_id, args.name, args.project_path)
    print(f"Created session {workspace.name} ({workspace.session_id})")
    return 0


def _cmd_session_list(state_dir: Path) -> int:
    """List durable sessions without constructing the full application core."""
    from .modules.workspace_module import WorkspaceCatalog

    state_root = state_dir.expanduser().resolve()
    catalog = WorkspaceCatalog(state_root / "workspaces.json")
    if state_root == (Path.cwd() / ".angelus-state").resolve():
        catalog.import_legacy_sessions(
            Path.cwd() / "workspace" / "sessions.json",
            state_root / "sessions",
        )
    for workspace in catalog.list():
        print(f"{workspace.session_id}\t{workspace.name}\t{workspace.project_path}")
    return 0


def _build_web_app(core: Any) -> Any:
    """Build the FastAPI host application for one already-constructed core."""
    from fastapi import FastAPI

    from .api import include_api_routes

    app = FastAPI(title="Angelus")
    include_api_routes(app, core)
    return app


def _cmd_web(args: argparse.Namespace, core: Any) -> NoReturn:
    """Run an HTTP host whose routes use exactly the supplied core instance."""
    try:
        import uvicorn

        app = _build_web_app(core)
    except ImportError as exc:
        raise SystemExit(f"web dependencies are unavailable: {exc}") from exc

    class AngelusServer(uvicorn.Server):
        """Keep Uvicorn's exit policy while notifying the Angelus core first."""

        def handle_exit(self, sig: int, frame: object) -> None:
            """Force-stop active executions before Uvicorn begins ASGI exit."""
            if sig == signal.SIGINT:
                core.receive_sigint()
            super().handle_exit(sig, frame)

    config = uvicorn.Config(app, host=args.host, port=args.port)
    try:
        AngelusServer(config).run()
    except KeyboardInterrupt:
        # Python 3.14's asyncio.Runner re-raises the SIGINT that Uvicorn has
        # already handled after the ASGI shutdown sequence completed.  At this
        # boundary it denotes a normal interactive server exit, not a failed
        # Angelus attempt; ``core.shutdown`` has already run via lifespan.
        pass
    raise SystemExit(0)


def _load_core_class() -> Any:
    """Resolve the composition root lazily unless a host injected one."""
    if AngelusCore is not None:
        return AngelusCore
    from .core import AngelusCore as CoreClass

    return CoreClass


def _new_core(state_dir: Path) -> Any:
    """Construct a local core; only commands that own the state dir call this."""
    return _load_core_class()(state_root=state_dir)


def _textual_available() -> bool:
    """Return whether the optional Textual dependency can be imported."""
    try:
        return importlib.util.find_spec("textual") is not None
    except (ImportError, ValueError):
        return False


def _probe_version(base_url: str, timeout: float) -> bool:
    """Return whether ``GET {base_url}/api/version`` answers as an Angelus host."""
    try:
        request = Request(f"{base_url}{_VERSION_PATH}", headers={"Accept": "application/json"})
        with _PROBE_OPENER.open(request, timeout=timeout) as response:
            status = getattr(response, "status", None)
            if status is None:
                status = response.getcode()
            if status != 200:
                return False
            payload = json.loads(response.read(65536).decode("utf-8"))
    except (OSError, ValueError, http.client.HTTPException):
        return False
    return isinstance(payload, dict) and "angelus_version" in payload


def _attach_base_url(value: str) -> str:
    """Normalize one ``--attach`` URL and reject values that cannot be probed."""
    base_url = value.strip().rstrip("/")
    parts = urlsplit(base_url)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise SystemExit(f"invalid --attach URL: {value!r} (expected http://host:port)")
    return base_url


def _local_base_url(host: str, port: int) -> str:
    """Build the client base URL for an embedded or already-running local host."""
    connect_host = "127.0.0.1" if host in {"0.0.0.0", "::", "[::]"} else host
    if ":" in connect_host and not connect_host.startswith("["):
        connect_host = f"[{connect_host}]"
    return f"http://{connect_host}:{port}"


def _wait_until_ready(base_url: str, *, timeout: float) -> bool:
    """Poll ``GET /api/version`` until an embedded host answers or time runs out."""
    deadline = time.monotonic() + timeout
    while True:
        if _probe_version(base_url, _LOCAL_PROBE_TIMEOUT):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(_READY_POLL_INTERVAL)


def _close_client(client: object) -> None:
    """Best-effort close for a transport the TUI never took ownership of."""
    aclose = getattr(client, "aclose", None)
    if not callable(aclose):
        return
    try:
        result = aclose()
    except Exception:
        return
    if not inspect.isawaitable(result):
        return
    try:
        asyncio.run(result)
    except Exception:
        close = getattr(result, "close", None)
        if callable(close):
            close()




def _cmd_tui(args: argparse.Namespace, *, core_factory: CoreFactory | None = None) -> int:
    """Open the Textual workbench against an existing or embedded Angelus host."""
    if not _textual_available():
        raise SystemExit(_MISSING_TUI_MESSAGE)

    session_id = (args.session or "").strip() or None
    attach = None if args.attach is None else args.attach.strip()
    if attach is not None:
        # Attaching to another process's state dir must not touch local state,
        # so this path never constructs an ``AngelusCore``.
        base_url = _attach_base_url(attach)
        if not _probe_version(base_url, _ATTACH_PROBE_TIMEOUT):
            raise SystemExit(
                f"cannot reach Angelus at {base_url}: GET {base_url}{_VERSION_PATH} failed; "
                "start `angelus web` or check the --attach URL"
            )
        return _run_tui_client(base_url, session_id)

    base_url = _local_base_url(args.host, args.port)
    if _probe_version(base_url, _LOCAL_PROBE_TIMEOUT):
        return _run_tui_client(base_url, session_id)
    return _run_embedded_tui(args, base_url, session_id, core_factory=core_factory or _new_core)


def main(argv: list[str] | None = None) -> int:
    """Parse one command and delegate all stateful work to ``AngelusCore``."""
    args = _parser().parse_args(argv)
    if args.command == "tui":
        # ``tui`` builds its own core lazily, and only when it hosts the API.
        return _cmd_tui(args)
    if args.command == "session" and args.session_command == "list":
        # Listing durable workspaces needs only the catalog, not a live core.
        return _cmd_session_list(args.state_dir)
    core = _new_core(args.state_dir)
    if args.command == "session":
        return _cmd_session(args, core)
    if args.command == "web":
        _cmd_web(args, core)
    raise AssertionError(f"unknown command: {args.command}")


class _EmbeddedHost:
    """Own one local HTTP host in a daemon thread without blocking the TUI.

    The TUI is mounted immediately and displays ``starting host…`` while this
    thread constructs the core, builds the FastAPI app and starts Uvicorn.
    ``error`` reports fatal construction/startup failures for the app's
    bootstrap retry loop.
    """

    def __init__(
        self,
        *,
        host: str,
        port: int,
        state_dir: Path,
        core_factory: CoreFactory,
    ) -> None:
        self.host = host
        self.port = port
        self.state_dir = state_dir
        self._core_factory = core_factory
        self.core: Any = None
        self.server: Any = None
        self.thread: threading.Thread | None = None
        self.error: str | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._core_shutdown = False

    def start(self) -> None:
        """Start the daemon host thread and return immediately."""
        self.thread = threading.Thread(
            target=self._run, name="angelus-tui-web", daemon=True
        )
        self.thread.start()

    def _shutdown_core(self, core: Any) -> None:
        if core is None:
            return
        with self._lock:
            if self._core_shutdown:
                return
            self._core_shutdown = True
        try:
            core.shutdown()
        except Exception:
            pass

    def _run(self) -> None:
        core: Any = None
        try:
            import uvicorn

            core = self._core_factory(self.state_dir)
            with self._lock:
                self.core = core
            if self._stop.is_set():
                return
            app = _build_web_app(core)
            config = uvicorn.Config(
                app, host=self.host, port=self.port, log_level="warning"
            )
            server = uvicorn.Server(config)
            # Uvicorn only listens for signals on the main thread.  Older
            # releases expose ``install_signal_handlers``; neutralise it so
            # this daemon thread never steals Ctrl+C from the Textual app.
            if hasattr(server, "install_signal_handlers"):
                server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
            with self._lock:
                self.server = server
            if self._stop.is_set():
                server.should_exit = True
            server.run()
            if not self._stop.is_set():
                # Real Uvicorn sets ``started`` only after its startup phase.
                # A clean return without a successful start usually means the
                # bind failed (for example, the port is already occupied).
                started = getattr(server, "started", None)
                if started is False:
                    message = (
                        f"could not listen on {self.host}:{self.port} "
                        "(port may be in use)"
                    )
                else:
                    message = "embedded host exited unexpectedly"
                with self._lock:
                    self.error = message
        except BaseException as exc:  # noqa: BLE001 - report every fatal error
            if self._stop.is_set() and isinstance(exc, (KeyboardInterrupt, SystemExit)):
                return
            message = str(exc).strip() or type(exc).__name__
            if isinstance(exc, ImportError):
                message = f"web dependencies are unavailable: {message}"
            with self._lock:
                self.error = message
        finally:
            self._shutdown_core(core)

    def stop(self) -> None:
        """Ask Uvicorn to exit, join the host thread and shut the core down."""
        self._stop.set()
        with self._lock:
            server = self.server
        if server is not None:
            try:
                server.should_exit = True
            except Exception:
                pass
        thread = self.thread
        if thread is not None:
            thread.join(timeout=_SERVER_JOIN_TIMEOUT)


def _run_tui_client(
    base_url: str,
    session_id: str | None,
    *,
    startup_hint: str = "",
    startup_timeout: float = 0.0,
    host_error: Callable[[], str | None] | None = None,
) -> int:
    """Run the Textual workbench against one Angelus HTTP host."""
    try:
        from .tui.client import HttpBackendClient
        from .tui.app import run_tui
    except ImportError as exc:
        raise SystemExit(_MISSING_TUI_MESSAGE) from exc

    client = HttpBackendClient(base_url)
    kwargs: dict[str, Any] = {}
    if startup_hint:
        kwargs["startup_hint"] = startup_hint
    if startup_timeout:
        kwargs["startup_timeout"] = startup_timeout
    if host_error is not None:
        kwargs["host_error"] = host_error
    try:
        return run_tui(client, session_id=session_id, **kwargs)
    except BaseException:
        # ``run_tui`` owns the client once the Textual app mounts and closes it
        # on unmount; if it fails before that point the transport would leak.
        _close_client(client)
        raise


def _run_embedded_tui(
    args: argparse.Namespace,
    base_url: str,
    session_id: str | None,
    *,
    core_factory: CoreFactory,
) -> int:
    """Own one local HTTP host in a daemon thread for the lifetime of the TUI."""
    try:
        import uvicorn  # noqa: F401 - fail early when web extras are absent
    except ImportError as exc:
        raise SystemExit(f"web dependencies are unavailable: {exc}") from exc

    host = _EmbeddedHost(
        host=args.host,
        port=args.port,
        state_dir=args.state_dir,
        core_factory=core_factory,
    )
    host.start()
    try:
        return _run_tui_client(
            base_url,
            session_id,
            startup_hint=_STARTING_HOST_HINT,
            startup_timeout=_READY_TIMEOUT,
            host_error=lambda: host.error,
        )
    finally:
        host.stop()



if __name__ == "__main__":
    main()
