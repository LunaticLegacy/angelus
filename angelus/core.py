"""Composition root for the new Angelus execution backend."""

from __future__ import annotations

import json
import sqlite3

import os
from pathlib import Path
import sys
import threading
import time

from .modules.session_module import SessionHandler
from .modules.execution_module import SigintSupervisor
from .modules.execution_module.reconcile import reconcile_startup_attempts
from .modules.workspace_module import WorkspaceCatalog
from .modules.conversation_module import ConversationStore
from .modules.application_module import ExecutionService, SessionArchiveService, SessionService, SettingsService, SwarmGraphService
from .modules.application_module.project_service import ProjectAccess, ProjectService
from .modules.application_module.context_provider import workspace_context_registration
from .modules.context_module import ContextProviderRegistry
from .modules.console_module import ConsoleProjectionService, plan_context_registration
from .modules.console_module.tool_provider import console_tool_registration
from .modules.connector_module import ConnectorStore, ProviderCatalog
from .modules.settings_module import RunProfileStore
from .modules.settings_module.session_preferences import SessionPreferenceStore
from .modules.tool_module import ToolRegistry, runtime_tool_registration
from .modules.knowledge_module import (
    KnowledgeInjectionService,
    knowledge_context_registration,
    knowledge_tool_registration,
)
from .modules.mcp_module import MCPService, mcp_tool_registration
from .modules.context_version_module import context_version_tool_registration
from .modules.session_memory_module import session_memory_tool_registration
from .modules.note_module import note_context_registration, note_tool_registration
from .modules.attachment_module.tool_provider import image_tool_registration
from .modules.file_module import file_tool_registration
from .modules.plugin_module import PluginManager
from .modules.external_agent_hub_module import CodexAppServerAdapter, ExternalAgentAdapterRegistry, ExternalAgentHubService, ExternalAgentHubStore, SessionContextExchangeService
from .modules.external_agent_hub_module.adapters import ClaudeSdkAdapter, CozeExternalAgentAdapter, OpenCodeExternalAgentAdapter, UnavailableExternalAgentFacade, WorkBuddyExternalAgentAdapter


def _bundled_plugin_root() -> Path:
    """Resolve the read-only plugin root shipped inside a desktop sidecar."""
    override = os.environ.get("ANGELUS_BUNDLED_PLUGIN_ROOT", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return (Path(__file__).resolve().parent.parent / "plugins").resolve()


def _managed_plugin_root(state_root: Path) -> Path | None:
    """Resolve an explicit portable plugin directory when the host supplies it."""
    override = os.environ.get("ANGELUS_PLUGIN_DIR", "").strip()
    return Path(override).expanduser().resolve() if override else None


def _development_plugin_root() -> Path:
    """Resolve the repository plugin source, or an inert root in releases."""
    if os.environ.get("ANGELUS_DISABLE_DEVELOPMENT_PLUGINS") == "1":
        return Path.cwd() / ".angelus-no-development-plugins"
    bundled = os.environ.get("ANGELUS_BUNDLED_PLUGIN_ROOT", "").strip()
    if bundled:
        return Path(bundled).expanduser().resolve()
    return Path.cwd() / "plugins"


class AngelusCore:
    """Compose the one process-local Angelus application.

    It provides object ownership, never request handling: API/CLI adapters
    use its services, while a :class:`Session` remains the owner of its own
    AgentSwarm and execution boundary.  Stores are process-wide authorities
    for durable configuration and history, not caches duplicated by routes.

    Args:
        sessions: Optional session registry, useful for tests or alternate
            hosts that supply their own session lifecycle implementation.
    """

    def __init__(
        self,
        *,
        state_root: Path | None = None,
        sessions: SessionHandler | None = None,
    ) -> None:
        """Create one isolated application backend composition root.

        Args:
            state_root: Directory for all new Angelus-owned durable state.
                ``None`` selects ``.angelus-state`` in the current directory.
            sessions: Optional prebuilt aggregate registry, mainly for tests
                and alternate hosts.  Existing sessions are rehydrated into it.
        """
        # Root of new state only; never a user project directory.  Hosts may
        # provide the explicit constructor value, otherwise honor the same
        # environment override used by the CLI/desktop sidecar.
        configured_state_dir = os.environ.get("ANGELUS_STATE_DIR", "").strip()
        default_state_root = (
            Path(configured_state_dir)
            if configured_state_dir
            else Path.cwd() / ".angelus-state"
        )
        self.state_root = (state_root or default_state_root).resolve()
        # Process-local registry.  Each value is a complete Session aggregate.
        self.sessions = sessions or SessionHandler()
        # Durable list of selectable Sessions and their user project bindings.
        self.workspaces = WorkspaceCatalog(self.state_root / "workspaces.json")
        self.project_access = ProjectAccess(self.workspaces, self.state_root)
        # Read/delete bridge for pre-refactor session archives; it is not a
        # write target for new state.
        self.legacy_workspace_index = Path.cwd() / "workspace" / "sessions.json"
        default_state_root = (Path.cwd() / ".angelus-state").resolve()
        if self.state_root == default_state_root:
            self.workspaces.import_legacy_sessions(
                self.legacy_workspace_index,
                self.state_root / "sessions",
            )
        # A hard kill never runs the SIGINT supervisor, so an attempt can stay
        # "running" on disk after its process died. Reconcile those manifests
        # against each Session's authoritative trace before any new run starts.
        reconciliation=reconcile_startup_attempts(self.state_root)
        interrupted_ids=reconciliation.interrupted
        if interrupted_ids:
            from llmfetcher.context_handlers.durable import DurableContextStore, is_durable_pointer
            for checkpoint in (self.state_root / 'sessions').glob('*/agents/*/context.json'):
                try:
                    pointer=json.loads(checkpoint.read_text(encoding='utf-8'))
                    if not isinstance(pointer,dict):
                        raise ValueError('context pointer must be an object')
                    if is_durable_pointer(pointer):
                        DurableContextStore.from_pointer(checkpoint,pointer).reconcile(interrupted_ids)
                    elif 'format' in pointer:
                        raise ValueError('unsupported context pointer version')
                except (OSError,sqlite3.Error,ValueError) as exc:
                    # Corrupt contexts remain isolated to this Session with a
                    # visible diagnostic; startup never replaces them with
                    # empty state or blocks healthy Sessions.
                    print(
                        f"Angelus: startup context reconciliation isolated {checkpoint}: "
                        f"{type(exc).__name__}: {exc}",
                        file=sys.stderr,
                        flush=True,
                    )
                    continue
        # Runtime discovery only; this catalog neither stores secrets nor
        # configures an Agent.
        self.providers = ProviderCatalog()
        # Global connector metadata and their separate secret documents.
        self.connectors = ConnectorStore(self.state_root)
        # Global defaults plus Session-local future-run profile overrides.
        self.run_profiles = RunProfileStore(self.state_root)
        self.session_preferences = SessionPreferenceStore(self.state_root)
        # llmfetcher's web-search tool otherwise defaults to the process cwd,
        # which is the disposable extracted runtime in a packaged release.
        # Pin its settings and usage database beside Angelus' durable state.
        try:
            from llmfetcher.tools.obscura_tools import configure_web_search_store

            configure_web_search_store(self.state_root / "settings" / "agent-console.sqlite3")
        except ImportError:
            # The optional search tool is not required for the core backend.
            pass
        # Sole process-wide directory of capability definitions and runtime
        # materializers. Domain modules register providers once at startup.
        self.knowledge_injection = KnowledgeInjectionService(self.state_root)
        self.tool_registry = ToolRegistry()
        self.tool_registry.register(console_tool_registration(self))
        self.tool_registry.register(runtime_tool_registration(self))
        self.tool_registry.register(knowledge_tool_registration(self))
        self.mcp_service = MCPService(self)
        self.tool_registry.register(mcp_tool_registration(self.mcp_service))
        self.tool_registry.register(context_version_tool_registration(self))
        self.tool_registry.register(session_memory_tool_registration(self))
        self.tool_registry.register(note_tool_registration(self))
        self.tool_registry.register(image_tool_registration(self))
        self.tool_registry.register(file_tool_registration(self))
        # Sole process-wide registry of module-owned Composer sources.
        # Modules register once here; each Agent materializes its own
        # instances, gated by its role and effective Tool grants.
        self.context_registry = ContextProviderRegistry()
        self.context_registry.register(workspace_context_registration())
        self.context_registry.register(note_context_registration(self.state_root, self.project_access))
        self.context_registry.register(plan_context_registration())
        self.context_registry.register(knowledge_context_registration(self.knowledge_injection))
        # Plugins can only extend the application through this same ToolRegistry.
        self.plugin_manager = PluginManager(
            self.state_root,
            self.tool_registry,
            _development_plugin_root(),
            _managed_plugin_root(self.state_root),
        )
        self.plugin_manager.restore_enabled()
        # External Agent definitions are global durable metadata. Phase-two
        # adapters permit only health/capability/session inspection; their
        # defaults never dispatch a remote run or read connector secrets.
        external_adapters = ExternalAgentAdapterRegistry()
        external_adapters.register(CodexAppServerAdapter())
        external_adapters.register(ClaudeSdkAdapter())
        external_adapters.register(CozeExternalAgentAdapter(UnavailableExternalAgentFacade("Coze")))
        external_adapters.register(OpenCodeExternalAgentAdapter(UnavailableExternalAgentFacade("OpenCode")))
        external_adapters.register(WorkBuddyExternalAgentAdapter(UnavailableExternalAgentFacade("WorkBuddy")))
        self.external_agent_hub = ExternalAgentHubService(ExternalAgentHubStore(self.state_root), external_adapters)
        # Legacy transcript reader/remover during the conversation migration.
        self.conversations = ConversationStore(Path.cwd() / "workspace")
        for workspace in self.workspaces.list():
            if not self.sessions.exists(workspace.session_id):
                self.sessions.create(
                    workspace.session_id,
                    execution_root=workspace.state_path,
                )
        # Application use cases: adapters call these rather than mutating a
        # store or Session aggregate directly.
        self.session_service = SessionService(self)
        self.session_archive = SessionArchiveService(self)
        self.project_service = ProjectService(self, access=self.project_access)
        self.swarm_graph = SwarmGraphService(self)
        self.execution_service = ExecutionService(self)
        self.settings_service = SettingsService(self)
        self.console_service = ConsoleProjectionService(self)
        # Portable external-context exchange delegates Session reads and writes
        # through this core; it owns no shadow transcript store.
        self.context_exchange_service = SessionContextExchangeService(self)
        # SIGINT coordinator obtains live attempts from Session ownership.
        self.sigint = SigintSupervisor(self.sessions.live_attempts)
        # Event used to stop the helper thread that drains signal requests.
        self._signal_loop_stop = threading.Event()
        # Daemon helper; created only after handlers are installed.
        self._signal_loop: threading.Thread | None = None
        # Serializes first Ctrl+C receipt with orderly host shutdown.
        self._shutdown_lock = threading.RLock()
        # Immutable snapshot of attempts selected by the first Ctrl+C.
        self._sigint_attempts: tuple = ()
        # Makes repeated Ctrl+C idempotent instead of reissuing cancellation.
        self._sigint_received = False
        # Ensures the terminal completion line appears exactly once.
        self._shutdown_reported = False
        self._shutdown_complete = False

    def install_signal_handlers(self) -> None:
        """Install SIGINT receipt and start a non-blocking drain helper.

        This must be invoked by the host main thread because Python signal
        registration is main-thread-only.  The helper only drains queued work;
        it never replaces Uvicorn's own lifecycle handling.
        """
        self.sigint.install()
        if self._signal_loop is None or not self._signal_loop.is_alive():
            self._signal_loop_stop.clear()
            self._signal_loop = threading.Thread(
                target=self._drain_signal_loop,
                name="angelus-signal-drain",
                daemon=True,
            )
            self._signal_loop.start()

    def drain_signals(self) -> bool:
        """Force-stop pending attempts outside the Python signal handler.

        Returns:
            ``True`` when a queued signal request was consumed.
        """
        return self.sigint.drain()

    def receive_sigint(self) -> None:
        """Announce Ctrl+C and immediately force-stop every current attempt.

        The ASGI host calls this from its own SIGINT handler before it begins
        shutdown.  It intentionally does not wait there: Uvicorn must first
        transition into its shutdown lifecycle, whose ``shutdown`` hook calls
        :meth:`shutdown` to await completion and persist any interruption.
        """
        with self._shutdown_lock:
            if self._sigint_received:
                return
            self._sigint_received = True
            print(
                "\nAngelus: received Ctrl+C; force-stopping active executions and persisting state...",
                file=sys.stderr,
                flush=True,
            )
            self._sigint_attempts = self.sigint.request_force_stop_all(reason="sigint")

    def shutdown(self) -> None:
        """Durably stop live attempts before releasing host resources.

        This method is deliberately synchronous.  ASGI hosts call it from
        their shutdown lifecycle after receiving Ctrl+C, so every attempt gets
        one bounded force-stop and checkpoint/journal opportunity before the
        server process is allowed to leave.
        """
        with self._shutdown_lock:
            if self._shutdown_complete:
                return
            started = time.monotonic()
            if self._sigint_received:
                attempts = self._sigint_attempts
                reason = "sigint"
            else:
                attempts = self.sigint.request_force_stop_all(reason="host_shutdown")
                reason = "host_shutdown"
        self.sigint.wait_for_stop_all(attempts, reason=reason)
        print(
            f"Angelus: execution shutdown phase complete ({time.monotonic() - started:.2f}s); closing MCP transports...",
            file=sys.stderr,
            flush=True,
        )
        with self._shutdown_lock:
            if self._sigint_received and not self._shutdown_reported:
                print(
                    "Angelus: execution shutdown state persisted; exiting.",
                    file=sys.stderr,
                    flush=True,
                )
                self._shutdown_reported = True
        self._signal_loop_stop.set()
        if self._signal_loop is not None:
            self._signal_loop.join(timeout=1)
        self.sigint.restore()
        try:
            self.mcp_service.close(timeout=5.0)
        except Exception as exc:
            print(
                f"Angelus: MCP shutdown reported {type(exc).__name__}: {exc}; continuing exit.",
                file=sys.stderr,
                flush=True,
            )
        finally:
            with self._shutdown_lock:
                self._shutdown_complete = True
            print(
                f"Angelus: shutdown complete ({time.monotonic() - started:.2f}s).",
                file=sys.stderr,
                flush=True,
            )

    def _drain_signal_loop(self) -> None:
        """Poll the signal supervisor until shutdown requests this daemon exit.

        The short wait bounds CTRL+C-to-force-stop latency while avoiding a
        busy loop.  Actual checkpoint and journal writes remain in the
        supervisor, outside the interpreter's signal callback.
        """
        while not self._signal_loop_stop.wait(0.05):
            self.drain_signals()
