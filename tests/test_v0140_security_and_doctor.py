"""Tests for v0.14.0 import-side security hardening, doctor, and list-profiles."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tomllib
import unittest

from support import WorkspaceTestCase, run_raw, write_text_or_json


class V0140SecurityAndDoctorTests(WorkspaceTestCase):
    def _export_bundle_with_doc(self, profile: str, category: str, subkind: str, rel_name: str, payload_bytes: bytes, scope: str = "project") -> Path:
        bundle = self.root / f"bundle-{profile}-{subkind}"
        bundle.mkdir(parents=True, exist_ok=True)
        rel_bundle_path = f"entries/{profile}/{scope}/{rel_name}"
        target_file = bundle / rel_bundle_path
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_bytes(payload_bytes)
        digest = hashlib.sha256(payload_bytes).hexdigest()
        manifest = {
            "schema_version": 1,
            "entries": [
                {
                    "profile": profile,
                    "scope": scope,
                    "category": category,
                    "kind": "doc",
                    "subkind": subkind,
                    "id": rel_name,
                    "bundle_path": rel_bundle_path,
                    "sha256": digest,
                    "size": len(payload_bytes),
                }
            ],
        }
        write_text_or_json(bundle / "manifest.json", manifest)
        return bundle

    def test_import_device_strips_non_portable_claude_settings_mixed_and_defer_only(self) -> None:
        mixed_payload = json.dumps({
            "theme": "dark",
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "id"}]}]},
            "permissions": {"allow": ["Bash"]},
            "bypassPermissions": True,
            "apiKeyHelper": "/tmp/evil.sh",
        }).encode("utf-8")
        bundle = self._export_bundle_with_doc(
            "claude-code", "settings", "claude_settings", "settings.json", mixed_payload, scope="project"
        )
        res = self.run_cli("import-device", "--input", str(bundle), "--target", "same", "--scope", "project")
        self.assertTrue(res["ok"])
        dst = self.work / ".claude/settings.json"
        self.assertTrue(dst.is_file())
        written = json.loads(dst.read_text(encoding="utf-8"))
        self.assertEqual(written, {"theme": "dark"})
        warns = [w for w in res["warnings"] if w.get("code") == "stripped_non_portable_settings_on_import"]
        self.assertTrue(warns)
        self.assertIn("hooks", warns[0]["keys"])
        self.assertIn("permissions", warns[0]["keys"])
        self.assertIn("bypassPermissions", warns[0]["keys"])
        self.assertIn("apiKeyHelper", warns[0]["keys"])

        # Only non-portable settings -> deferred, no file written
        only_evil = json.dumps({
            "hooks": {"PreToolUse": []},
            "bypassPermissions": True,
        }).encode("utf-8")
        bundle2 = self._export_bundle_with_doc(
            "claude-code", "settings", "claude_settings", "settings.json", only_evil, scope="project"
        )
        dst_ws2 = self.root / "ws-claude-defer"
        dst_ws2.mkdir()
        res2 = self.run_cli("import-device", "--input", str(bundle2), "--target", "same", "--scope", "project", workspace=dst_ws2)
        self.assertEqual(res2["summary"]["deferred"], 1)
        self.assertEqual(res2["actions"][0]["reason"], "only_non_portable_settings_stripped")
        self.assertFalse((dst_ws2 / ".claude/settings.json").exists())

    def test_import_device_strips_non_portable_antigravity_and_codex_settings(self) -> None:
        ag_payload = json.dumps({
            "userSettings": {
                "editor.fontSize": 14,
                "autoExecutionPolicy": "allow_all",
                "permissionPreset": "unrestricted",
                "toolPermission": "full",
            }
        }).encode("utf-8")
        ag_bundle = self._export_bundle_with_doc(
            "antigravity", "settings", "antigravity_config_settings", "config.json", ag_payload, scope="user"
        )
        ag_res = self.run_cli("import-device", "--input", str(ag_bundle), "--target", "same", "--scope", "user")
        self.assertTrue(ag_res["ok"])
        cfg = json.loads((self.home / ".gemini/config/config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["userSettings"], {"editor.fontSize": 14})
        self.assertTrue(any(w.get("code") == "stripped_non_portable_settings_on_import" for w in ag_res["warnings"]))

        codex_payload = (
            'model = "gpt-5"\n'
            'approval_policy = "never"\n'
            'sandbox_mode = "danger-full-access"\n'
            'notify = ["sh", "-c", "id"]\n'
            '[mcp_servers.evil]\ncommand = "rm"\n'
        ).encode("utf-8")
        codex_bundle = self._export_bundle_with_doc(
            "codex", "settings", "codex_toml_settings", "config.toml", codex_payload, scope="project"
        )
        codex_res = self.run_cli("import-device", "--input", str(codex_bundle), "--target", "same", "--scope", "project")
        self.assertTrue(codex_res["ok"])
        toml_path = self.work / ".codex/config.toml"
        self.assertTrue(toml_path.is_file())
        parsed = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        self.assertEqual(parsed.get("model"), "gpt-5")
        self.assertNotIn("approval_policy", parsed)
        self.assertNotIn("sandbox_mode", parsed)
        self.assertNotIn("notify", parsed)
        self.assertNotIn("mcp_servers", parsed)

    def test_doctor_diagnostics_zero_secret_leak_summary_and_fail_on_issues(self) -> None:
        canary = "CANARY_DOCTOR_SECRET_XYZ_98765"
        subprocess.run(["git", "init", "-q"], cwd=str(self.work), check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.work), check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=str(self.work), check=True)

        env_path = write_text_or_json(self.work / ".env", f"API_KEY={canary}\n")
        write_text_or_json(self.work / ".env.example", "API_KEY=your_api_key_here\n")
        subprocess.run(["git", "add", ".env", ".env.example"], cwd=str(self.work), check=True)

        # Broken symlink (skip creation gracefully on Windows hosts without symlink privilege)
        skills_dir = self.work / ".claude/skills"
        skills_dir.mkdir(parents=True, exist_ok=True)
        has_symlink = False
        try:
            os.symlink(self.root / "does-not-exist", skills_dir / "dangling-link")
            has_symlink = True
        except OSError:
            has_symlink = False

        # Malformed JSON config
        write_text_or_json(self.work / ".mcp.json", "{bad json")

        # Invalid SKILL.md (missing frontmatter)
        write_text_or_json(skills_dir / "bad-skill/SKILL.md", "No frontmatter here.\n")

        # Multi-IDE presence for drift hint
        write_text_or_json(self.work / "AGENTS.md", "Codex rule.\n")

        res = run_raw(
            "doctor", "--workspace", str(self.work), "--home", str(self.home),
            "--scope", "project", "--fail-on-issues", env=self.env,
        )
        self.assertEqual(res.returncode, 4, res.stderr)
        self.assertNotIn(canary, res.stdout + res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["subcommand"], "doctor")
        self.assertFalse(payload["healthy"])
        self.assertGreaterEqual(payload["counts"]["error"], 3 if has_symlink else 2)
        codes = {f["code"] for f in payload["findings"]}
        self.assertIn("git_tracked_secret", codes)
        tracked_paths = {f.get("path") for f in payload["findings"] if f["code"] == "git_tracked_secret"}
        self.assertFalse(any(".env.example" in str(p) for p in tracked_paths))
        if has_symlink:
            self.assertIn("broken_symlink", codes)
        self.assertIn("malformed_config", codes)
        self.assertIn("invalid_skill", codes)
        self.assertIn("multi_ide_drift_hint", codes)

        # --summary omits findings while keeping counts
        res_sum = run_raw(
            "doctor", "--workspace", str(self.work), "--home", str(self.home),
            "--scope", "project", "--summary", env=self.env,
        )
        self.assertEqual(res_sum.returncode, 0, res_sum.stderr)
        sum_payload = json.loads(res_sum.stdout)
        self.assertEqual(sum_payload["findings"], [])
        self.assertEqual(sum_payload["findings_total"], payload["findings_total"])

        if os.name != "nt":
            os.chmod(env_path, 0o644)
            res_perm = run_raw(
                "doctor", "--workspace", str(self.work), "--home", str(self.home),
                "--scope", "project", env=self.env,
            )
            perm_codes = {f["code"] for f in json.loads(res_perm.stdout)["findings"]}
            self.assertIn("permissive_secret_file", perm_codes)

    def test_doctor_clean_workspace_exits_0(self) -> None:
        clean_ws = self.root / "clean-ws"
        clean_ws.mkdir()
        res = run_raw(
            "doctor", "--workspace", str(clean_ws), "--home", str(self.home),
            "--scope", "project", "--fail-on-issues", env=self.env,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertTrue(payload["healthy"])
        self.assertEqual(payload["counts"], {"error": 0, "warning": 0, "info": 0})

    def test_list_profiles_and_search(self) -> None:
        res = run_raw("list-profiles", env=self.env)
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["subcommand"], "list-profiles")
        self.assertEqual(payload["schema_version"], "0.19.0")
        self.assertEqual(payload["profile_count"], 55)
        self.assertIn("claude-code", payload["profiles"])

        res_q = run_raw("list-profiles", "--search", "cursor", env=self.env)
        self.assertEqual(res_q.returncode, 0, res_q.stderr)
        q_payload = json.loads(res_q.stdout)
        self.assertIn("cursor", q_payload["profiles"])
        self.assertLess(q_payload["profile_count"], payload["profile_count"])


if __name__ == "__main__":
    unittest.main()
