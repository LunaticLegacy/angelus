"""Controlled plugin discovery, loading, settings, and static asset access."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
import importlib.util
from pathlib import Path
import sys
import threading
from types import ModuleType
from typing import TYPE_CHECKING, Protocol

from ..knowledge_module.retrieval import RetrievalService
from ..tool_module import ToolCategory, ToolDefinition, ToolProviderRegistration, ToolRegistry
from .manifest import ManifestError, load_manifest
from .models import (
    PluginManifest,
    PluginPanel,
    PluginPanelField,
    PluginPermission,
    PluginRecord,
    PluginRuntime,
    PluginSettingField,
    PluginSettingScalar,
    PluginSettingValue,
    PluginToolContribution,
    PluginContextContribution,
    PluginUiActionRegistration,
    PluginUiActionRequest,
    PluginUiActionResult,
)
from .store import PluginStore
from llmfetcher.context_handlers import ContextProvider

if TYPE_CHECKING:
    from ..session_module import Session
    from ..tool_module import ToolPolicy
    from llmfetcher import Tool


class PluginEntrypoint(Protocol):
    """Minimal executable plugin lifecycle expected by the host."""

    def setup(self, runtime: PluginRuntime) -> None:
        """Register contributions using the supplied constrained runtime.

        Args:
            runtime: Host-owned registration and settings context.

        Returns:
            None.
        """

    def teardown(self) -> None:
        """Release plugin-owned process resources before removal.

        Returns:
            None.
        """


@dataclass(frozen=True)
class DiscoveredPlugin:
    """A manifest-validated package that has not necessarily been registered.

    Attributes:
        manifest: Declarative package metadata discovered without importing code.
        package_path: Resolved package directory.
        error: User-safe reason for an invalid package, if present.
    """

    manifest: PluginManifest | None
    package_path: Path
    error: str = ""


@dataclass
class LoadedPlugin:
    """In-process runtime state for an explicitly enabled plugin.

    Attributes:
        manifest: Validated declarative metadata.
        record: Durable approval/configuration state.
        module_name: Unique import namespace to remove at unload.
        entrypoint: Optional executable plugin object for tool plugins.
        provider_ids: Registry provider IDs published by setup.
        ui_actions: Registered transient UI action handlers.
    """

    manifest: PluginManifest
    record: PluginRecord
    module_name: str = ""
    entrypoint: PluginEntrypoint | None = None
    provider_ids: tuple[str, ...] = ()
    context_contributions: tuple[PluginContextContribution, ...] = ()
    ui_actions: tuple[PluginUiActionRegistration, ...] = ()


@dataclass(frozen=True)
class _PreparedPlugin:
    """A plugin whose package code already ran but published nothing yet.

    Attributes:
        manifest: Validated package declaration.
        record: Persisted approval and settings state.
        module_name: Import namespace to purge at unload, empty for declarative
            packages that never execute package code.
        entrypoint: Optional executable plugin object for tool plugins.
        contributions: Tool contributions staged by ``setup``.
        context_contributions: Context blocks staged by ``setup``.
        ui_actions: Validated transient panel action handlers.
    """

    manifest: PluginManifest
    record: PluginRecord
    module_name: str = ""
    entrypoint: PluginEntrypoint | None = None
    contributions: tuple[PluginToolContribution, ...] = ()
    context_contributions: tuple[PluginContextContribution, ...] = ()
    ui_actions: tuple[PluginUiActionRegistration, ...] = ()


@dataclass
class _PluginJob:
    """One in-flight plugin lifecycle transition.

    Attributes:
        state: ``loading`` or ``unloading`` while package code runs unlocked.
        owner: Thread ident that claimed the transition, so a reentrant
            lifecycle call fails fast instead of waiting for itself.
        done: Event set once the transition committed or rolled back.
    """

    state: str
    owner: int
    done: threading.Event = field(default_factory=threading.Event)


class PluginManager:
    """Single process authority for plugin package lifecycle and settings.

    Lifecycle transitions are two-phase: the lock only claims and releases a
    per-plugin lifecycle slot and mutates durable or host state, while package
    import, ``setup``, ``teardown`` and module purging run outside it.
    """

    def __init__(
        self,
        state_root: Path,
        tool_registry: ToolRegistry,
        development_root: Path | None = None,
        managed_root: Path | None = None,
        retrieval: RetrievalService | None = None,
    ) -> None:
        """Create an initially unloaded plugin manager.

        Args:
            state_root: Angelus-owned root for registry and managed packages.
            tool_registry: Existing global tool registry receiving loaded tools.
            development_root: Optional read-only source package directory. When
                omitted, Angelus discovers repository ``plugins/`` packages.
            managed_root: Optional explicit plugin home (the
                ``ANGELUS_PLUGIN_DIR`` value) to use instead of
                ``<state_root>/plugins``. Packages are scanned from its
                ``package/`` subdirectory; registration records and plugin
                runtime data stay beside that subdirectory, inside the home.
            retrieval: Optional host retrieval service shared with Session
                knowledge; a private service is created when omitted.
        """
        self.store = PluginStore(state_root, managed_root)
        self._tool_registry = tool_registry
        source_root = development_root if development_root is not None else Path.cwd() / "plugins"
        roots = [self.store.package_root.resolve()]
        resolved_source = source_root.resolve()
        if resolved_source not in roots:
            roots.append(resolved_source)
        self._discovery_roots = tuple(roots)
        self._loaded: dict[str, LoadedPlugin] = {}
        self._lock = threading.RLock()
        self._pending: dict[str, _PluginJob] = {}
        self._revision = 0
        # One host retrieval service backs every plugin-visible index; each
        # executing plugin receives a view scoped to ``plugin.<name>.``.
        self._retrieval = retrieval if retrieval is not None else RetrievalService()

    @property
    def revision(self) -> int:
        """Return a counter that changes whenever plugin runtime state changes.

        Returns:
            Monotonic integer bumped by load, unload, settings saves and panel
            actions, so cached context projections can tell that plugin
            contributed blocks may have changed without polling plugins.
        """
        return self._revision

    def _bump(self) -> None:
        """Record one change to plugin runtime state."""
        with self._lock:
            self._revision += 1

    def _await_pending(self, name: str, pending: _PluginJob) -> None:
        """Serialize behind another thread's transition of one plugin.

        Args:
            name: Manifest name currently claimed by ``pending``.
            pending: In-flight transition to wait for.

        Returns:
            None.

        Raises:
            RuntimeError: If the calling thread already owns that transition,
                which would otherwise wait for itself forever.
        """
        if pending.owner == threading.get_ident():
            raise RuntimeError(f"plugin lifecycle change is already in progress: {name}")
        pending.done.wait()

    def _release(self, name: str, job: _PluginJob) -> None:
        """Release one lifecycle claim and wake serialized duplicate callers.

        Args:
            name: Manifest name claimed by ``job``.
            job: Transition record created by the successful claim.

        Returns:
            None.
        """
        with self._lock:
            if self._pending.get(name) is job:
                del self._pending[name]
            job.done.set()

    def rescan(self) -> tuple[DiscoveredPlugin, ...]:
        """Discover managed and local development manifests without imports.

        Returns:
            Every package directory with its validated manifest or safe error.
        """
        self.store.package_root.mkdir(parents=True, exist_ok=True)
        discoveries: list[DiscoveredPlugin] = []
        names: set[str] = set()
        for root in self._discovery_roots:
            if not root.exists():
                continue
            for path in sorted(root.iterdir()):
                if not path.is_dir() or path.is_symlink():
                    continue
                resolved = path.resolve()
                try:
                    manifest = load_manifest(resolved)
                    if manifest.name in names:
                        discoveries.append(DiscoveredPlugin(None, resolved, f"duplicate plugin name: {manifest.name}"))
                        continue
                    names.add(manifest.name)
                    discoveries.append(DiscoveredPlugin(manifest, resolved))
                except ManifestError as exc:
                    discoveries.append(DiscoveredPlugin(None, resolved, str(exc)))
        return tuple(discoveries)

    def statuses(self) -> tuple[dict[str, object], ...]:
        """Project discovered and registered package states for the workbench.

        Returns:
            Public non-secret status objects; discovered invalid packages expose
            only their user-safe validation error.
        """
        records = {record.name: record for record in self.store.records()}
        result: list[dict[str, object]] = []
        for item in self.rescan():
            if item.manifest is None:
                result.append({"name": item.package_path.name, "state": "error", "registered": False, "enabled": False, "error": item.error, "settings_available": False})
                continue
            record = records.get(item.manifest.name)
            state = "active" if item.manifest.name in self._loaded else ("inactive" if record is not None else "discovered")
            result.append(_status(item.manifest, record, state, ""))
        return tuple(result)

    def active(self) -> tuple[dict[str, object], ...]:
        """Return the browser-loadable subset of active packages.

        Returns:
            Public active plugin entries used by the frontend bridge.
        """
        return tuple(_status(item.manifest, item.record, "active", "") for item in self._loaded.values())

    def restore_enabled(self) -> None:
        """Restore previously approved enabled plugins after host startup.

        Loading is limited to records whose requested permissions are already
        persisted as granted. Invalid or failed packages remain discoverable
        and are not allowed to prevent Angelus itself from starting.

        Returns:
            None.
        """
        for record in self.store.records():
            if not record.enabled:
                continue
            try:
                self.load(record.id, grant_permissions=False)
            except (KeyError, RuntimeError, ValueError):
                continue

    def register(self, name: str) -> dict[str, object]:
        """Persist a discovered package after validation without executing it.

        Args:
            name: Manifest name selected from current discovery results.

        Returns:
            Public registered plugin status.

        Raises:
            KeyError: If no valid discovered package has that name.
        """
        discovered = self._discovery(name)
        if discovered.manifest is None:
            raise KeyError(name)
        current = self._record_by_name(name)
        defaults = tuple(PluginSettingValue(field.key, field.default) for field in discovered.manifest.settings_schema if field.default is not None)
        record = current or PluginRecord(id=name, name=name, package_path=str(discovered.package_path), settings=defaults)
        if current is not None and current.package_path != str(discovered.package_path):
            record = PluginRecord(current.id, current.name, str(discovered.package_path), current.enabled, current.permissions_granted, current.settings)
        self.store.put(record)
        return _status(discovered.manifest, record, "inactive", "")

    def load(self, plugin_id: str, *, grant_permissions: bool) -> dict[str, object]:
        """Load one registered plugin after explicit capability approval.

        Args:
            plugin_id: Durable registered plugin identity.
            grant_permissions: Whether this request confirms all newly declared
                manifest permissions.

        Returns:
            Active plugin status after contributions are published.

        Raises:
            KeyError: If the plugin is unknown or its package disappeared.
            ValueError: If undeclared permissions still require confirmation.
            RuntimeError: If package code fails setup or violates tool rules.
        """
        while True:
            with self._lock:
                record = self.store.get(plugin_id)
                if record is None:
                    raise KeyError(plugin_id)
                record = self._refresh_record_path(record)
                manifest = self._manifest_for_record(record)
                missing = tuple(permission for permission in manifest.permissions if permission not in record.permissions_granted)
                if missing and not grant_permissions:
                    raise ValueError("plugin permissions require explicit confirmation")
                updated = PluginRecord(record.id, record.name, record.package_path, True, tuple((*record.permissions_granted, *missing)), record.settings)
                self.store.put(updated)
                if manifest.name in self._loaded:
                    return _status(manifest, updated, "active", "")
                pending = self._pending.get(manifest.name)
                if pending is None:
                    # Phase 1 (locked): claim the plugin's lifecycle slot so a
                    # duplicate concurrent load executes package code once.
                    job = _PluginJob("loading", threading.get_ident())
                    self._pending[manifest.name] = job
                    break
            # Another transition owns the plugin: serialize behind it and then
            # re-read durable state instead of importing the package twice.
            self._await_pending(manifest.name, pending)
        try:
            # Phase 2 (unlocked): import the entry module and run setup.
            prepared = self._prepare_load(manifest, updated)
            # Phase 3 (locked): publish tools and mark the plugin active as one
            # transition, so failures roll back without publishing anything.
            with self._lock:
                loaded = self._publish_prepared(prepared)
                if manifest.name not in self._loaded:
                    self._loaded[manifest.name] = loaded
                    self._bump()
        finally:
            self._release(manifest.name, job)
        return _status(manifest, updated, "active", "")

    def unload(self, plugin_id: str) -> dict[str, object]:
        """Stop one loaded plugin without deleting its package or settings.

        Args:
            plugin_id: Durable plugin identity to disable.

        Returns:
            Inactive public status.

        Raises:
            KeyError: If no registered plugin has the supplied ID.
        """
        while True:
            with self._lock:
                record = self.store.get(plugin_id)
                if record is None:
                    raise KeyError(plugin_id)
                record = self._refresh_record_path(record)
                manifest = self._manifest_for_record(record)
                pending = self._pending.get(manifest.name)
                if pending is None:
                    # Phase 1 (locked): claim the plugin and detach its active
                    # record so concurrent loads serialize behind this unload.
                    job = _PluginJob("unloading", threading.get_ident())
                    self._pending[manifest.name] = job
                    loaded = self._loaded.pop(manifest.name, None)
                    break
            self._await_pending(manifest.name, pending)
        try:
            # Phase 2 (unlocked): unpublish tools, tear package code down and
            # purge its import namespace.
            if loaded is not None:
                for provider_id in loaded.provider_ids:
                    self._tool_registry.unregister(provider_id)
                if loaded.entrypoint is not None:
                    try:
                        loaded.entrypoint.teardown()
                    except Exception:
                        pass
                if loaded.module_name:
                    _remove_plugin_modules(loaded.module_name)
            with self._lock:
                # Phase 3 (locked): persist the disabled record and bump the
                # revision in the same order as before.
                if loaded is not None:
                    self._bump()
                # Re-read the durable record inside the registry document write
                # lock and force only ``enabled`` off: settings or permission
                # grants saved while teardown ran unlocked must survive. The
                # order is manager ``_lock`` -> registry writer lock, the same
                # acyclic exception ``load`` already takes; the store never
                # calls back into the manager.
                updated = self.store.update(plugin_id, _disabled_record)
        finally:
            self._release(manifest.name, job)
        return _status(manifest, updated, "inactive", "")

    def materialize_context_providers(
        self,
        session_id: str,
        role: str,
        agent_name: str,
    ) -> tuple[ContextProvider, ...]:
        """Build Composer sources contributed by active plugins."""
        providers: list[ContextProvider] = []
        with self._lock:
            loaded = tuple(self._loaded.values())
        for plugin in loaded:
            for contribution in plugin.context_contributions:
                if role not in contribution.roles:
                    continue
                providers.extend(
                    item for item in contribution.provider.materialize_context(
                        session_id, role, agent_name,
                    ) if item is not None
                )
        return tuple(providers)

    def settings(self, plugin_id: str) -> dict[str, object]:
        """Return one registered plugin's typed settings and schema.

        Args:
            plugin_id: Durable plugin identity.

        Returns:
            Public settings object including schema and values.

        Raises:
            KeyError: If the plugin is unknown or does not expose settings.
        """
        record = self.store.get(plugin_id)
        if record is None:
            raise KeyError(plugin_id)
        record = self._refresh_record_path(record)
        manifest = self._manifest_for_record(record)
        if not manifest.settings_enabled:
            raise KeyError(plugin_id)
        settings_schema = {field.key: _field_json(field) for field in manifest.settings_schema}
        return {
            "id": record.id,
            "name": manifest.name,
            "settings": _settings_json(record.settings),
            "settings_schema": settings_schema,
            "panels": [_panel_json(panel) for panel in manifest.panels],
        }

    def replace_settings(self, plugin_id: str, values: Mapping[str, object]) -> dict[str, object]:
        """Validate and persist non-secret scalar settings for one plugin.

        Args:
            plugin_id: Durable plugin identity.
            values: JSON object sent by the settings form.

        Returns:
            Persisted public settings object.

        Raises:
            KeyError: If the plugin is unknown or settings are unsupported.
            ValueError: If keys, scalar types, or field constraints are invalid.
        """
        record = self.store.get(plugin_id)
        if record is None:
            raise KeyError(plugin_id)
        record = self._refresh_record_path(record)
        manifest = self._manifest_for_record(record)
        if not manifest.settings_enabled:
            raise KeyError(plugin_id)
        settings = _validate_settings(manifest, values)
        # Only the validated settings are replaced: the merge runs inside the
        # registry document write lock on a freshly read record, so an enabled
        # flag or permission grant committed by a concurrent load/unload is
        # kept instead of being overwritten by the snapshot validated above.
        updated = self.store.update(plugin_id, _settings_merge(settings))
        self._bump()
        return {"id": updated.id, "name": updated.name, "settings": _settings_json(updated.settings)}

    def invoke_panel(
        self,
        plugin_id: str,
        panel_id: str,
        values: Mapping[str, object],
    ) -> PluginUiActionResult:
        """Validate and dispatch one active plugin's declarative panel action.

        Args:
            plugin_id: Durable registered plugin identity.
            panel_id: Manifest-declared panel identity submitted by the user.
            values: Candidate transient field values sent by the host renderer.

        Returns:
            Safe textual result supplied by the registered plugin action.

        Raises:
            KeyError: If the plugin is inactive or the panel is unknown.
            ValueError: If submitted values violate the panel field schema.
            RuntimeError: If the loaded plugin omitted or fails its declared
                action handler.
        """
        record = self.store.get(plugin_id)
        if record is None:
            raise KeyError(plugin_id)
        record = self._refresh_record_path(record)
        loaded = self._loaded.get(record.name)
        if loaded is None:
            raise KeyError(plugin_id)
        panel = next((item for item in loaded.manifest.panels if item.id == panel_id), None)
        if panel is None:
            raise KeyError(panel_id)
        action = next((item for item in loaded.ui_actions if item.id == panel.action), None)
        if action is None:
            raise RuntimeError("plugin panel action is not registered")
        request = PluginUiActionRequest(panel.id, _validate_fields(panel.fields, values, defaults=True))
        try:
            result = action.handler(request)
        except Exception as exc:
            raise RuntimeError(f"plugin panel action failed: {type(exc).__name__}: {exc}") from exc
        if not isinstance(result, PluginUiActionResult):
            raise RuntimeError("plugin panel action must return PluginUiActionResult")
        # Panel actions own plugin-private state (the skills panel toggles
        # which context blocks a plugin contributes), so any completed action
        # may have changed composed rows.
        self._bump()
        return result

    def static_asset(self, name: str, asset: str) -> Path | None:
        """Resolve a manifest-whitelisted static asset without traversal.

        Args:
            name: Active plugin manifest name.
            asset: Requested package-relative asset name.

        Returns:
            Resolved regular asset file, or ``None`` when unauthorized/missing.
        """
        loaded = self._loaded.get(name)
        if loaded is None or asset not in loaded.manifest.assets:
            return None
        root = Path(loaded.record.package_path).resolve()
        target = (root / asset).resolve()
        return target if target.is_file() and root in target.parents else None

    def _discovery(self, name: str) -> DiscoveredPlugin:
        """Locate one valid discovered manifest by name.

        Args:
            name: Manifest name requested by a UI discovery action.

        Returns:
            Matching discovery record.

        Raises:
            KeyError: If no current valid manifest has the name.
        """
        item = next((candidate for candidate in self.rescan() if candidate.manifest is not None and candidate.manifest.name == name), None)
        if item is None:
            raise KeyError(name)
        return item

    def _record_by_name(self, name: str) -> PluginRecord | None:
        """Find a durable record by manifest name.

        Args:
            name: Manifest name.

        Returns:
            Registered record, if any.
        """
        return next((record for record in self.store.records() if record.name == name), None)

    def _manifest_for_record(self, record: PluginRecord) -> PluginManifest:
        """Revalidate one durable package before any active operation.

        Args:
            record: Persisted record pointing at the managed package.

        Returns:
            Current validated manifest.

        Raises:
            KeyError: If the package was removed or manifest name changed.
        """
        path = Path(record.package_path).resolve()
        try:
            manifest = load_manifest(path)
        except ManifestError as exc:
            raise KeyError(record.id) from exc
        if manifest.name != record.name or not self._is_discovery_package(path):
            raise KeyError(record.id)
        return manifest

    def _refresh_record_path(self, record: PluginRecord) -> PluginRecord:
        """Rebind a durable record after a onefile bundle has been re-extracted.

        Nuitka onefile data lives below a new temporary directory on every
        launch. Older registries therefore can contain a package path that no
        longer exists. Re-discover the same manifest name only within the
        already trusted roots, then persist the current resolved path while
        retaining the user's permissions, settings, and enabled state.
        """
        current_path = Path(record.package_path).resolve()
        if current_path.exists() and self._is_discovery_package(current_path):
            return record
        try:
            discovered = self._discovery(record.name)
        except KeyError:
            return record
        if discovered.manifest is None:
            return record
        refreshed = PluginRecord(
            record.id,
            record.name,
            str(discovered.package_path),
            record.enabled,
            record.permissions_granted,
            record.settings,
        )
        if refreshed.package_path != record.package_path:
            self.store.put(refreshed)
        return refreshed

    def _is_discovery_package(self, package_path: Path) -> bool:
        """Return whether a record points at a direct child of a trusted root.

        Args:
            package_path: Resolved package directory from a durable record.

        Returns:
            ``True`` only for a direct non-symlink package inside a configured
            managed or local development discovery root.
        """
        return any(package_path.parent == root for root in self._discovery_roots)

    def _prepare_load(self, manifest: PluginManifest, record: PluginRecord) -> _PreparedPlugin:
        """Execute one approved plugin package without publishing anything.

        This is the unlocked half of :meth:`load`: the entry module is imported
        and ``setup`` runs here, while the manager lock stays free. Nothing
        reaches host state, so a failure only purges the import namespace.

        Args:
            manifest: Revalidated package declaration.
            record: Persisted approval and settings state.

        Returns:
            Prepared plugin awaiting tool publication under the lock.

        Raises:
            RuntimeError: If entry import/setup fails or contributes invalid tools.
        """
        if manifest.kind != "tool":
            return _PreparedPlugin(manifest, record)
        if manifest.entry is None:
            raise RuntimeError("tool plugin is missing an entry module")
        module_name = f"angelus_plugins_{manifest.name.replace('-', '_')}"
        entry_path = Path(record.package_path) / f"{manifest.entry}.py"
        spec = importlib.util.spec_from_file_location(
            module_name,
            entry_path,
            submodule_search_locations=[str(Path(record.package_path))],
        )
        if spec is None or spec.loader is None:
            raise RuntimeError("cannot create plugin module loader")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        try:
            spec.loader.exec_module(module)
            entrypoint = _entrypoint(module)
            runtime = PluginRuntime(
                manifest,
                record.settings,
                str(self.store.data_root / record.id),
                retrieval=self._retrieval.scoped(f"plugin.{manifest.name}."),
            )
            Path(runtime.state_path).mkdir(parents=True, exist_ok=True)
            entrypoint.setup(runtime)
            ui_actions = _validate_ui_actions(manifest, runtime.ui_actions)
            return _PreparedPlugin(
                manifest, record, module_name, entrypoint,
                tuple(runtime.contributions), tuple(runtime.context_contributions), ui_actions,
            )
        except Exception as exc:
            _remove_plugin_modules(module_name)
            raise RuntimeError(f"plugin setup failed: {type(exc).__name__}: {exc}") from exc

    def _publish_prepared(self, prepared: _PreparedPlugin) -> LoadedPlugin:
        """Publish one prepared plugin's tools and build its loaded record.

        Runs under the manager lock so tool publication and the active-plugin
        registration are observed as one transition.

        Args:
            prepared: Plugin produced by :meth:`_prepare_load`.

        Returns:
            Loaded in-process record ready for ``self._loaded``.

        Raises:
            RuntimeError: If published contributions violate tool rules.
        """
        provider_ids: tuple[str, ...] = ()
        try:
            if prepared.module_name:
                provider_ids = self._publish(prepared.manifest, list(prepared.contributions))
        except Exception as exc:
            # Roll back the already executed package so a rejected publication
            # leaves no import namespace behind, exactly like a setup failure.
            _remove_plugin_modules(prepared.module_name)
            raise RuntimeError(f"plugin setup failed: {type(exc).__name__}: {exc}") from exc
        return LoadedPlugin(
            prepared.manifest,
            prepared.record,
            prepared.module_name,
            prepared.entrypoint,
            provider_ids,
            prepared.context_contributions,
            prepared.ui_actions,
        )

    def _publish(self, manifest: PluginManifest, contributions: list[PluginToolContribution]) -> tuple[str, ...]:
        """Namespace and publish setup contributions after complete validation.

        Args:
            manifest: Owning plugin declaration.
            contributions: Providers staged by its setup call.

        Returns:
            Published global provider IDs.

        Raises:
            RuntimeError: If identifiers conflict or no declared tools are provided.
        """
        provider_ids: list[str] = []
        try:
            for index, contribution in enumerate(contributions):
                provider_id = f"plugin.{manifest.name}.{index}"
                categories = tuple(ToolCategory(f"plugin.{manifest.name}.{item.id}", item.title, item.description) for item in contribution.categories)
                category_ids = {item.id for item in contribution.categories}
                definitions = tuple(ToolDefinition(
                    f"plugin.{manifest.name}.{item.id}", f"plugin.{manifest.name}.{item.category_id}", item.title, item.description, provider_id, item.roles,
                ) for item in contribution.definitions)
                if not categories or any(item.category_id not in category_ids for item in contribution.definitions):
                    raise RuntimeError("plugin contribution has invalid categories")
                tool_categories = {
                    f"plugin.{manifest.name}.{item.id}": f"plugin.{manifest.name}.{item.category_id}"
                    for item in contribution.definitions
                }
                self._tool_registry.register(
                    ToolProviderRegistration(
                        provider_id,
                        _PluginProvider(manifest.name, contribution.provider, tool_categories),
                        categories,
                        definitions,
                    )
                )
                provider_ids.append(provider_id)
            return tuple(provider_ids)
        except Exception:
            for provider_id in provider_ids:
                self._tool_registry.unregister(provider_id)
            raise


class _PluginProvider:
    """Adapt a package-local provider to the host Session tool protocol."""

    def __init__(self, name: str, provider: object, tool_categories: dict[str, str]) -> None:
        """Retain plugin identity and its declared provider.

        Args:
            name: Owning manifest name for tool namespace validation.
            provider: Plugin-supplied provider implementing ``materialize``.
        """
        self._name = name
        self._provider = provider
        self._tool_categories = dict(tool_categories)

    def materialize(self, session: "Session", policy: "ToolPolicy", role: str, agent_name: str | None = None) -> list["Tool"]:
        """Create namespaced concrete Tools for one Agent.

        Args:
            session: Owning Session aggregate.
            policy: Effective Session Tool policy.
            role: Receiving Agent role.

        Returns:
            Plugin-provided concrete Tools matching the plugin namespace.

        Raises:
            RuntimeError: If the plugin returns an un-namespaced Tool.
        """
        session_id = session.execution.session_id if session.execution is not None else ""
        tools = self._provider.materialize(session_id, policy, role)
        prefix = f"plugin.{self._name}."
        if any(not tool.name.startswith(prefix) for tool in tools):
            raise RuntimeError("plugin emitted a Tool outside its namespace")
        return [
            tool for tool in tools
            if self._tool_categories.get(tool.name) is not None
            and policy.allows(self._tool_categories[tool.name], tool.name)
        ]


def _remove_plugin_modules(module_name: str) -> None:
    """Remove a plugin entry namespace and its relative-import children.

    Args:
        module_name: Unique package-style module namespace assigned at load.

    Returns:
        None.
    """
    prefix = f"{module_name}."
    for name in tuple(sys.modules):
        if name == module_name or name.startswith(prefix):
            sys.modules.pop(name, None)


def _entrypoint(module: ModuleType) -> PluginEntrypoint:
    """Extract a valid module-level plugin lifecycle object.

    Args:
        module: Successfully imported plugin module.

    Returns:
        Object exposing ``setup`` and optional ``teardown`` methods.

    Raises:
        RuntimeError: If the module does not provide ``angelus_plugin``.
    """
    entrypoint = getattr(module, "angelus_plugin", None)
    if entrypoint is None or not callable(getattr(entrypoint, "setup", None)):
        raise RuntimeError("plugin module must expose angelus_plugin.setup(runtime)")
    if not callable(getattr(entrypoint, "teardown", None)):
        setattr(entrypoint, "teardown", lambda: None)
    return entrypoint


def _disabled_record(record: PluginRecord) -> PluginRecord:
    """Return one record with only the enabled flag cleared.

    Args:
        record: Record read inside the registry document write lock.

    Returns:
        Record keeping the latest granted permissions and settings.
    """
    return PluginRecord(record.id, record.name, record.package_path, False, record.permissions_granted, record.settings)


def _settings_merge(settings: tuple[PluginSettingValue, ...]) -> Callable[[PluginRecord], PluginRecord]:
    """Build the registry merge step that replaces only persisted settings.

    Args:
        settings: Validated settings to persist.

    Returns:
        Projection keeping the record fields read inside the write lock.
    """
    def merge(record: PluginRecord) -> PluginRecord:
        return PluginRecord(record.id, record.name, record.package_path, record.enabled, record.permissions_granted, settings)
    return merge


def _status(manifest: PluginManifest, record: PluginRecord | None, state: str, error: str) -> dict[str, object]:
    """Build a non-secret plugin projection for browser controls.

    Args:
        manifest: Valid declaration being projected.
        record: Optional durable registration state.
        state: Current discovery/lifecycle state.
        error: User-safe lifecycle or validation error.

    Returns:
        JSON-safe status object.
    """
    return {
        "id": record.id if record is not None else "", "name": manifest.name, "display_name": manifest.display_name,
        "version": manifest.version, "kind": manifest.kind, "state": state, "error": error,
        "registered": record is not None, "enabled": record.enabled if record is not None else False,
        "settings_available": manifest.settings_enabled,
        "permissions_requested": [_permission_json(item) for item in manifest.permissions],
        "permissions_granted": [_permission_json(item) for item in record.permissions_granted] if record is not None else [],
        "themes": [_theme_json(item) for item in manifest.themes],
        "panels": [_panel_json(item) for item in manifest.panels],
    }


def _permission_json(value: PluginPermission) -> dict[str, str]:
    """Serialize one permission to its public JSON shape.

    Args:
        value: Typed permission value.

    Returns:
        JSON-safe permission object.
    """
    return {"action": value.action, "scope": value.scope}


def _theme_json(value: object) -> dict[str, str]:
    """Serialize one typed theme without exposing package filesystem paths.

    Args:
        value: Typed :class:`PluginTheme` instance.

    Returns:
        JSON-safe skin metadata.
    """
    return {"id": value.id, "title": value.title, "asset": value.asset, "mode": value.mode}


def _panel_json(value: PluginPanel) -> dict[str, object]:
    """Serialize one declarative panel for the generic browser renderer.

    Args:
        value: Validated manifest panel with only non-secret field metadata.

    Returns:
        JSON-safe panel declaration without handler objects or filesystem paths.
    """
    return {
        "id": value.id,
        "title": value.title,
        "description": value.description,
        "submit_label": value.submit_label,
        "fields": [_field_json(field) for field in value.fields],
        "icon": value.icon,
    }


def _field_json(value: object) -> dict[str, object]:
    """Serialize one typed schema field for form rendering.

    Args:
        value: Typed :class:`PluginSettingField` instance.

    Returns:
        JSON-safe restricted field metadata.
    """
    return {
        "key": value.key, "type": value.value_type, "title": value.title, "description": value.description,
        "required": value.required, "default": value.default, "enum": list(value.choices) or None, "minimum": value.minimum,
        "maximum": value.maximum, "format": value.value_format, "placeholder": value.placeholder,
        "visible_if": getattr(value, "visible_if", None),
        "sensitive": isinstance(value, PluginPanelField) and value.sensitive,
    }


def _settings_json(values: tuple[PluginSettingValue, ...]) -> dict[str, PluginSettingScalar]:
    """Serialize typed settings into an API object.

    Args:
        values: Persisted typed scalar settings.

    Returns:
        Keyed JSON-safe scalar settings.
    """
    return {value.key: value.value for value in values}


def _validate_settings(manifest: PluginManifest, values: Mapping[str, object]) -> tuple[PluginSettingValue, ...]:
    """Validate a submitted object against the plugin's declared schema.

    Args:
        manifest: Plugin declaration owning the schema.
        values: Browser-submitted candidate settings.

    Returns:
        Ordered typed setting values.

    Raises:
        ValueError: If a field is unknown, missing, sensitive, or invalid.
    """
    return _validate_fields(manifest.settings_schema, values, defaults=False)


def _validate_fields(
    declared: tuple[PluginSettingField, ...],
    values: Mapping[str, object],
    *,
    defaults: bool,
) -> tuple[PluginSettingValue, ...]:
    """Validate typed persisted or transient values against declared fields.

    Args:
        declared: Manifest-declared scalar field definitions.
        values: Browser-submitted candidate values.
        defaults: Whether omitted fields with defaults join the action request.

    Returns:
        Ordered validated scalar values.

    Raises:
        ValueError: If a key, value type, required field, or bound is invalid.
    """
    fields = {field.key: field for field in declared}
    unknown = sorted(set(values) - set(fields))
    if unknown:
        raise ValueError(f"unknown plugin fields: {', '.join(unknown)}")
    result: list[PluginSettingValue] = []
    for field in declared:
        if field.key not in values:
            if field.required:
                raise ValueError(f"missing required plugin field: {field.key}")
            if defaults and field.default is not None:
                result.append(PluginSettingValue(field.key, field.default))
            continue
        value = values[field.key]
        if not _setting_type(value, field.value_type):
            raise ValueError(f"plugin field {field.key} has invalid type")
        if field.choices and value not in field.choices:
            raise ValueError(f"plugin field {field.key} is not an allowed option")
        if field.minimum is not None and isinstance(value, (int, float)) and value < field.minimum:
            raise ValueError(f"plugin field {field.key} is below its minimum")
        if field.maximum is not None and isinstance(value, (int, float)) and value > field.maximum:
            raise ValueError(f"plugin field {field.key} exceeds its maximum")
        result.append(PluginSettingValue(field.key, value))
    return tuple(result)


def _validate_ui_actions(
    manifest: PluginManifest,
    actions: list[PluginUiActionRegistration],
) -> tuple[PluginUiActionRegistration, ...]:
    """Ensure loaded code registered every and only manifest panel action.

    Args:
        manifest: Validated package declaration with panel action identifiers.
        actions: Actions staged by the plugin setup hook.

    Returns:
        Ordered immutable action registrations.

    Raises:
        RuntimeError: If action IDs are missing, duplicated, or undeclared.
    """
    expected = {panel.action for panel in manifest.panels}
    actual = [item.id for item in actions]
    if len(actual) != len(set(actual)):
        raise RuntimeError("plugin registered duplicate panel actions")
    if set(actual) != expected:
        raise RuntimeError("plugin panel actions do not match manifest")
    if any(not callable(item.handler) for item in actions):
        raise RuntimeError("plugin panel action handler is not callable")
    return tuple(actions)


def _setting_type(value: object, kind: str) -> bool:
    """Check an API scalar against one schema scalar type.

    Args:
        value: Submitted candidate scalar.
        kind: Declared manifest scalar type.

    Returns:
        Whether the value exactly matches the declared type.
    """
    if kind == "string":
        return isinstance(value, str)
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, (int, float)) and not isinstance(value, bool)
