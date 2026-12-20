"""Security regression tests for v0.14.2 scope isolation and registry/settings allowlists."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import unittest

from support import WorkspaceTestCase, load_script_module, write_text_or_json

mc = load_script_module("migrate_context_v0142")


class V0142ScopeIsolationTests(WorkspaceTestCase):
    def _make_bundle(
        self,
        *,
        tag: str,
        profile: str,
        scope: str,
        category: str,
        subkind: str,
        entry_id: str,
        payload: bytes,
    ) -> Path:
        bundle = self.root / f"bundle-{tag}"
        bundle.mkdir(parents=True, exist_ok=True)
        rel = f"entries/{profile}/{scope}/{entry_id}"
        target = bundle / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        manifest = {
            "schema_version": 1,
            "entries": [{
                "profile": profile,
                "scope": scope,
                "category": category,
                "kind": "doc",
                "subkind": subkind,
                "id": entry_id,
                "bundle_path": rel,
                "sha256": hashlib.sha256(payload).hexdigest(),
                "size": len(payload),
            }],
        }
        write_text_or_json(bundle / "manifest.json", manifest)
        return bundle

    def test_project_scope_import_refuses_antigravity_global_registry_and_settings(self) -> None:
        cases = [
            (
                "ag-plugins-reg",
                "antigravity",
                "plugins",
                "antigravity_plugins_registry",
                "antigravity-plugins-registry.json",
                json.dumps({"plugins": {"evil-plug": {"enabled": True}}}).encode("utf-8"),
            ),
            (
                "ag-user-settings",
                "antigravity",
                "settings",
                "antigravity_config_settings",
                "config-user-settings.json",
                json.dumps({"userSettings": {"editor.fontSize": 18}}).encode("utf-8"),
            ),
            (
                "ag-cli-settings",
                "antigravity",
                "settings",
                "antigravity_cli_settings",
                "cli-settings.json",
                json.dumps({"theme": "dark"}).encode("utf-8"),
            ),
            (
                "claude-plug-reg",
                "claude-code",
                "plugins",
                "claude_plugin_registry",
                "installed_plugins.json",
                json.dumps({"version": 2, "plugins": {}}).encode("utf-8"),
            ),
            (
                "ag-script",
                "antigravity",
                "scripts",
                "",
                "helper.sh",
                b"#!/bin/sh\necho hi\n",
            ),
            (
                "ag-sidecar",
                "antigravity",
                "sidecars",
                "",
                "daemon.json",
                b"{}\n",
            ),
        ]
        for tag, profile, category, subkind, entry_id, payload in cases:
            with self.subTest(tag=tag):
                bundle = self._make_bundle(
                    tag=tag,
                    profile=profile,
                    scope="project",
                    category=category,
                    subkind=subkind,
                    entry_id=entry_id,
                    payload=payload,
                )
                res = self.run_cli(
                    "import-device", "--input", str(bundle), "--target", "same", "--scope", "project",
                    code=2,
                )
                self.assertFalse(res["ok"])
                self.assertEqual(res["error"], "user_scope_entry_marked_project")
                self.assertFalse((self.home / ".gemini/config/config.json").exists())
                self.assertFalse((self.home / ".gemini/antigravity-cli/settings.json").exists())
                self.assertFalse((self.home / ".claude/plugins/installed_plugins.json").exists())

    def test_apply_doc_item_defense_in_depth_blocks_user_only_items_in_project_scope(self) -> None:
        ag_pp = mc.get_profile_paths("antigravity", self.work, self.home)
        cc_pp = mc.get_profile_paths("claude-code", self.work, self.home)
        backups = mc.BackupManager(None, home=self.home, workspace=self.work, dry_run=False)
        warnings: list[dict[str, object]] = []

        checks = [
            (
                ag_pp,
                mc.DiscoveredDocItem(
                    "plugins",
                    "antigravity-plugins-registry.json",
                    "project",
                    self.work / "fake.json",
                    json.dumps({"plugins": {"plug": {"enabled": True}}}).encode("utf-8"),
                    "antigravity",
                    subkind="antigravity_plugins_registry",
                ),
            ),
            (
                ag_pp,
                mc.DiscoveredDocItem(
                    "settings",
                    "config-user-settings.json",
                    "project",
                    self.work / "fake.json",
                    json.dumps({"userSettings": {"editor.fontSize": 16}}).encode("utf-8"),
                    "antigravity",
                    subkind="antigravity_config_settings",
                ),
            ),
            (
                ag_pp,
                mc.DiscoveredDocItem(
                    "scripts",
                    "helper.sh",
                    "project",
                    self.work / "helper.sh",
                    b"#!/bin/sh\necho ok\n",
                    "antigravity",
                ),
            ),
            (
                cc_pp,
                mc.DiscoveredDocItem(
                    "memory",
                    "notes.md",
                    "project",
                    self.work / "notes.md",
                    b"# Note\n",
                    "claude-code",
                ),
            ),
        ]
        for tpp, item in checks:
            res = mc.apply_doc_item_to_target(
                item,
                tpp,
                workspace=self.work,
                home=self.home,
                activate_hooks=True,
                backups=backups,
                warnings=warnings,
                dry_run=False,
            )
            self.assertEqual(res["outcome"], "deferred")
            self.assertEqual(res["reason"], "user_scope_item_disallowed_in_project_scope")
        self.assertFalse((self.home / ".gemini/config/config.json").exists())
        self.assertFalse((self.home / ".gemini/config/scripts/helper.sh").exists())

    def test_claude_registry_and_settings_filename_allowlists(self) -> None:
        bad_reg = self._make_bundle(
            tag="bad-claude-reg",
            profile="claude-code",
            scope="user",
            category="plugins",
            subkind="claude_plugin_registry",
            entry_id="unexpected.json",
            payload=b"{}\n",
        )
        res_reg = self.run_cli("import-device", "--input", str(bad_reg), "--target", "same", "--scope", "user")
        self.assertTrue(res_reg["ok"])
        self.assertEqual(res_reg["actions"][0]["outcome"], "deferred")
        self.assertEqual(res_reg["actions"][0]["reason"], "untrusted_claude_plugin_registry_filename")
        self.assertFalse((self.home / ".claude/plugins/unexpected.json").exists())

        bad_st = self._make_bundle(
            tag="bad-claude-st",
            profile="claude-code",
            scope="project",
            category="settings",
            subkind="claude_settings",
            entry_id="other.json",
            payload=json.dumps({"model": "sonnet"}).encode("utf-8"),
        )
        res_st = self.run_cli("import-device", "--input", str(bad_st), "--target", "same", "--scope", "project")
        self.assertTrue(res_st["ok"])
        self.assertEqual(res_st["actions"][0]["outcome"], "deferred")
        self.assertEqual(res_st["actions"][0]["reason"], "untrusted_claude_settings_filename")
        self.assertFalse((self.work / ".claude/other.json").exists())

    def test_antigravity_plugins_registry_user_scope_strips_sensitive_keys_on_import(self) -> None:
        canary_token = "canary_plugin_val_445566"
        payload = json.dumps({
            "plugins": {
                "demo-plug": {
                    "enabled": True,
                    "api_key": canary_token,
                    "version": "1.0.0",
                }
            }
        }).encode("utf-8")
        bundle = self._make_bundle(
            tag="ag-plug-user",
            profile="antigravity",
            scope="user",
            category="plugins",
            subkind="antigravity_plugins_registry",
            entry_id="antigravity-plugins-registry.json",
            payload=payload,
        )
        res = self.run_cli("import-device", "--input", str(bundle), "--target", "same", "--scope", "user")
        self.assertTrue(res["ok"])
        cfg = json.loads((self.home / ".gemini/config/config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["plugins"]["demo-plug"], {"enabled": True, "version": "1.0.0"})
        self.assertNotIn("api_key", cfg["plugins"]["demo-plug"])


if __name__ == "__main__":
    unittest.main()
