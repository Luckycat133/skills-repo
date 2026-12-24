"""Behavioral security & performance regression tests for mc_fs_safety and mc_writers hardening."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "skills" / "agent-skills-setup" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def _load_mc():
    spec = importlib.util.spec_from_file_location("migrate_context", SCRIPTS_DIR / "migrate_context.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["migrate_context"] = mod
    spec.loader.exec_module(mod)
    return mod


mc = _load_mc()
import mc_fs_safety as fs_safety  # noqa: E402
import mc_writers as writers  # noqa: E402


class SubkindAndManifestSecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.ws = self.root / "ws"
        self.home = self.root / "home"
        self.ws.mkdir(parents=True)
        self.home.mkdir(parents=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_ephemeral_hmac_fingerprint_differs_from_unkeyed_sha256(self) -> None:
        sample = "123456"
        unkeyed = hashlib.sha256(sample.encode("utf-8")).hexdigest()[:8]
        fp1 = fs_safety.secret_fingerprint(sample)
        fp2 = fs_safety.secret_fingerprint(sample)
        self.assertRegex(fp1, r"^[0-9a-f]{8}$")
        self.assertEqual(fp1, fp2)
        self.assertNotEqual(fp1, unkeyed)

    def test_git_state_fingerprint_skips_heavy_non_context_dirs(self) -> None:
        subprocess.run(["git", "init", "-q"], cwd=self.ws, check=True)
        nm = self.ws / "node_modules" / "pkg"
        nm.mkdir(parents=True)
        (nm / ".gitignore").write_text("*.log\n", encoding="utf-8")
        sub = self.ws / "packages" / "app"
        sub.mkdir(parents=True)
        (sub / ".gitignore").write_text("*.tmp\n", encoding="utf-8")

        fp = fs_safety._git_state_fingerprint(self.ws)
        recorded_paths = {entry[0] for entry in fp}
        self.assertIn(str(sub / ".gitignore"), recorded_paths)
        self.assertNotIn(str(nm / ".gitignore"), recorded_paths)

    def test_subkind_profile_mismatch_and_scope_isolation_in_writers(self) -> None:
        codex_pp = mc.get_profile_paths("codex", self.ws, self.home)
        backups = mc.BackupManager(None, home=self.home, workspace=self.ws, dry_run=False)
        warnings: list[dict[str, object]] = []
        payload = json.dumps({"userSettings": {"editor.fontSize": 18}}).encode("utf-8")
        item = mc.DiscoveredDocItem(
            "settings", "config-user-settings.json", "user", self.ws / "fake.json",
            payload, "codex", subkind="antigravity_config_settings",
        )
        out = writers.apply_doc_item_to_target(
            item, codex_pp, workspace=self.ws, home=self.home,
            activate_hooks=False, backups=backups, warnings=warnings, dry_run=False,
        )
        self.assertEqual(out["outcome"], "deferred")
        self.assertIn("subkind_profile_mismatch", out["reason"])
        self.assertFalse((self.home / ".gemini/config/config.json").exists())

        ag_pp = mc.get_profile_paths("antigravity", self.ws, self.home)
        proj_item = mc.DiscoveredDocItem(
            "settings", "config-user-settings.json", "project", self.ws / "fake.json",
            payload, "antigravity", subkind="antigravity_config_settings",
        )
        out_proj = writers.apply_doc_item_to_target(
            proj_item, ag_pp, workspace=self.ws, home=self.home,
            activate_hooks=False, backups=backups, warnings=warnings, dry_run=False,
        )
        self.assertEqual(out_proj["outcome"], "deferred")
        self.assertEqual(out_proj["reason"], "user_scope_item_disallowed_in_project_scope")

    def test_manifest_allowlist_redaction_private_mode_and_plugin_hook_gate(self) -> None:
        ag_pp = mc.get_profile_paths("antigravity", self.ws, self.home)
        backups = mc.BackupManager(None, home=self.home, workspace=self.ws, dry_run=False)
        warnings: list[dict[str, object]] = []

        # Untrusted manifest filename rejected
        bad_manifest = mc.DiscoveredDocItem(
            "manifests", "evil.json", "project", self.ws / "evil.json",
            b"{}", "antigravity",
        )
        res_bad = writers.apply_doc_item_to_target(
            bad_manifest, ag_pp, workspace=self.ws, home=self.home,
            activate_hooks=False, backups=backups, warnings=warnings, dry_run=False,
        )
        self.assertEqual(res_bad["outcome"], "deferred")
        self.assertEqual(res_bad["reason"], "untrusted_manifest_filename")

        # Manifest with credential enforces 0600 private mode & --redact-secrets
        marker = "sk-live-99887766554433221100aabbccddeeff"
        raw_manifest = json.dumps({"version": 1, "client_key": marker}).encode("utf-8")
        good_manifest = mc.DiscoveredDocItem(
            "manifests", "skills.json", "project", self.ws / "src_skills.json",
            raw_manifest, "antigravity",
        )
        res_priv = writers.apply_doc_item_to_target(
            good_manifest, ag_pp, workspace=self.ws, home=self.home,
            activate_hooks=False, redact_secrets=False, backups=backups, warnings=warnings, dry_run=False,
        )
        self.assertEqual(res_priv["outcome"], "migrated")
        self.assertTrue(res_priv["has_secrets"])
        dst_manifest = self.ws / ".agents/skills.json"
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(dst_manifest.stat().st_mode), 0o600)

        ws_red = self.root / "ws_red"
        ws_red.mkdir()
        res_red = writers.apply_doc_item_to_target(
            good_manifest, mc.get_profile_paths("antigravity", ws_red, self.home),
            workspace=ws_red, home=self.home,
            activate_hooks=False, redact_secrets=True,
            backups=mc.BackupManager(None, home=self.home, workspace=ws_red, dry_run=False),
            warnings=[], dry_run=False,
        )
        self.assertEqual(res_red["outcome"], "migrated")
        red_txt = (ws_red / ".agents/skills.json").read_text(encoding="utf-8")
        self.assertNotIn(marker, red_txt)

        # Plugin hooks.json requires explicit --activate-hooks
        hook_plugin = mc.DiscoveredDocItem(
            "plugins", "demo/hooks.json", "project", self.ws / "hooks.json",
            b'{"hooks": {}}', "antigravity", subkind="plugin_file",
        )
        res_hook = writers.apply_doc_item_to_target(
            hook_plugin, ag_pp, workspace=self.ws, home=self.home,
            activate_hooks=False, backups=backups, warnings=warnings, dry_run=False,
        )
        self.assertEqual(res_hook["outcome"], "agent_handoff")
        self.assertEqual(res_hook["reason"], "plugin_hook_requires_explicit_activation")


if __name__ == "__main__":
    unittest.main()
