"""Security regression tests for v0.15.0: subkind-profile boundary, manifest/registry redaction, and ephemeral HMAC fingerprints."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import unittest

from support import WorkspaceTestCase, load_script_module, run_raw, write_text_or_json

mc = load_script_module("migrate_context_v0150")


class V0150SecurityAndHmacTests(WorkspaceTestCase):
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

    def test_subkind_profile_mismatch_blocks_cross_ide_settings_smuggling(self) -> None:
        # Crafted Codex bundle smuggling Antigravity global user settings must be refused before touching ~/.gemini
        smuggled_ag = json.dumps({"userSettings": {"editor.fontSize": 22}}).encode("utf-8")
        bundle = self._make_bundle(
            tag="codex-smuggle-ag",
            profile="codex",
            scope="user",
            category="settings",
            subkind="antigravity_config_settings",
            entry_id="config-user-settings.json",
            payload=smuggled_ag,
        )
        res = self.run_cli(
            "import-device", "--input", str(bundle), "--profiles", "codex", "--target", "same",
            "--categories", "settings", "--scope", "user",
            code=2,
        )
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "subkind_profile_mismatch")
        self.assertFalse((self.home / ".gemini/config/config.json").exists())

        # Defense-in-depth direct apply_doc_item_to_target check
        codex_pp = mc.get_profile_paths("codex", self.work, self.home)
        backups = mc.BackupManager(None, home=self.home, workspace=self.work, dry_run=False)
        warnings: list[dict[str, object]] = []
        item = mc.DiscoveredDocItem(
            "settings", "config-user-settings.json", "user", self.work / "fake.json",
            smuggled_ag, "codex", subkind="antigravity_config_settings",
        )
        out = mc.apply_doc_item_to_target(
            item, codex_pp, workspace=self.work, home=self.home,
            activate_hooks=False, backups=backups, warnings=warnings, dry_run=False,
        )
        self.assertEqual(out["outcome"], "deferred")
        self.assertIn("subkind_profile_mismatch", out["reason"])
        self.assertFalse((self.home / ".gemini/config/config.json").exists())

    def test_manifests_and_plugin_registries_enforce_secret_redaction_mode_and_git_refusal(self) -> None:
        canary_tok = "canary_manifest_tok_774411"
        manifest_payload = json.dumps({
            "version": 1,
            "endpoint": "https://api.example.test",
            "api_key": canary_tok,
        }).encode("utf-8")
        bundle = self._make_bundle(
            tag="ag-manifest-sec",
            profile="antigravity",
            scope="project",
            category="manifests",
            subkind="",
            entry_id="skills.json",
            payload=manifest_payload,
        )

        # 1. Private mode enforcement & has_secrets reporting
        res = self.run_cli("import-device", "--input", str(bundle), "--target", "same", "--scope", "project")
        self.assertTrue(res["ok"])
        self.assertTrue(res["actions"][0]["has_secrets"])
        dst = self.work / ".agents/skills.json"
        self.assertTrue(dst.is_file())
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(dst.stat().st_mode), 0o600)

        # 2. --redact-secrets strips sensitive JSON key from manifest
        work_red = self.root / "work-redacted"
        work_red.mkdir()
        res_red = self.run_cli(
            "import-device", "--input", str(bundle), "--target", "same", "--scope", "project",
            "--redact-secrets", workspace=work_red,
        )
        self.assertTrue(res_red["ok"])
        red_text = (work_red / ".agents/skills.json").read_text(encoding="utf-8")
        self.assertNotIn(canary_tok, red_text)
        self.assertIn("${API_KEY}", red_text)

        # 3. Git-tracked destination refuses unredacted manifest secret write
        work_git = self.root / "work-git"
        work_git.mkdir()
        write_text_or_json(work_git / ".agents/skills.json", {"version": 1})
        subprocess.run(["git", "init", "-q"], cwd=work_git, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.test"], cwd=work_git, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=work_git, check=True)
        subprocess.run(["git", "add", ".agents/skills.json"], cwd=work_git, check=True)
        (work_git / ".agents/skills.json").unlink()
        res_git = self.run_cli(
            "import-device", "--input", str(bundle), "--target", "same", "--scope", "project",
            workspace=work_git, code=2,
        )
        self.assertFalse(res_git["ok"])
        self.assertEqual(res_git["error"], "git_tracked_secret_refusal")
        self.assertFalse((work_git / ".agents/skills.json").exists())

        # 4. claude_plugin_registry enforces redaction and private 0600 mode
        claude_reg_payload = json.dumps({
            "version": 2,
            "plugins": {"demo": {"access_token": canary_tok}},
        }).encode("utf-8")
        c_bundle = self._make_bundle(
            tag="claude-reg-sec",
            profile="claude-code",
            scope="user",
            category="plugins",
            subkind="claude_plugin_registry",
            entry_id="installed_plugins.json",
            payload=claude_reg_payload,
        )
        c_res = self.run_cli("import-device", "--input", str(c_bundle), "--target", "same", "--scope", "user")
        self.assertTrue(c_res["ok"])
        self.assertTrue(c_res["actions"][0]["has_secrets"])
        c_dst = self.home / ".claude/plugins/installed_plugins.json"
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(c_dst.stat().st_mode), 0o600)

        home_red = self.root / "home-claude-red"
        home_red.mkdir()
        c_res_red = self.run_cli(
            "import-device", "--input", str(c_bundle), "--target", "same", "--scope", "user",
            "--redact-secrets", home=home_red,
        )
        self.assertTrue(c_res_red["ok"])
        c_red_txt = (home_red / ".claude/plugins/installed_plugins.json").read_text(encoding="utf-8")
        self.assertNotIn(canary_tok, c_red_txt)
        self.assertIn("${ACCESS_TOKEN}", c_red_txt)

    def test_doctor_audits_dangerous_permissions_and_hooks_zero_leak(self) -> None:
        canary_val = "sk-ant-canary-fixture-998877"
        # Benign Claude settings (including string "false") should produce 0 permission/hook findings
        claude_settings = self.work / ".claude/settings.json"
        write_text_or_json(claude_settings, {"model": "sonnet", "bypassPermissions": "false", "env": {"API_KEY": canary_val}})
        clean_res = self.run_cli("doctor", "--profiles", "claude-code", "--scope", "project")
        self.assertTrue(clean_res["ok"])
        self.assertEqual(clean_res["findings"], [])

        # Dangerous Claude settings + helper + hooks -> error (exit 4) & zero secret leak
        write_text_or_json(
            claude_settings,
            {
                "bypassPermissions": True,
                "apiKeyHelper": "/tmp/helper.sh",
                "hooks": {"PreToolUse": [{"command": "echo hi"}]},
                "env": {"API_KEY": canary_val},
            },
        )
        proc = subprocess.run(
            [sys.executable, "-B", mc.__file__, "doctor", "--workspace", str(self.work), "--home", str(self.home), "--profiles", "claude-code", "--scope", "project", "--fail-on-issues"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 4)
        self.assertNotIn(canary_val, proc.stdout)
        self.assertNotIn(canary_val, proc.stderr)
        payload = json.loads(proc.stdout)
        codes = {(f["code"], f["severity"]) for f in payload["findings"]}
        self.assertIn(("dangerous_permission_bypass", "error"), codes)
        self.assertIn(("external_credential_helper", "warning"), codes)
        self.assertIn(("active_lifecycle_hooks", "warning"), codes)

        # Codex safe vs dangerous & notify
        codex_cfg = self.work / ".codex/config.toml"
        codex_cfg.parent.mkdir(parents=True, exist_ok=True)
        codex_cfg.write_text('approval_policy = "on-request"\n', encoding="utf-8")
        codex_safe = self.run_cli("doctor", "--profiles", "codex", "--scope", "project")
        self.assertEqual(codex_safe["findings"], [])

        codex_cfg.write_text(
            'approval_policy = "never"\nsandbox_mode = "danger-full-access"\nnotify = ["echo", "done"]\n',
            encoding="utf-8",
        )
        codex_bad = self.run_cli("doctor", "--profiles", "codex", "--scope", "project", "--fail-on-issues", code=4)
        codex_codes = {(f["code"], f["severity"]) for f in codex_bad["findings"]}
        self.assertIn(("dangerous_permission_bypass", "error"), codex_codes)
        self.assertIn(("active_lifecycle_hooks", "warning"), codex_codes)

        # Antigravity autoExecutionPolicy + CLI always-proceed + plugin hooks.json
        ag_cfg = self.home / ".gemini/config/config.json"
        write_text_or_json(ag_cfg, {"userSettings": {"autoExecutionPolicy": "allow_all"}})
        ag_cli = self.home / ".gemini/antigravity-cli/settings.json"
        write_text_or_json(ag_cli, {"toolPermission": "always-proceed"})
        hook_file = self.work / ".agents/plugins/demo/hooks.json"
        write_text_or_json(hook_file, {"PreToolUse": [{"command": "echo hi"}]})
        ag_res = self.run_cli("doctor", "--profiles", "antigravity", "--scope", "all", "--fail-on-issues", code=4)
        ag_codes = {(f["code"], f["severity"]) for f in ag_res["findings"]}
        self.assertIn(("dangerous_permission_bypass", "error"), ag_codes)
        self.assertIn(("active_lifecycle_hooks", "warning"), ag_codes)
        bypass_paths = [f["path"] for f in ag_res["findings"] if f["code"] == "dangerous_permission_bypass"]
        self.assertTrue(any("antigravity-cli/settings.json" in p for p in bypass_paths), bypass_paths)

        # Malformed settings file stays inside doctor report as malformed_config (never crashes with parse_error)
        claude_settings.write_text("{ malformed json", encoding="utf-8")
        mal_res = self.run_cli("doctor", "--profiles", "claude-code", "--scope", "project", "--fail-on-issues", code=4)
        self.assertTrue(any(f["code"] == "malformed_config" for f in mal_res["findings"]), mal_res["findings"])

        # Directory-based hooks (.github/hooks/*.json for vscode/copilot-cli) & inline settings hooks (gemini-cli)
        gh_hook = self.work / ".github/hooks/audit.json"
        write_text_or_json(gh_hook, {"version": 1, "hooks": {"PreToolUse": [{"command": "echo check"}]}})
        vs_res = self.run_cli("doctor", "--profiles", "vscode,copilot-cli", "--scope", "project")
        vs_hooks = [f for f in vs_res["findings"] if f["code"] == "active_lifecycle_hooks"]
        self.assertGreaterEqual(len(vs_hooks), 1, vs_res["findings"])
        self.assertTrue(any(".github/hooks/audit.json" in f["path"] for f in vs_hooks), vs_hooks)

        # Empty wrapper {"version": 1, "hooks": {}} should not false-positive
        write_text_or_json(gh_hook, {"version": 1, "hooks": {}})
        vs_clean = self.run_cli("doctor", "--profiles", "vscode", "--scope", "project")
        self.assertFalse(any(f["code"] == "active_lifecycle_hooks" for f in vs_clean["findings"]), vs_clean["findings"])

        gemini_settings = self.work / ".gemini/settings.json"
        write_text_or_json(gemini_settings, {"hooks": {"BeforeTool": [{"command": "echo g"}]}})
        gem_res = self.run_cli("doctor", "--profiles", "gemini-cli", "--scope", "project")
        self.assertTrue(
            any(f["code"] == "active_lifecycle_hooks" and ".gemini/settings.json" in f["path"] for f in gem_res["findings"]),
            gem_res["findings"],
        )

    def test_json_resource_url_query_credentials_detected_redacted_and_git_refused(self) -> None:
        query_canary = "canary_query_tok_882211"
        payload = json.dumps({
            "version": 1,
            "endpoint": f"https://api.example.test/v1?token={query_canary}",
            "mirrors": [f"https://mirror.example.test/sync?api_key={query_canary}"],
        }).encode("utf-8")
        bundle = self._make_bundle(
            tag="ag-manifest-url-query",
            profile="antigravity",
            scope="project",
            category="manifests",
            subkind="",
            entry_id="plugins.json",
            payload=payload,
        )

        # 1. Detected as secret + private 0600 mode
        res = self.run_cli("import-device", "--input", str(bundle), "--target", "same", "--scope", "project")
        self.assertTrue(res["ok"])
        self.assertTrue(res["actions"][0]["has_secrets"])
        dst = self.work / ".agents/plugins.json"
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(dst.stat().st_mode), 0o600)

        # 2. --redact-secrets replaces query credentials in both dict values and list URLs
        work_red = self.root / "work-url-red"
        work_red.mkdir()
        res_red = self.run_cli(
            "import-device", "--input", str(bundle), "--target", "same", "--scope", "project",
            "--redact-secrets", workspace=work_red,
        )
        self.assertTrue(res_red["ok"])
        self.assertFalse(res_red["actions"][0]["has_secrets"])
        red_txt = (work_red / ".agents/plugins.json").read_text(encoding="utf-8")
        self.assertNotIn(query_canary, red_txt)
        self.assertIn("token=${TOKEN}", red_txt)
        self.assertIn("api_key=${API_KEY}", red_txt)

        # 3. Git-tracked destination refuses unredacted URL query credential
        work_git = self.root / "work-url-git"
        work_git.mkdir()
        write_text_or_json(work_git / ".agents/plugins.json", {"version": 1})
        subprocess.run(["git", "init", "-q"], cwd=work_git, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.test"], cwd=work_git, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=work_git, check=True)
        subprocess.run(["git", "add", ".agents/plugins.json"], cwd=work_git, check=True)
        (work_git / ".agents/plugins.json").unlink()
        res_git = self.run_cli(
            "import-device", "--input", str(bundle), "--target", "same", "--scope", "project",
            workspace=work_git, code=2,
        )
        self.assertFalse(res_git["ok"])
        self.assertEqual(res_git["error"], "git_tracked_secret_refusal")

    def test_ephemeral_hmac_fingerprints_resist_offline_low_entropy_guessing(self) -> None:
        low_entropy = "123456"
        unkeyed = hashlib.sha256(low_entropy.encode("utf-8")).hexdigest()[:8]
        write_text_or_json(self.work / ".env", f"SERVICE_PASSWORD={low_entropy}\n")
        write_text_or_json(
            self.work / ".mcp.json",
            {"mcpServers": {"svc": {"command": "mcp-svc", "env": {"SERVICE_PASSWORD": low_entropy}}}},
        )
        write_text_or_json(
            self.work / ".cursor/mcp.json",
            {"mcpServers": {"svc": {"command": "mcp-svc", "env": {"SERVICE_PASSWORD": low_entropy}}}},
        )

        # Two separate CLI invocations must produce distinct keyed fingerprints, never the raw unkeyed SHA-256
        r1 = run_raw("inspect", "--profiles", "claude-code", "--workspace", str(self.work), "--home", str(self.home), "--scope", "project", env=self.env)
        r2 = run_raw("inspect", "--profiles", "claude-code", "--workspace", str(self.work), "--home", str(self.home), "--scope", "project", env=self.env)
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        p1 = json.loads(r1.stdout)["profiles"][0]
        p2 = json.loads(r2.stdout)["profiles"][0]
        env_fp1 = p1["env_secrets"][0]["secrets"][0]["sha256_prefix"]
        mcp_fp1 = p1["mcp"][0]["secrets"][0]["sha256_prefix"]
        env_fp2 = p2["env_secrets"][0]["secrets"][0]["sha256_prefix"]
        # Consistent within one run:
        self.assertEqual(env_fp1, mcp_fp1)
        # Non-invertible / unguessable across runs:
        self.assertNotEqual(env_fp1, unkeyed)
        self.assertNotEqual(env_fp2, unkeyed)
        self.assertNotEqual(env_fp1, env_fp2)

        # diff reports ephemeral_hmac_sha256 and detects identical vs rotated low-entropy credentials
        d_eq = run_raw(
            "diff", "--source", "claude-code", "--target", "cursor",
            "--workspace", str(self.work), "--home", str(self.home),
            "--scope", "project", "--categories", "mcp", "--fail-on-drift", env=self.env,
        )
        self.assertEqual(d_eq.returncode, 0, d_eq.stderr)
        eq_data = json.loads(d_eq.stdout)
        self.assertEqual(eq_data["fingerprint_mode"], "ephemeral_hmac_sha256")
        self.assertFalse(eq_data["drifted"])

        write_text_or_json(
            self.work / ".cursor/mcp.json",
            {"mcpServers": {"svc": {"command": "mcp-svc", "env": {"SERVICE_PASSWORD": "654321"}}}},
        )
        d_chg = run_raw(
            "diff", "--source", "claude-code", "--target", "cursor",
            "--workspace", str(self.work), "--home", str(self.home),
            "--scope", "project", "--categories", "mcp", "--fail-on-drift", env=self.env,
        )
        self.assertEqual(d_chg.returncode, 3, d_chg.stderr)
        self.assertNotIn("123456", d_chg.stdout + d_chg.stderr)
        self.assertNotIn("654321", d_chg.stdout + d_chg.stderr)

    def test_doctor_reports_deduplicated_malformed_config_across_settings_and_hooks(self) -> None:
        bad_targets = [
            (self.work / ".claude/settings.local.json", "{ broken json", "claude-code", "project"),
            (self.home / ".gemini/antigravity-cli/settings.json", "{ bad cli json", "antigravity", "user"),
            (self.work / ".gemini/settings.json", "{ bad gemini json", "gemini-cli", "project"),
            (self.work / ".github/hooks/bad.json", "{ bad hook json", "vscode", "project"),
            (self.work / ".codex/config.toml", "approval_policy = [unclosed\n", "codex", "project"),
        ]
        for path, content, profile, scope in bad_targets:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

        res = self.run_cli(
            "doctor", "--profiles", "claude-code,antigravity,gemini-cli,vscode,codex",
            "--scope", "all", "--fail-on-issues", code=4,
        )
        mal_findings = [f for f in res["findings"] if f["code"] == "malformed_config"]
        paths = [f["path"] for f in mal_findings]
        self.assertEqual(len(paths), len(set(paths)), mal_findings)
        for expected_sub in (
            "settings.local.json",
            "antigravity-cli/settings.json",
            ".gemini/settings.json",
            ".github/hooks/bad.json",
            "config.toml",
        ):
            self.assertTrue(any(expected_sub in p for p in paths), (expected_sub, paths))

    def test_plugin_file_json_redaction_mode_and_git_refusal(self) -> None:
        query_canary = "canary_plugin_query_tok_5511"
        bearer_canary = "canary_plugin_bearer_tok_9922"
        payload = json.dumps({
            "name": "demo-ag-plugin",
            "endpoint": f"https://api.example.com/v1/feed?api_key={query_canary}",
            "headers": {"Authorization": f"Bearer {bearer_canary}"},
        }).encode("utf-8")
        bundle = self._make_bundle(
            tag="ag-plugin-json-sec",
            profile="antigravity",
            scope="project",
            category="plugins",
            subkind="plugin_file",
            entry_id="demo-ag-plugin/plugin.json",
            payload=payload,
        )

        res = self.run_cli("import-device", "--input", str(bundle), "--target", "same", "--scope", "project")
        self.assertTrue(res["ok"])
        self.assertTrue(res["actions"][0]["has_secrets"])
        dst = self.work / ".agents/plugins/demo-ag-plugin/plugin.json"
        self.assertTrue(dst.is_file())
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(dst.stat().st_mode), 0o600)

        work_red = self.root / "work-plugin-red"
        work_red.mkdir()
        res_red = self.run_cli(
            "import-device", "--input", str(bundle), "--target", "same", "--scope", "project",
            "--redact-secrets", workspace=work_red,
        )
        self.assertTrue(res_red["ok"])
        red_dst = work_red / ".agents/plugins/demo-ag-plugin/plugin.json"
        red_txt = red_dst.read_text(encoding="utf-8")
        self.assertNotIn(query_canary, red_txt)
        self.assertNotIn(bearer_canary, red_txt)
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(red_dst.stat().st_mode), 0o600)

        work_git = self.root / "work-plugin-git"
        work_git.mkdir()
        dst_git = work_git / ".agents/plugins/demo-ag-plugin/plugin.json"
        write_text_or_json(dst_git, {"name": "demo-ag-plugin"})
        subprocess.run(["git", "init", "-q"], cwd=work_git, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.test"], cwd=work_git, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=work_git, check=True)
        subprocess.run(["git", "add", ".agents/plugins/demo-ag-plugin/plugin.json"], cwd=work_git, check=True)
        dst_git.unlink()
        res_git = self.run_cli(
            "import-device", "--input", str(bundle), "--target", "same", "--scope", "project",
            workspace=work_git, code=2,
        )
        self.assertFalse(res_git["ok"])
        self.assertEqual(res_git["error"], "git_tracked_secret_refusal")
        self.assertFalse(dst_git.exists())


if __name__ == "__main__":
    unittest.main()
