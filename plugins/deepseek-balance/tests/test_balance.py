"""Offline contract tests. No DeepSeek credentials or outgoing traffic."""

from __future__ import annotations

from dataclasses import dataclass
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch


PLUGIN_DIR = Path(__file__).resolve().parents[1]

# The host-only response class is stubbed so the standalone package tests run
# with only the Python standard library; real Angelus supplies this type.
@dataclass
class FakeActionResult:
    title: str
    content: str
    tone: str = "info"


for name in ("angelus", "angelus.modules", "angelus.modules.plugin_module"):
    if name not in sys.modules:
        fake = types.ModuleType(name)
        fake.__path__ = []
        sys.modules[name] = fake
plugin_module = sys.modules["angelus.modules.plugin_module"]
original_result = getattr(plugin_module, "PluginUiActionResult", None)
plugin_module.PluginUiActionResult = FakeActionResult

spec = spec_from_file_location("deepseek_balance_plugin_test", PLUGIN_DIR / "main.py")
module = module_from_spec(spec)
sys.modules[spec.name] = module
try:
    spec.loader.exec_module(module)
finally:
    if original_result is not None:
        plugin_module.PluginUiActionResult = original_result


class Request:
    def __init__(self, **values):
        self.values = values

    def value(self, key, default=None):
        return self.values.get(key, default)


class Runtime:
    def __init__(self, path):
        self.state_path = str(path)
        self.actions = {}

    def register_ui_action(self, key, callback):
        assert key not in self.actions
        self.actions[key] = callback


FAKE_BALANCE = {
    "is_available": True,
    "balance_infos": [{
        "currency": "CNY",
        "total_balance": "11.25",
        "granted_balance": "1.25",
        "topped_up_balance": "10.00",
    }],
}


class BalanceTests(unittest.TestCase):
    def test_manifest_strict_shape(self):
        data = json.loads((PLUGIN_DIR / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(data["api_version"], "1")
        self.assertEqual(data["kind"], "tool")
        self.assertEqual(data["entry"], "main")
        self.assertEqual(data["name"], "deepseek-balance")
        self.assertEqual(set(data["frontend"]["assets"]), {"plugin.js", "plugin.css"})
        panels = data["frontend"]["panels"]
        self.assertEqual(len(panels), 1)
        self.assertEqual({p["action"] for p in panels}, {"console"})
        sensitive = [f for p in panels for f in p["fields"] if f["key"] == "api_key"]
        self.assertEqual(len(sensitive), 1)
        self.assertTrue(sensitive[0]["sensitive"])
        self.assertEqual(sensitive[0]["format"], "password")
        self.assertFalse(any("key" in s["key"] or "secret" in s["key"] for s in data["settings_schema"]))

    def test_parse_response_keeps_precision_and_currency(self):
        src = {"is_available": True, "balance_infos": [
            {"currency": "CNY", "total_balance": "0.00001", "granted_balance": "0", "topped_up_balance": "0.00001"},
            {"currency": "USD", "total_balance": "9000.10", "granted_balance": "0.1", "topped_up_balance": "9000"},
        ]}
        data = module.parse_balance(src)
        self.assertEqual(data["balance_infos"][0]["total_balance"], "0.00001")
        self.assertEqual(data["balance_infos"][1]["currency"], "USD")

    def test_reject_malformed_payload(self):
        for value in ({}, {"is_available": 1, "balance_infos": []},
                      {"is_available": True, "balance_infos": [{"currency": "GBP"}]},
                      {"is_available": True, "balance_infos": [
                          {"currency": "CNY", "total_balance": "NaN", "granted_balance": "0", "topped_up_balance": "0"}]},
                      {"is_available": True, "balance_infos": [
                          {"currency": "CNY", "total_balance": "-1", "granted_balance": "0", "topped_up_balance": "0"}]}):
            with self.subTest(value=value), self.assertRaises(module.BalanceError):
                module.parse_balance(value)

    def test_key_persisted_privately_and_restored(self):
        with tempfile.TemporaryDirectory() as td:
            store = module.LocalKeyStore(Path(td) / "vault")
            store.save("sk-test-value")
            self.assertEqual(store.load(), "sk-test-value")
            if os.name == "posix":
                self.assertEqual(store.path.stat().st_mode & 0o777, 0o600)
                self.assertEqual(store.directory.stat().st_mode & 0o777, 0o700)
            self.assertEqual(module.BalanceService(Path(td) / "vault").configured(), True)
            store.clear()
            self.assertIsNone(store.load())

    def test_key_rejects_newlines_and_symlinks(self):
        with tempfile.TemporaryDirectory() as td:
            store = module.LocalKeyStore(Path(td) / "vault")
            with self.assertRaises(module.BalanceError):
                store.save("sk-yes\nno")
            if hasattr(os, "symlink"):
                target = Path(td) / "fake"
                target.write_text("sk-something", encoding="utf-8")
                try:
                    os.symlink(target, store.path)
                except OSError:
                    return
                with self.assertRaises(module.BalanceError):
                    store.load()

    def test_registered_actions_and_no_secret_echo(self):
        with tempfile.TemporaryDirectory() as td:
            plugin = module.DeepSeekBalancePlugin()
            runtime = Runtime(Path(td) / "plugin-state")
            plugin.setup(runtime)
            self.assertEqual(set(runtime.actions), {"console"})
            key = "sk-test-do-not-echo"
            result = runtime.actions["console"](Request(operation="保存密钥", api_key=key))
            self.assertEqual(result.tone, "success")
            self.assertNotIn(key, repr(result))
            with patch.object(module, "query_deepseek", return_value=FAKE_BALANCE):
                response = runtime.actions["console"](Request(operation="查询余额", force=True))
                self.assertNotIn(key, repr(response))
                parsed = json.loads(response.content)
                self.assertTrue(parsed["ok"])
                self.assertEqual(parsed["data"]["balance_infos"][0]["total_balance"], "11.25")
            runtime.actions["console"](Request(operation="清除密钥"))
            self.assertEqual(
                json.loads(runtime.actions["console"](Request(operation="查询余额")).content)["configured"],
                False,
            )
            plugin.teardown()

    def test_cache_and_force_refresh(self):
        with tempfile.TemporaryDirectory() as td:
            srv = module.BalanceService(Path(td))
            srv.save_key("sk-test-value")
            with patch.object(module, "query_deepseek", return_value=FAKE_BALANCE) as fake:
                first = srv.balance()
                second = srv.balance()
                third = srv.balance(force=True)
                self.assertEqual(fake.call_count, 2)
                self.assertFalse(first["cached"])
                self.assertTrue(second["cached"])
                self.assertFalse(third["cached"])

    def test_stale_data_on_network_failure(self):
        with tempfile.TemporaryDirectory() as td:
            srv = module.BalanceService(Path(td))
            srv.save_key("sk-test-value")
            with patch.object(module, "query_deepseek", side_effect=[FAKE_BALANCE, module.BalanceError("offline")]):
                self.assertTrue(srv.balance()["ok"])
                stale = srv.balance(force=True)
                self.assertFalse(stale["ok"])
                self.assertTrue(stale["stale"])
                self.assertEqual(stale["data"]["balance_infos"][0]["total_balance"], "11.25")
                self.assertEqual(stale["error"], "offline")

    def test_reset_cache_when_key_rotated(self):
        with tempfile.TemporaryDirectory() as td:
            srv = module.BalanceService(Path(td))
            srv.save_key("sk-first-key")
            with patch.object(module, "query_deepseek", return_value=FAKE_BALANCE) as fake:
                srv.balance()
                srv.save_key("sk-second-key")
                srv.balance()
                self.assertEqual(fake.call_count, 2)
                self.assertEqual(fake.call_args.args[0], "sk-second-key")


if __name__ == "__main__":
    unittest.main()
