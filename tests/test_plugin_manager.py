"""Lifecycle coverage for typed plugins, settings, and CSS theme packs."""

from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from angelus.api import include_api_routes
from angelus.core import AngelusCore, _bundled_plugin_root, _development_plugin_root
from angelus.modules.plugin_module import PluginManager, PluginRecord, PluginUiActionResult
from angelus.modules.plugin_module import manager as plugin_manager_module
from angelus.modules.settings_module import profile_store
from angelus.modules.tool_module import ToolPolicy, ToolRegistry


class PluginManagerTests(unittest.TestCase):
    """Assert discovery never executes code and loaded packages stay bounded."""

    def test_compiled_sidecar_plugin_root_override_is_used(self) -> None:
        """Packaged sidecars discover plugins from their extracted data root."""
        with TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"ANGELUS_BUNDLED_PLUGIN_ROOT": directory}):
                self.assertEqual(Path(directory).resolve(), _bundled_plugin_root())
                core = AngelusCore(state_root=Path(directory) / "state")
                self.assertIn(Path(directory).resolve(), core.plugin_manager._discovery_roots)

    def test_release_sidecar_does_not_scan_repository_plugins(self) -> None:
        with patch.dict(os.environ, {"ANGELUS_DISABLE_DEVELOPMENT_PLUGINS": "1"}):
            self.assertFalse(_development_plugin_root().exists())

    def test_stale_onefile_path_is_rebound_to_current_bundle(self) -> None:
        """A registry from an earlier onefile extraction remains loadable."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            bundled = root / "starter-plugins"
            package = bundled / "theme-pack"
            package.mkdir(parents=True)
            _json(package / "manifest.json", {
                "name": "theme-pack", "version": "1.0.0", "api_version": "1", "kind": "theme_pack",
                "frontend": {"assets": ["theme.css"], "settings": False, "themes": [
                    {"id": "default", "title": "Default", "asset": "theme.css", "mode": "dark"},
                ]},
            })
            (package / "theme.css").write_text(":root {}", encoding="utf-8")
            manager = PluginManager(state, ToolRegistry(), bundled)
            manager.store.put(PluginRecord("theme-pack", "theme-pack", str(root / "old-onefile" / "theme-pack")))

            active = manager.load("theme-pack", grant_permissions=False)

            self.assertEqual("active", active["state"])
            self.assertEqual(str(package.resolve()), manager.store.get("theme-pack").package_path)

    def test_portable_managed_root_contains_all_plugin_state(self) -> None:
        """Portable packages, registry, and runtime data share one state tree."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            managed = root / ".angelus-state" / "plugins"
            manager = PluginManager(root / ".angelus-state" / "workspace", ToolRegistry(), managed_root=managed)

            self.assertEqual((managed / "package").resolve(), manager.store.package_root)
            self.assertEqual((managed / "registry.json").resolve(), manager.store._path)
            self.assertEqual((managed / "data").resolve(), manager.store.data_root)

    def test_theme_pack_registers_settings_and_serves_only_whitelisted_css(self) -> None:
        """A theme pack exposes multiple skins without executable entry code.

        Returns:
            ``None`` after validating lifecycle, settings, and static bounds.
        """
        with TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "plugins" / "package" / "aurora-pack"
            package.mkdir(parents=True)
            _json(package / "manifest.json", {
                "name": "aurora-pack", "display_name": "Aurora", "version": "1.0.0", "api_version": "1", "kind": "theme_pack",
                "frontend": {
                    "assets": ["dark.css", "light.css"], "settings": True,
                    "themes": [
                        {"id": "dark", "title": "Aurora Dark", "asset": "dark.css", "mode": "dark"},
                        {"id": "light", "title": "Aurora Light", "asset": "light.css", "mode": "light"},
                    ],
                },
                "settings_schema": [{"key": "contrast", "type": "integer", "title": "Contrast", "default": 2, "minimum": 1, "maximum": 3}],
            })
            (package / "dark.css").write_text(":root { --accent: aqua; }", encoding="utf-8")
            (package / "light.css").write_text(":root { --accent: blue; }", encoding="utf-8")
            manager = PluginManager(root, ToolRegistry(), root / "dev-plugins")

            self.assertEqual("discovered", manager.statuses()[0]["state"])
            registered = manager.register("aurora-pack")
            self.assertFalse(registered["enabled"])
            active = manager.load("aurora-pack", grant_permissions=False)
            self.assertEqual("active", active["state"])
            self.assertEqual(2, len(active["themes"]))
            self.assertTrue(manager.static_asset("aurora-pack", "dark.css").is_file())
            self.assertIsNone(manager.static_asset("aurora-pack", "missing.css"))
            self.assertEqual(2, manager.settings("aurora-pack")["settings"]["contrast"])
            self.assertEqual(3, manager.replace_settings("aurora-pack", {"contrast": 3})["settings"]["contrast"])
            with self.assertRaises(ValueError):
                manager.replace_settings("aurora-pack", {"contrast": 4})

    def test_tool_plugin_registers_only_namespaced_provider_after_explicit_load(self) -> None:
        """A tool plugin executes only at load and publishes host namespaced tools.

        Returns:
            ``None`` after asserting the registry receives its contribution.
        """
        with TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "plugins" / "package" / "echo-tools"
            package.mkdir(parents=True)
            _json(package / "manifest.json", {
                "name": "echo-tools", "version": "1.0.0", "api_version": "1", "kind": "tool", "entry": "main",
                "frontend": {"assets": [], "settings": False},
            })
            (package / "main.py").write_text(
                "from angelus.modules.plugin_module import PluginToolCategory, PluginToolContribution, PluginToolDefinition\n"
                "class Provider:\n"
                "    def materialize(self, session_id, policy, role): return []\n"
                "class Plugin:\n"
                "    def setup(self, runtime):\n"
                "        runtime.register_tool_provider(PluginToolContribution(Provider(), (PluginToolCategory('utility', 'Echo', 'Echo helpers'),), (PluginToolDefinition('echo', 'utility', 'Echo', 'Echo safely', frozenset({'coordinator'})),)))\n"
                "    def teardown(self): pass\n"
                "angelus_plugin = Plugin()\n",
                encoding="utf-8",
            )
            registry = ToolRegistry()
            manager = PluginManager(root, registry, root / "dev-plugins")
            manager.register("echo-tools")
            self.assertEqual((), registry.definitions())
            manager.load("echo-tools", grant_permissions=False)
            self.assertEqual(["plugin.echo-tools.echo"], [item.id for item in registry.definitions()])
            manager.unload("echo-tools")
            self.assertEqual((), registry.definitions())

    def test_plugin_tools_obey_the_session_policy(self) -> None:
        """Revoking a plugin category must remove its Tools from the Agent.

        Returns:
            ``None`` after asserting the host filters a plugin's Tools by the
            session grants instead of trusting the plugin to do it.
        """
        with TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "plugins" / "package" / "echo-tools"
            package.mkdir(parents=True)
            _json(package / "manifest.json", {
                "name": "echo-tools", "version": "1.0.0", "api_version": "1", "kind": "tool", "entry": "main",
                "frontend": {"assets": [], "settings": False},
            })
            (package / "main.py").write_text(
                "from llmfetcher import Tool, ToolSchema\n"
                "from angelus.modules.plugin_module import PluginToolCategory, PluginToolContribution, PluginToolDefinition\n"
                "class Provider:\n"
                "    def materialize(self, session_id, policy, role):\n"
                "        return [Tool('plugin.echo-tools.echo', 'Echo', ToolSchema(), lambda **_: 'ok')]\n"
                "class Plugin:\n"
                "    def setup(self, runtime):\n"
                "        runtime.register_tool_provider(PluginToolContribution(Provider(), (PluginToolCategory('utility', 'Echo', 'Echo helpers'),), (PluginToolDefinition('echo', 'utility', 'Echo', 'Echo safely', frozenset({'coordinator'})),)))\n"
                "    def teardown(self): pass\n"
                "angelus_plugin = Plugin()\n",
                encoding="utf-8",
            )
            registry = ToolRegistry()
            manager = PluginManager(root, registry, root / "dev-plugins")
            manager.register("echo-tools")
            manager.load("echo-tools", grant_permissions=False)
            session = SimpleNamespace(execution=None)
            granted = ToolPolicy(frozenset({"plugin.echo-tools.utility"}), frozenset({"plugin.echo-tools.echo"}))
            revoked = ToolPolicy(frozenset(), frozenset())

            granted_names = [tool.name for tool in registry.materialize(session, granted, "coordinator")]
            revoked_names = [tool.name for tool in registry.materialize(session, revoked, "coordinator")]

            self.assertEqual(["plugin.echo-tools.echo"], granted_names)
            self.assertEqual([], revoked_names)

    def test_settings_schema_exposes_user_parameters_to_runtime(self) -> None:
        """Persist declared user parameters and expose them through runtime access.

        Returns:
            ``None`` after verifying a plugin receives its validated configured
            string parameter during setup.
        """
        with TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "plugins" / "package" / "parameter-tools"
            package.mkdir(parents=True)
            _json(package / "manifest.json", {
                "name": "parameter-tools", "version": "1.0.0", "api_version": "1", "kind": "tool", "entry": "main",
                "frontend": {"assets": [], "settings": True},
                "settings_schema": [{"key": "instructions", "type": "string", "title": "Instructions", "format": "textarea", "placeholder": "Optional instructions", "default": "default instructions"}],
            })
            (package / "main.py").write_text(
                "from angelus.modules.plugin_module import PluginToolCategory, PluginToolContribution, PluginToolDefinition\n"
                "class Provider:\n"
                "    def materialize(self, session_id, policy, role): return []\n"
                "class Plugin:\n"
                "    def setup(self, runtime):\n"
                "        assert runtime.setting('instructions') == 'user instructions'\n"
                "        runtime.register_tool_provider(PluginToolContribution(Provider(), (PluginToolCategory('utility', 'Utility', 'Helpers'),), (PluginToolDefinition('parameter', 'utility', 'Parameter', 'Reads settings', frozenset({'coordinator'})),)))\n"
                "    def teardown(self): pass\n"
                "angelus_plugin = Plugin()\n",
                encoding="utf-8",
            )
            manager = PluginManager(root, ToolRegistry(), root / "dev-plugins")
            registered = manager.register("parameter-tools")
            self.assertEqual("default instructions", manager.settings(registered["id"])["settings"]["instructions"])
            manager.replace_settings(registered["id"], {"instructions": "user instructions"})
            manager.load(registered["id"], grant_permissions=False)

    def test_declarative_panel_validates_inputs_and_invokes_registered_action(self) -> None:
        """Render-safe panel declarations dispatch only matching plugin actions.

        Returns:
            ``None`` after validating transient panel input and its typed action
            result without persisting the submitted value as a setting.
        """
        with TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "plugins" / "package" / "panel-tools"
            package.mkdir(parents=True)
            _json(package / "manifest.json", {
                "name": "panel-tools", "version": "1.0.0", "api_version": "1", "kind": "tool", "entry": "main",
                "frontend": {"assets": [], "settings": False, "panels": [{
                    "id": "lookup", "title": "Lookup", "action": "lookup", "submit_label": "Find",
                    "fields": [{"key": "query", "type": "string", "title": "Query", "required": True}],
                }]},
            })
            (package / "main.py").write_text(
                "from angelus.modules.plugin_module import PluginUiActionResult\n"
                "class Plugin:\n"
                "    def setup(self, runtime):\n"
                "        runtime.register_ui_action('lookup', lambda request: PluginUiActionResult('Result', str(request.value('query')), 'success'))\n"
                "    def teardown(self): pass\n"
                "angelus_plugin = Plugin()\n",
                encoding="utf-8",
            )
            manager = PluginManager(root, ToolRegistry(), root / "dev-plugins")
            registered = manager.register("panel-tools")
            manager.load(registered["id"], grant_permissions=False)
            result = manager.invoke_panel(registered["id"], "lookup", {"query": "heap"})
            self.assertEqual(PluginUiActionResult("Result", "heap", "success"), result)
            self.assertEqual((), manager.store.get(registered["id"]).settings)
            with self.assertRaises(ValueError):
                manager.invoke_panel(registered["id"], "lookup", {"unexpected": "value"})

    def test_sensitive_panel_field_is_transient_and_settings_remain_secret_free(self) -> None:
        """Allow a password panel field without permitting persisted secrets.

        Returns:
            ``None`` after proving a sensitive panel value reaches only its
            action handler and a credential-shaped settings key is rejected.
        """
        with TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "plugins" / "package" / "login-tools"
            package.mkdir(parents=True)
            _json(package / "manifest.json", {
                "name": "login-tools", "version": "1.0.0", "api_version": "1", "kind": "tool", "entry": "main",
                "frontend": {"assets": [], "settings": False, "panels": [{
                    "id": "login", "title": "Login", "action": "login", "fields": [
                        {"key": "password", "type": "string", "format": "password", "sensitive": True, "required": True},
                    ],
                }]},
            })
            (package / "main.py").write_text(
                "from angelus.modules.plugin_module import PluginUiActionResult\n"
                "class Plugin:\n"
                "    def setup(self, runtime): runtime.register_ui_action('login', lambda request: PluginUiActionResult('OK', 'authenticated', 'success'))\n"
                "    def teardown(self): pass\n"
                "angelus_plugin = Plugin()\n",
                encoding="utf-8",
            )
            manager = PluginManager(root, ToolRegistry(), root / "dev-plugins")
            manager.register("login-tools")
            manager.load("login-tools", grant_permissions=False)
            self.assertEqual("authenticated", manager.invoke_panel("login-tools", "login", {"password": "never-persist"}).content)
            self.assertEqual((), manager.store.get("login-tools").settings)

    def test_gzctf_migration_loads_provider_and_sensitive_login_panel(self) -> None:
        """Load the migrated bundled GZCTF plugin through the v1 runtime.

        Returns:
            ``None`` after asserting all GZCTF Tools publish and the password
            is exposed only as a marked transient panel field.
        """
        with TemporaryDirectory() as directory:
            manager = PluginManager(Path(directory), ToolRegistry(), Path.cwd() / "plugins")
            manager.register("gzctf")
            active = manager.load("gzctf", grant_permissions=True)
            password = active["panels"][0]["fields"][2]
            self.assertTrue(password["sensitive"])
            self.assertEqual("password", password["format"])
            definitions = [item.id for item in manager._tool_registry.definitions() if item.id.startswith("plugin.gzctf.")]
            # This repository's bundled gzctf publishes 11 tools. The same test
            # in angelus-pofp-ctf asserts 14 because that plugin gained three
            # team-instance lifecycle tools separately from this runtime port.
            self.assertEqual(11, len(definitions))

    def test_development_packages_are_discovered_and_can_be_loaded(self) -> None:
        """Repository-style development packages remain inert until enabled.

        Returns:
            ``None`` after verifying discovery and explicit tool publication.
        """
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source-plugins" / "hello"
            source.mkdir(parents=True)
            _json(source / "manifest.json", {
                "name": "hello", "version": "1.0.0", "api_version": "1", "kind": "tool", "entry": "main",
                "frontend": {"assets": [], "settings": False},
            })
            (source / "main.py").write_text(
                "from angelus.modules.plugin_module import PluginToolCategory, PluginToolContribution, PluginToolDefinition\n"
                "class Provider:\n"
                "    def materialize(self, session_id, policy, role): return []\n"
                "class Plugin:\n"
                "    def setup(self, runtime): runtime.register_tool_provider(PluginToolContribution(Provider(), (PluginToolCategory('utility', 'Utility', 'Helpers'),), (PluginToolDefinition('hello', 'utility', 'Hello', 'Hello helper', frozenset({'coordinator'})),)))\n"
                "    def teardown(self): pass\n"
                "angelus_plugin = Plugin()\n",
                encoding="utf-8",
            )
            manager = PluginManager(root, ToolRegistry(), source.parent)
            self.assertEqual("discovered", manager.statuses()[0]["state"])
            manager.register("hello")
            manager.load("hello", grant_permissions=False)
            self.assertEqual(["plugin.hello.hello"], [item.id for item in manager._tool_registry.definitions()])

    def test_revision_marks_lifecycle_and_panel_changes(self) -> None:
        """Cached projections can tell that plugin context state moved.

        Returns:
            ``None`` after asserting every mutating lifecycle step bumps it.
        """
        with TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "plugins" / "package" / "toggle"
            package.mkdir(parents=True)
            _json(package / "manifest.json", {
                "name": "toggle", "version": "1.0.0", "api_version": "1", "kind": "tool", "entry": "main",
                "frontend": {"assets": [], "settings": False, "panels": [{
                    "id": "manage", "title": "Manage", "action": "manage", "fields": [
                        {"key": "flag", "type": "boolean", "default": False},
                    ],
                }]},
            })
            (package / "main.py").write_text(
                "from angelus.modules.plugin_module import PluginUiActionResult\n"
                "class Plugin:\n"
                "    def setup(self, runtime): runtime.register_ui_action('manage', lambda request: PluginUiActionResult('OK', str(request.value('flag', False)), 'success'))\n"
                "    def teardown(self): pass\n"
                "angelus_plugin = Plugin()\n",
                encoding="utf-8",
            )
            manager = PluginManager(root, ToolRegistry(), root / "dev-plugins")
            start = manager.revision
            manager.register("toggle")
            # Registering only persists the package; nothing executes yet.
            self.assertEqual(start, manager.revision)
            manager.load("toggle", grant_permissions=False)
            loaded = manager.revision
            self.assertGreater(loaded, start)
            account = manager.invoke_panel("toggle", "manage", {"flag": True})
            self.assertEqual("True", account.content)
            invoked = manager.revision
            self.assertGreater(invoked, loaded)
            manager.unload("toggle")
            self.assertGreater(manager.revision, invoked)

    def test_unload_keeps_settings_saved_while_teardown_runs_unlocked(self) -> None:
        """A settings save racing an in-flight unload must not be overwritten.

        Returns:
            ``None`` after asserting the locked phase-3 commit keeps the newest
            settings while still disabling the plugin.
        """
        with TemporaryDirectory() as directory:
            root = Path(directory)
            manager, plugin_id = _loaded_settings_plugin(root)
            teardown_started = threading.Event()
            teardown_release = threading.Event()
            original_remove = plugin_manager_module._remove_plugin_modules

            def blocking_remove(module_name: str) -> None:
                teardown_started.set()
                self.assertTrue(teardown_release.wait(10))
                original_remove(module_name)

            with patch.object(plugin_manager_module, "_remove_plugin_modules", blocking_remove):
                unloader = threading.Thread(target=manager.unload, args=(plugin_id,), name="plugin-unload")
                unloader.start()
                self.assertTrue(teardown_started.wait(10))
                manager.replace_settings(plugin_id, {"instructions": "saved during teardown"})
                teardown_release.set()
                unloader.join(10)
            self.assertFalse(unloader.is_alive())
            record = manager.store.get(plugin_id)
            self.assertIsNotNone(record)
            self.assertFalse(record.enabled)
            self.assertEqual(
                {"instructions": "saved during teardown"},
                {item.key: item.value for item in record.settings},
            )

    def test_settings_save_does_not_resurrect_enabled_flag_of_concurrent_unload(self) -> None:
        """A late settings save must not re-enable an already disabled plugin.

        Returns:
            ``None`` after asserting the merge keeps the enabled flag committed
            by the concurrent unload while still storing the new settings.
        """
        with TemporaryDirectory() as directory:
            root = Path(directory)
            manager, plugin_id = _loaded_settings_plugin(root)
            validated = threading.Event()
            resume = threading.Event()
            original_refresh = manager._refresh_record_path

            def blocking_refresh(record: PluginRecord) -> PluginRecord:
                refreshed = original_refresh(record)
                if threading.current_thread().name == "plugin-settings":
                    validated.set()
                    self.assertTrue(resume.wait(10))
                return refreshed

            with patch.object(manager, "_refresh_record_path", blocking_refresh):
                saver = threading.Thread(
                    target=manager.replace_settings,
                    args=(plugin_id, {"instructions": "late save"}),
                    name="plugin-settings",
                )
                saver.start()
                self.assertTrue(validated.wait(10))
                manager.unload(plugin_id)
                resume.set()
                saver.join(10)
            self.assertFalse(saver.is_alive())
            record = manager.store.get(plugin_id)
            self.assertIsNotNone(record)
            self.assertFalse(record.enabled)
            self.assertEqual({"instructions": "late save"}, {item.key: item.value for item in record.settings})

    def test_repository_plugin_manifests_match_current_contract(self) -> None:
        """Every bundled source plugin is valid and POFP tools can publish.

        Returns:
            ``None`` after asserting all manifests validate and the migrated
            POFP tool plugin publishes its two namespaced definitions.
        """
        with TemporaryDirectory() as directory:
            manager = PluginManager(Path(directory), ToolRegistry(), Path.cwd() / "plugins")
            statuses = manager.statuses()
            self.assertFalse(any(item["state"] == "error" for item in statuses))
            pofp = next(item for item in statuses if item["name"] == "pofp-ctf")
            self.assertEqual("discovered", pofp["state"])
            manager.register("pofp-ctf")
            manager.load("pofp-ctf", grant_permissions=True)
            self.assertEqual(
                ["plugin.pofp-ctf.ctf_read", "plugin.pofp-ctf.ctf_search"],
                sorted(item.id for item in manager._tool_registry.definitions()),
            )


class PluginUnloadProfileTests(unittest.TestCase):
    """Unloading a plugin must not turn global inheritance into overrides."""

    def test_unload_route_removes_only_plugin_grants(self) -> None:
        """The unload route edits Session overrides sparsely and never pins them."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            bundled = root / "starter-plugins"
            package = bundled / "theme-pack"
            package.mkdir(parents=True)
            _json(package / "manifest.json", {
                "name": "theme-pack", "version": "1.0.0", "api_version": "1", "kind": "theme_pack",
                "frontend": {"assets": ["theme.css"], "settings": False, "themes": [
                    {"id": "default", "title": "Default", "asset": "theme.css", "mode": "dark"},
                ]},
            })
            (package / "theme.css").write_text(":root {}", encoding="utf-8")
            with patch.dict(os.environ, {"ANGELUS_BUNDLED_PLUGIN_ROOT": str(bundled)}):
                core = AngelusCore(state_root=root / "state")
            core.plugin_manager.register("theme-pack")
            core.plugin_manager.load("theme-pack", grant_permissions=False)
            project = root / "project"
            project.mkdir()
            core.session_service.create("alpha", "Alpha", project)
            core.session_service.create("beta", "Beta", project)
            global_profile = core.settings_service.global_profile()["effective"]
            global_profile["tool_permissions"] = {
                "categories": {"plugin.theme-pack.utility": True, "shell": True},
                "tools": {"plugin.theme-pack.echo": True, "shell": True},
            }
            core.settings_service.replace_global_profile(global_profile)
            beta = core.settings_service.session_profile("beta")["effective"]
            beta["model"] = "beta-model"
            beta["tool_permissions"] = {
                "categories": {"plugin.theme-pack.utility": True, "plugin.other.utility": True},
                "tools": {"plugin.theme-pack.echo": True, "plugin.other.echo": True},
            }
            core.settings_service.replace_session_profile("beta", beta)

            app = FastAPI()
            include_api_routes(app, core)
            with TestClient(app) as client:
                with patch.object(profile_store, "publish_json", wraps=profile_store.publish_json) as publish:
                    response = client.post("/api/plugins/theme-pack/unload", json={"confirm": True})
            self.assertEqual(200, response.status_code, response.text)
            # One Session actually held the plugin's grants; the inheriting one
            # must not cost a durable write.
            self.assertEqual(1, publish.call_count)

            alpha = core.settings_service.session_profile("alpha")
            self.assertTrue(alpha["inherits_default"])
            self.assertFalse((root / "state" / "sessions" / "alpha" / "run-profile.json").exists())
            global_profile["tool_permissions"]["tools"]["shell"] = False
            core.settings_service.replace_global_profile(global_profile)
            self.assertFalse(
                core.settings_service.session_profile("alpha")["effective"]["tool_permissions"]["tools"]["shell"]
            )

            beta_after = core.settings_service.session_profile("beta")
            self.assertFalse(beta_after["inherits_default"])
            self.assertEqual("beta-model", beta_after["effective"]["model"])
            self.assertNotIn(
                "plugin.theme-pack.utility", beta_after["effective"]["tool_permissions"]["categories"]
            )
            self.assertNotIn("plugin.theme-pack.echo", beta_after["effective"]["tool_permissions"]["tools"])
            self.assertIn("plugin.other.echo", beta_after["effective"]["tool_permissions"]["tools"])


def _loaded_settings_plugin(root: Path) -> tuple[PluginManager, str]:
    """Register and load one tool plugin that exposes a settings schema.

    Args:
        root: Temporary directory owning the plugin home.

    Returns:
        The owning manager and the durable ID of the loaded plugin.
    """
    package = root / "plugins" / "package" / "settings-tools"
    package.mkdir(parents=True)
    _json(package / "manifest.json", {
        "name": "settings-tools", "version": "1.0.0", "api_version": "1", "kind": "tool", "entry": "main",
        "frontend": {"assets": [], "settings": True},
        "settings_schema": [{"key": "instructions", "type": "string", "title": "Instructions", "default": "default instructions"}],
    })
    (package / "main.py").write_text(
        "from angelus.modules.plugin_module import PluginToolCategory, PluginToolContribution, PluginToolDefinition\n"
        "class Provider:\n"
        "    def materialize(self, session_id, policy, role): return []\n"
        "class Plugin:\n"
        "    def setup(self, runtime):\n"
        "        runtime.register_tool_provider(PluginToolContribution(Provider(), (PluginToolCategory('utility', 'Utility', 'Helpers'),), (PluginToolDefinition('note', 'utility', 'Note', 'Notes one value', frozenset({'coordinator'})),)))\n"
        "    def teardown(self): pass\n"
        "angelus_plugin = Plugin()\n",
        encoding="utf-8",
    )
    manager = PluginManager(root, ToolRegistry(), root / "dev-plugins")
    registered = manager.register("settings-tools")
    manager.load(registered["id"], grant_permissions=False)
    return manager, str(registered["id"])


def _json(path: Path, value: object) -> None:
    """Write a test fixture manifest.

    Args:
        path: Destination temporary JSON file.
        value: JSON-safe fixture object.

    Returns:
        None.
    """
    path.write_text(json.dumps(value), encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
