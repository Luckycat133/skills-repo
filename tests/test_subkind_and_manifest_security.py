"""Behavioral security & performance regression tests for mc_fs_safety, mc_writers, and mc_workflows."""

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
SCRIPT_PATH = SCRIPTS_DIR / "migrate_context.py"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def _load_mc():
    spec = importlib.util.spec_from_file_location("migrate_context", SCRIPT_PATH)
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

    def _run_cli(self, *cli_args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), *cli_args],
            capture_output=True,
            text=True,
            check=False,
        )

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

    def test_import_device_rejects_cross_ide_subkind_and_project_scope_escalation(self) -> None:
        payload = json.dumps({"userSettings": {"editor.fontSize": 20}}).encode("utf-8")
        bundle = self.root / "bundle-smuggle"
        rel = "files/codex/user/settings/config-user-settings.json"
        (bundle / rel).parent.mkdir(parents=True, exist_ok=True)
        (bundle / rel).write_bytes(payload)
        (bundle / "manifest.json").write_text(
            json.dumps({
                "schema_version": 1,
                "entries": [{
                    "profile": "codex",
                    "scope": "user",
                    "category": "settings",
                    "subkind": "antigravity_config_settings",
                    "id": "config-user-settings.json",
                    "bundle_path": rel,
                    "sha256": hashlib.sha256(payload).hexdigest(),
                }],
            }),
            encoding="utf-8",
        )
        proc = self._run_cli(
            "import-device", "--input", str(bundle),
            "--workspace", str(self.ws), "--home", str(self.home),
            "--target", "same", "--scope", "user",
        )
        self.assertEqual(proc.returncode, 2, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["error"], "subkind_profile_mismatch")
        self.assertFalse((self.home / ".gemini/config/config.json").exists())

        bundle_scope = self.root / "bundle-scope-escalate"
        rel2 = "files/antigravity/project/settings/config-user-settings.json"
        (bundle_scope / rel2).parent.mkdir(parents=True, exist_ok=True)
        (bundle_scope / rel2).write_bytes(payload)
        (bundle_scope / "manifest.json").write_text(
            json.dumps({
                "schema_version": 1,
                "entries": [{
                    "profile": "antigravity",
                    "scope": "project",
                    "category": "settings",
                    "subkind": "antigravity_config_settings",
                    "id": "config-user-settings.json",
                    "bundle_path": rel2,
                    "sha256": hashlib.sha256(payload).hexdigest(),
                }],
            }),
            encoding="utf-8",
        )
        proc2 = self._run_cli(
            "import-device", "--input", str(bundle_scope),
            "--workspace", str(self.ws), "--home", str(self.home),
            "--target", "same", "--scope", "project",
        )
        self.assertEqual(proc2.returncode, 2, proc2.stderr)
        self.assertEqual(json.loads(proc2.stdout)["error"], "user_scope_entry_marked_project")

    def test_diff_detects_mcp_command_and_credential_drift_with_ephemeral_hmac(self) -> None:
        (self.ws / ".cursor").mkdir(parents=True, exist_ok=True)
        (self.ws / ".mcp.json").write_text(
            json.dumps({"mcpServers": {"svc": {"command": "svc-a", "env": {"SVC_KEY": "alpha"}}}}),
            encoding="utf-8",
        )
        (self.ws / ".cursor/mcp.json").write_text(
            json.dumps({"mcpServers": {"svc": {"command": "svc-b", "env": {"SVC_KEY": "alpha"}}}}),
            encoding="utf-8",
        )
        res = self._run_cli(
            "diff", "--source", "claude-code", "--target", "cursor",
            "--workspace", str(self.ws), "--home", str(self.home),
            "--scope", "project", "--categories", "mcp", "--fail-on-drift",
        )
        self.assertEqual(res.returncode, 3, res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["fingerprint_mode"], "ephemeral_hmac_sha256")
        self.assertTrue(payload["drifted"])
        self.assertIn("mcp:project:svc", payload["targets"][0]["diverged"])

    def test_manifest_allowlist_redaction_private_mode_and_plugin_hook_gate(self) -> None:
        ag_pp = mc.get_profile_paths("antigravity", self.ws, self.home)
        backups = mc.BackupManager(None, home=self.home, workspace=self.ws, dry_run=False)
        warnings: list[dict[str, object]] = []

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
