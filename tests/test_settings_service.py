"""Regression tests for global connectors and future-run profile ownership."""

from __future__ import annotations

from dataclasses import fields
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from angelus.core import AngelusCore
from angelus.modules.settings_module import profile_store


class SettingsServiceTests(unittest.TestCase):
    """Verify the new settings path has one durable authority per concern."""

    def test_connector_secret_never_appears_in_public_catalog(self) -> None:
        """Connector metadata is readable while its API key stays separate."""
        with TemporaryDirectory() as directory:
            root = Path(directory) / "state"
            core = AngelusCore(state_root=root)

            connector = core.settings_service.create_connector({
                "name": "Test", "provider": "openai", "model": "m", "api_url": "", "api_key": "secret",
            })

            self.assertTrue(connector.has_api_key)
            self.assertNotIn("api_key", {field.name for field in fields(connector)})
            catalog = (root / "settings" / "connectors.json").read_text(encoding="utf-8")
            self.assertNotIn("secret", catalog)
            self.assertIn("secret", (root / "secrets" / "connectors" / f"{connector.id}.json").read_text(encoding="utf-8"))

    def test_session_profile_is_session_owned_and_can_restore_inheritance(self) -> None:
        """A full Session override survives global changes until explicitly cleared."""
        with TemporaryDirectory() as directory:
            root = Path(directory) / "state"
            project = Path(directory) / "project"
            project.mkdir()
            core = AngelusCore(state_root=root)
            core.session_service.create("alpha", "Alpha", project)

            global_profile = core.settings_service.global_profile()["effective"]
            global_profile["model"] = "global-model"
            core.settings_service.replace_global_profile(global_profile)
            override = core.settings_service.session_profile("alpha")["effective"]
            override["model"] = "session-model"
            core.settings_service.replace_session_profile("alpha", override)
            global_profile["model"] = "new-global-model"
            core.settings_service.replace_global_profile(global_profile)

            self.assertEqual(core.settings_service.session_profile("alpha")["effective"]["model"], "session-model")
            restored = core.settings_service.clear_session_profile("alpha")
            self.assertTrue(restored["inherits_default"])
            self.assertEqual(restored["effective"]["model"], "new-global-model")

    def test_saved_connector_materializes_required_coordinator_before_run(self) -> None:
        """Every Session reserves coordinator and builds it from saved profile state."""
        with TemporaryDirectory() as directory:
            root = Path(directory) / "state"
            project = Path(directory) / "project"
            project.mkdir()
            core = AngelusCore(state_root=root)
            core.session_service.create("alpha", "Alpha", project)
            connector = core.settings_service.create_connector({
                "name": "Test", "provider": "openai", "model": "test-model", "api_url": "", "api_key": "secret",
            })
            profile = core.settings_service.session_profile("alpha")["effective"]
            profile.update({
                "connector_id": connector.id,
                "model": "test-model",
                "compaction_output_max_tokens": 12000,
                "request_timeout_seconds": 135,
                "tool_result_context_limit": 2,
                "temperature": 0.7,
                "agent_overrides": {
                    "coordinator": {
                        "max_rounds": 5,
                        "max_tokens": 9000,
                        "max_context_threshold": 4096,
                    },
                },
            })
            core.settings_service.replace_session_profile("alpha", profile)
            sentinel = object()

            with patch(
                "angelus.modules.application_module.session_service.create_agent",
                return_value=sentinel,
            ) as factory:
                core.session_service.ensure_coordinator("alpha")

            session = core.sessions.get("alpha")
            self.assertEqual(session.coordinator_name, "coordinator")
            self.assertEqual(12000, factory.call_args.kwargs["compaction_output_max_tokens"])
            self.assertEqual(0.7, factory.call_args.kwargs["default_temperature"])
            self.assertEqual(5, factory.call_args.kwargs["default_max_rounds"])
            self.assertEqual(9000, factory.call_args.kwargs["default_max_tokens"])
            self.assertEqual(4096, factory.call_args.kwargs["max_context_threshold"])
            self.assertEqual(2, factory.call_args.kwargs["tool_result_context_limit"])
            backend = factory.call_args.args[0][0]
            self.assertEqual(135, backend.timeout)
            self.assertIs(session.coordinator, sentinel)
            self.assertIs(session.agents[0], sentinel)

    def test_request_timeout_defaults_and_rejects_invalid_values(self) -> None:
        with TemporaryDirectory() as directory:
            core = AngelusCore(state_root=Path(directory) / "state")
            profile = core.settings_service.global_profile()["effective"]

            self.assertEqual(60.0, profile["request_timeout_seconds"])
            for invalid in (0, 3601, float("inf"), True):
                candidate = {**profile, "request_timeout_seconds": invalid}
                with self.assertRaisesRegex(ValueError, "request_timeout_seconds"):
                    core.settings_service.replace_global_profile(candidate)

    def test_agent_overrides_are_persisted_and_validated(self) -> None:
        with TemporaryDirectory() as directory:
            core = AngelusCore(state_root=Path(directory) / "state")
            profile = core.settings_service.global_profile()["effective"]
            profile["agent_overrides"] = {"worker": {"max_rounds": 3, "max_tokens": 2048}}
            saved = core.settings_service.replace_global_profile(profile)["effective"]
            self.assertEqual(profile["agent_overrides"], saved["agent_overrides"])
            for invalid in (
                {"worker": {"max_tokens": 0}},
                {"worker": {"max_context_threshold": 512}},
                {"worker": {"unknown": 1}},
            ):
                candidate = {**saved, "agent_overrides": invalid}
                with self.assertRaisesRegex(ValueError, "agent|override"):
                    core.settings_service.replace_global_profile(candidate)

    def test_context_block_order_is_persisted_and_accepts_unknown_sources(self) -> None:
        """A saved order survives a provider that is absent on this machine."""
        with TemporaryDirectory() as directory:
            core = AngelusCore(state_root=Path(directory) / "state")
            profile = core.settings_service.global_profile()["effective"]
            self.assertEqual({}, profile["context_block_order"])

            profile["context_block_order"] = {
                "angelus.notes": -5,
                "graph.memory": 30,
                "removed.plugin": 12,
            }
            saved = core.settings_service.replace_global_profile(profile)["effective"]
            self.assertEqual(profile["context_block_order"], saved["context_block_order"])

            for invalid in (
                {"": 1},
                {"angelus.notes": True},
                {"angelus.notes": "5"},
            ):
                candidate = {**saved, "context_block_order": invalid}
                with self.assertRaisesRegex(ValueError, "context_block_order"):
                    core.settings_service.replace_global_profile(candidate)


    def test_plugin_grant_cleanup_preserves_global_inheritance(self) -> None:
        """Removing one plugin's grants must not pin the merged profile as override."""
        with TemporaryDirectory() as directory:
            root = Path(directory) / "state"
            project = Path(directory) / "project"
            project.mkdir()
            core = AngelusCore(state_root=root)
            core.session_service.create("alpha", "Alpha", project)
            core.session_service.create("beta", "Beta", project)
            global_profile = core.settings_service.global_profile()["effective"]
            global_profile["tool_permissions"] = {
                "categories": {"plugin.echo.utility": True, "plugin.echo": True, "shell": True},
                "tools": {"plugin.echo.echo": True, "shell": True},
            }
            core.settings_service.replace_global_profile(global_profile)
            beta = core.settings_service.session_profile("beta")["effective"]
            beta["model"] = "beta-model"
            beta["tool_permissions"] = {
                "categories": {"plugin.echo.utility": True, "plugin.other.utility": True},
                "tools": {"plugin.echo.echo": True, "plugin.other.echo": True},
            }
            core.settings_service.replace_session_profile("beta", beta)

            with patch.object(profile_store, "publish_json", wraps=profile_store.publish_json) as publish:
                self.assertTrue(core.settings_service.remove_session_tool_grants("beta", "plugin.echo."))
            self.assertEqual(1, publish.call_count)

            # The inheriting Session stays inheriting and never gains an override.
            alpha = core.settings_service.session_profile("alpha")
            self.assertTrue(alpha["inherits_default"])
            self.assertFalse((root / "sessions" / "alpha" / "run-profile.json").exists())

            # A later global default change still reaches that Session.
            global_profile["tool_permissions"]["tools"]["shell"] = False
            core.settings_service.replace_global_profile(global_profile)
            self.assertFalse(
                core.settings_service.session_profile("alpha")["effective"]["tool_permissions"]["tools"]["shell"]
            )

            # The overriding Session keeps its own values, minus only the grants
            # of the removed plugin namespace (with and without the trailing dot).
            beta_after = core.settings_service.session_profile("beta")
            self.assertFalse(beta_after["inherits_default"])
            self.assertEqual("beta-model", beta_after["effective"]["model"])
            categories = beta_after["effective"]["tool_permissions"]["categories"]
            tools = beta_after["effective"]["tool_permissions"]["tools"]
            self.assertNotIn("plugin.echo", categories)
            self.assertNotIn("plugin.echo.utility", categories)
            self.assertNotIn("plugin.echo.echo", tools)
            self.assertIn("plugin.other.utility", categories)
            self.assertIn("plugin.other.echo", tools)

    def test_plugin_grant_cleanup_skips_sessions_without_matching_grants(self) -> None:
        """Sessions with no override or no matching grant are never rewritten."""
        with TemporaryDirectory() as directory:
            root = Path(directory) / "state"
            project = Path(directory) / "project"
            project.mkdir()
            core = AngelusCore(state_root=root)
            core.session_service.create("alpha", "Alpha", project)
            core.session_service.create("beta", "Beta", project)
            override_path = root / "sessions" / "beta" / "run-profile.json"
            override_path.parent.mkdir(parents=True, exist_ok=True)
            override_path.write_text(json.dumps({
                "schema_version": 2,
                "settings": {
                    "tool_permissions": {
                        "categories": {"plugin.other.utility": True},
                        "tools": {"plugin.other.echo": True},
                    },
                },
            }), encoding="utf-8")
            before = override_path.read_bytes()

            with patch.object(profile_store, "publish_json", wraps=profile_store.publish_json) as publish:
                for session_id in ("alpha", "beta"):
                    self.assertFalse(
                        core.settings_service.remove_session_tool_grants(session_id, "plugin.echo.")
                    )

            self.assertEqual(0, publish.call_count)
            self.assertEqual(before, override_path.read_bytes())
            self.assertTrue(core.settings_service.session_profile("alpha")["inherits_default"])
            self.assertIn(
                "plugin.other.echo",
                core.settings_service.session_profile("beta")["effective"]["tool_permissions"]["tools"],
            )

    def test_plugin_grant_cleanup_keeps_remaining_override_sparse(self) -> None:
        """Cleanup writes back only what the override had, never default fields."""
        with TemporaryDirectory() as directory:
            root = Path(directory) / "state"
            project = Path(directory) / "project"
            project.mkdir()
            core = AngelusCore(state_root=root)
            core.session_service.create("delta", "Delta", project)
            override_path = root / "sessions" / "delta" / "run-profile.json"
            override_path.parent.mkdir(parents=True, exist_ok=True)
            override_path.write_text(json.dumps({
                "schema_version": 2,
                "settings": {
                    "temperature": 0.9,
                    "tool_permissions": {
                        "categories": {"plugin.echo.utility": True, "plugin.other.utility": False},
                        "tools": {"plugin.echo.echo": True, "plugin.other.echo": True},
                    },
                },
            }), encoding="utf-8")

            self.assertTrue(core.settings_service.remove_session_tool_grants("delta", "plugin.echo."))
            stored = json.loads(override_path.read_text(encoding="utf-8"))
            self.assertEqual(
                {
                    "schema_version": 2,
                    "settings": {
                        "temperature": 0.9,
                        "tool_permissions": {
                            "categories": {"plugin.other.utility": False},
                            "tools": {"plugin.other.echo": True},
                        },
                    },
                },
                stored,
            )
            profile = core.settings_service.session_profile("delta")
            self.assertFalse(profile["inherits_default"])
            self.assertEqual(0.9, profile["effective"]["temperature"])

    def test_override_of_only_removed_grants_returns_to_inheritance(self) -> None:
        """An override holding nothing but the removed grants is deleted."""
        with TemporaryDirectory() as directory:
            root = Path(directory) / "state"
            project = Path(directory) / "project"
            project.mkdir()
            core = AngelusCore(state_root=root)
            core.session_service.create("gamma", "Gamma", project)
            override_path = root / "sessions" / "gamma" / "run-profile.json"
            override_path.parent.mkdir(parents=True, exist_ok=True)
            override_path.write_text(json.dumps({
                "schema_version": 2,
                "settings": {
                    "tool_permissions": {
                        "categories": {"plugin.echo.utility": True},
                        "tools": {"plugin.echo.echo": True},
                    },
                },
            }), encoding="utf-8")

            self.assertTrue(core.settings_service.remove_session_tool_grants("gamma", "plugin.echo."))
            self.assertFalse(override_path.exists())
            self.assertTrue(core.settings_service.session_profile("gamma")["inherits_default"])

    def test_cleanup_of_last_grant_keeps_other_override_fields(self) -> None:
        """Removing the last grant must not discard the rest of the override."""
        with TemporaryDirectory() as directory:
            root = Path(directory) / "state"
            project = Path(directory) / "project"
            project.mkdir()
            core = AngelusCore(state_root=root)
            core.session_service.create("epsilon", "Epsilon", project)
            override_path = root / "sessions" / "epsilon" / "run-profile.json"
            override_path.parent.mkdir(parents=True, exist_ok=True)
            override_path.write_text(json.dumps({
                "schema_version": 2,
                "settings": {
                    "temperature": 0.7,
                    "tool_permissions": {
                        "categories": {"plugin.echo.utility": True},
                        "tools": {"plugin.echo.echo": True},
                    },
                },
            }), encoding="utf-8")

            self.assertTrue(
                core.settings_service.remove_session_tool_grants("epsilon", "plugin.echo.")
            )
            stored = json.loads(override_path.read_text(encoding="utf-8"))
            self.assertEqual(
                {"schema_version": 2, "settings": {"temperature": 0.7}}, stored
            )
            profile = core.settings_service.session_profile("epsilon")
            self.assertFalse(profile["inherits_default"])
            self.assertEqual(0.7, profile["effective"]["temperature"])
            self.assertNotIn(
                "plugin.echo.echo", profile["effective"]["tool_permissions"]["tools"]
            )


if __name__ == "__main__":
    unittest.main()
