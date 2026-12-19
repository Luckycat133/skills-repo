"""Regression tests for Cycle 1 fixes: cross-source rules, subset .env restore, locked MCP reads, and CLI guards."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import tomllib
import unittest
from unittest.mock import patch

from support import WorkspaceTestCase, load_script_module, run_raw


class Cycle1RegressionTests(WorkspaceTestCase):
    def test_cross_source_rule_conflict_writes_zero_files_and_detects_description_mismatch(self) -> None:
        # Divergent body across two sources for same (scope, kind, slug)
        self.write(
            ".cursor/rules/testing.mdc",
            '---\nglobs: "tests/**/*.py"\nalwaysApply: false\n---\nUse pytest fixtures.\n',
        )
        self.write(
            ".windsurf/rules/testing.md",
            '---\ntrigger: glob\nglobs: "tests/**/*.py"\n---\nUse unittest only.\n',
        )
        res = self.run_cli(
            "migrate", "--source", "cursor,windsurf", "--target", "claude-code",
            "--scope", "project", "--categories", "instructions", "--strict-conflicts",
            code=3,
        )
        self.assertEqual(res["summary"]["migrated"], 0)
        self.assertEqual(res["summary"]["conflict"], 1)
        self.assertEqual(res["conflicts"][0]["reason"], "conflicting_rules_across_sources")
        self.assertFalse((self.ws / ".claude/rules/testing.md").exists())

        # Divergent model_selected description with identical body must also conflict
        ws2 = self.root / "ws_desc"
        ws2.mkdir()
        self.write(
            ws2 / ".cursor/rules/review.mdc",
            "---\ndescription: Trigger on API PRs\nalwaysApply: false\n---\nCheck auth.\n",
        )
        self.write(
            ws2 / ".windsurf/rules/review.md",
            "---\ntrigger: model_decision\ndescription: Trigger on UI PRs\n---\nCheck auth.\n",
        )
        res_desc = self.run_cli(
            "migrate", "--source", "cursor,windsurf", "--target", "antigravity",
            "--scope", "project", "--categories", "instructions", "--strict-conflicts",
            workspace=ws2, code=3,
        )
        self.assertEqual(res_desc["summary"]["migrated"], 0)
        self.assertEqual(res_desc["summary"]["conflict"], 1)
        self.assertEqual(res_desc["conflicts"][0]["reason"], "conflicting_rules_across_sources")
        self.assertFalse((ws2 / ".agents/rules/review.md").exists())

        # Identical rules across two sources coalesce cleanly
        ws3 = self.root / "ws_same"
        ws3.mkdir()
        self.write(
            ws3 / ".cursor/rules/style.mdc",
            '---\nglobs: "src/**/*.py"\nalwaysApply: false\n---\nKeep functions small.\n',
        )
        self.write(
            ws3 / ".windsurf/rules/style.md",
            '---\ntrigger: glob\nglobs: "src/**/*.py"\n---\nKeep functions small.\n',
        )
        first = self.run_cli(
            "migrate", "--source", "cursor,windsurf", "--target", "claude-code",
            "--scope", "project", "--categories", "instructions", "--strict-conflicts",
            workspace=ws3,
        )
        self.assertEqual(first["summary"]["migrated"], 1)
        self.assertTrue((ws3 / ".claude/rules/style.md").is_file())
        again = self.run_cli(
            "migrate", "--source", "cursor,windsurf", "--target", "claude-code",
            "--scope", "project", "--categories", "instructions", "--strict-conflicts",
            workspace=ws3,
        )
        self.assertEqual(again["summary"]["noop"], 1)

    def test_import_device_subset_profile_restores_workspace_dotenv_safely(self) -> None:
        canary = "sk-ant-SUBSET-DOTENV-CANARY-314159"
        self.write(self.home / ".gemini/config/AGENTS.md", "Antigravity user rule.\n")
        self.write("CLAUDE.md", "Claude project rule.\n")
        self.write(".env", f"ANTHROPIC_API_KEY={canary}\nAPP_MODE=test\n")

        bundle = self.root / "multi-profile-bundle"
        exp = run_raw(
            "export-device", "--output", str(bundle),
            "--profiles", "antigravity,claude-code",
            "--workspace", str(self.ws), "--home", str(self.home),
            env=self.env,
        )
        self.assertEqual(exp.returncode, 0, exp.stderr)
        self.assertNotIn(canary, exp.stdout + exp.stderr)
        manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["profiles"][0], "antigravity")
        self.assertIn("claude-code", manifest["profiles"])

        # Restoring non-first profile (--profiles claude-code) must still restore workspace .env
        dst_ws, dst_home = self.root / "dst_ws", self.root / "dst_home"
        dst_ws.mkdir()
        dst_home.mkdir()
        imp = run_raw(
            "import-device", "--input", str(bundle), "--target", "same",
            "--profiles", "claude-code",
            "--workspace", str(dst_ws), "--home", str(dst_home),
            env=self.env,
        )
        self.assertEqual(imp.returncode, 0, imp.stderr)
        self.assertNotIn(canary, imp.stdout + imp.stderr)
        restored_env = dst_ws / ".env"
        self.assertTrue(restored_env.is_file(), "Workspace .env was dropped for non-first profile subset")
        self.assertIn(canary, restored_env.read_text(encoding="utf-8"))
        if os.name != "nt":
            self.assertEqual(os.stat(restored_env).st_mode & 0o777, 0o600)

        # User-only scope must NOT write project .env
        user_ws, user_home = self.root / "user_ws", self.root / "user_home"
        user_ws.mkdir()
        user_home.mkdir()
        self.run_cli(
            "import-device", "--input", str(bundle), "--target", "same",
            "--profiles", "claude-code", "--scope", "user",
            workspace=user_ws, home=user_home,
        )
        self.assertFalse((user_ws / ".env").exists())

        # Unrelated profile not in bundle must NOT write project .env
        miss_ws, miss_home = self.root / "miss_ws", self.root / "miss_home"
        miss_ws.mkdir()
        miss_home.mkdir()
        self.run_cli(
            "import-device", "--input", str(bundle), "--target", "same",
            "--profiles", "cursor",
            workspace=miss_ws, home=miss_home,
        )
        self.assertFalse((miss_ws / ".env").exists())

    def test_mcp_writers_read_existing_snapshot_inside_target_lock(self) -> None:
        mod = load_script_module("migrate_context_lock_test")
        real_lock = mod._locked_target_file

        # TOML target: concurrent server appears right as lock is acquired
        toml_dst = self.ws / ".codex/config.toml"
        self.write(toml_dst, 'approval_policy = "on-request"\n')
        injected_toml = False

        @contextmanager
        def lock_inject_toml(path: Path, *args, **kwargs):
            nonlocal injected_toml
            with real_lock(path, *args, **kwargs) as handle:
                if not injected_toml and path.resolve(strict=False) == toml_dst.resolve(strict=False):
                    injected_toml = True
                    toml_dst.write_text(
                        'approval_policy = "on-request"\n\n[mcp_servers.shared]\ncommand = "concurrent"\n',
                        encoding="utf-8",
                    )
                yield handle

        srv = mod.normalize_mcp_entry("shared", {"command": "incoming"}, "mcpServers")
        backups = mod.BackupManager(None, home=self.home, workspace=self.ws, dry_run=False)
        with patch.object(mod, "_locked_target_file", side_effect=lock_inject_toml):
            res_toml = mod.apply_mcp_servers_to_file(
                [srv], dst_path=toml_dst, dst_key_path="mcp_servers", dst_style="codex_toml", dst_fmt="toml",
                redact_secrets=False, allow_git_tracked_secrets=False,
                claude_local_fallback_file=None, workspace=self.ws, auth_root=self.ws,
                backups=backups, warnings=[], dry_run=False,
            )
        self.assertTrue(injected_toml)
        self.assertEqual(res_toml[0]["outcome"], "conflict")
        parsed_toml = tomllib.loads(toml_dst.read_text(encoding="utf-8"))
        self.assertEqual(parsed_toml["mcp_servers"]["shared"]["command"], "concurrent")

        # JSON target (non-patch-mcp preserve_json_target_shapes=False): concurrent server appears inside lock
        json_dst = self.ws / ".mcp.json"
        self.write(json_dst, {"mcpServers": {}})
        injected_json = False

        @contextmanager
        def lock_inject_json(path: Path, *args, **kwargs):
            nonlocal injected_json
            with real_lock(path, *args, **kwargs) as handle:
                if not injected_json and path.resolve(strict=False) == json_dst.resolve(strict=False):
                    injected_json = True
                    json_dst.write_text(
                        json.dumps({"mcpServers": {"shared": {"command": "concurrent"}}}, indent=2) + "\n",
                        encoding="utf-8",
                    )
                yield handle

        with patch.object(mod, "_locked_target_file", side_effect=lock_inject_json):
            res_json = mod.apply_mcp_servers_to_file(
                [srv], dst_path=json_dst, dst_key_path="mcpServers", dst_style="standard", dst_fmt="json",
                redact_secrets=False, allow_git_tracked_secrets=False,
                claude_local_fallback_file=None, workspace=self.ws, auth_root=self.ws,
                backups=backups, warnings=[], dry_run=False,
                preserve_json_target_shapes=False,
            )
        self.assertTrue(injected_json)
        self.assertEqual(res_json[0]["outcome"], "conflict")
        parsed_json = json.loads(json_dst.read_text(encoding="utf-8"))
        self.assertEqual(parsed_json["mcpServers"]["shared"]["command"], "concurrent")

    def test_json_settings_partial_conflict_reports_note_and_antigravity_settings_redact_secrets(self) -> None:
        canary = "sk-live-AGY-SETTINGS-CANARY-2026"
        src_cfg = self.home / ".gemini/config/config.json"
        self.write(src_cfg, {
            "userSettings": {
                "themeMode": "dark",
                "newOption": "enabled",
                "apiKey": canary,
            }
        })
        bundle = self.root / "agy-settings-bundle"
        exp = run_raw(
            "export-device", "--output", str(bundle), "--profiles", "antigravity",
            "--scope", "user", "--categories", "settings", "--redact-secrets",
            "--workspace", str(self.ws), "--home", str(self.home),
            env=self.env,
        )
        self.assertEqual(exp.returncode, 0, exp.stderr)
        self.assertNotIn(canary, exp.stdout + exp.stderr)
        for f in bundle.rglob("*"):
            if f.is_file():
                self.assertNotIn(canary, f.read_text(encoding="utf-8"), f"Canary leaked in {f.name}")

        # Export unredacted and test import with --redact-secrets AND partial conflict note
        raw_bundle = self.root / "agy-raw-bundle"
        self.run_cli(
            "export-device", "--output", str(raw_bundle), "--profiles", "antigravity",
            "--scope", "user", "--categories", "settings",
        )
        dst_home = self.root / "agy_dst_home"
        dst_home.mkdir()
        dst_cfg = self.write(dst_home / ".gemini/config/config.json", {
            "userSettings": {"themeMode": "light"},
        })
        imp = run_raw(
            "import-device", "--input", str(raw_bundle), "--target", "same",
            "--scope", "user", "--redact-secrets",
            "--workspace", str(self.ws), "--home", str(dst_home),
            env=self.env,
        )
        self.assertEqual(imp.returncode, 0, imp.stderr)
        self.assertNotIn(canary, imp.stdout + imp.stderr)
        payload = json.loads(imp.stdout)
        action = payload["actions"][0]
        self.assertEqual(action["outcome"], "conflict")
        self.assertIn("themeMode", action.get("reason", ""))
        self.assertIn("Added nonconflicting settings", action.get("note", ""))
        final_doc = json.loads(dst_cfg.read_text(encoding="utf-8"))
        self.assertEqual(final_doc["userSettings"]["themeMode"], "light")
        self.assertEqual(final_doc["userSettings"]["newOption"], "enabled")
        self.assertNotIn(canary, dst_cfg.read_text(encoding="utf-8"))

    def test_allow_git_tracked_secrets_forwarded_on_instruction_writers(self) -> None:
        canary = "sk-ant-RULE-SECRET-CANARY-556677"
        subprocess.run(["git", "-C", str(self.ws), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(self.ws), "config", "user.email", "qa@example.com"], check=True)
        subprocess.run(["git", "-C", str(self.ws), "config", "user.name", "QA"], check=True)
        tracked_rule = self.write("CLAUDE.md", "# Existing instructions\n")
        subprocess.run(["git", "-C", str(self.ws), "add", "CLAUDE.md"], check=True)
        subprocess.run(["git", "-C", str(self.ws), "commit", "-q", "-m", "track CLAUDE.md"], check=True)

        self.write(".cursor/rules/auth.mdc", f"---\nalwaysApply: true\n---\nFallback key: {canary}\n")
        refused = run_raw(
            "migrate", "--source", "cursor", "--target", "claude-code",
            "--scope", "project", "--categories", "instructions",
            "--workspace", str(self.ws), "--home", str(self.home),
            env=self.env,
        )
        self.assertEqual(refused.returncode, 2)
        self.assertNotIn(canary, refused.stdout + refused.stderr)
        self.assertEqual(json.loads(refused.stdout)["error"], "git_tracked_secret_refusal")
        self.assertEqual(tracked_rule.read_text(encoding="utf-8"), "# Existing instructions\n")

        allowed = run_raw(
            "migrate", "--source", "cursor", "--target", "claude-code",
            "--scope", "project", "--categories", "instructions", "--allow-git-tracked-secrets",
            "--workspace", str(self.ws), "--home", str(self.home),
            env=self.env,
        )
        self.assertEqual(allowed.returncode, 0, allowed.stderr)
        self.assertNotIn(canary, allowed.stdout + allowed.stderr)
        self.assertIn(canary, tracked_rule.read_text(encoding="utf-8"))
        if os.name != "nt":
            self.assertEqual(os.stat(tracked_rule).st_mode & 0o777, 0o600)

    def test_empty_csv_refusals_patch_mcp_unknown_server_and_sync_skills_cross_scope_conflict(self) -> None:
        # Whitespace/comma-only selections must exit 2
        for cmd_args, expected_err in (
            (("inspect", "--profiles", " , "), "invalid_profiles"),
            (("inspect", "--profiles", "cursor", "--categories", " , "), "invalid_categories"),
            (("migrate", "--source", " , ", "--target", "claude-code"), "invalid_source"),
            (("migrate", "--source", "cursor", "--target", "claude-code", "--categories", " , "), "invalid_categories"),
            (("export-device", "--profiles", " , ", "--output", str(self.root / "out1")), "invalid_profiles"),
            (("export-device", "--profiles", "cursor", "--categories", " , ", "--output", str(self.root / "out2")), "invalid_categories"),
        ):
            with self.subTest(cmd=cmd_args):
                err = self.run_cli(*cmd_args, code=2)
                self.assertEqual(err["error"], expected_err)

        # patch-mcp --servers whitespace/comma-only -> exit 2; unknown server -> deferred (server_not_found)
        src_mcp = self.write("src-mcp.json", {"mcpServers": {"real-srv": {"command": "node"}}})
        dst_mcp = self.ws / "dst-mcp.json"
        bad_srvs = self.run_cli(
            "patch-mcp", "--src-file", str(src_mcp), "--dst-file", str(dst_mcp), "--servers", " , ",
            code=2,
        )
        self.assertEqual(bad_srvs["error"], "invalid_servers")
        missing = self.run_cli(
            "patch-mcp", "--src-file", str(src_mcp), "--dst-file", str(dst_mcp),
            "--servers", "ghost-srv", "--strict-conflicts",
            code=3,
        )
        self.assertEqual(missing["deferred"][0]["id"], "ghost-srv")
        self.assertEqual(missing["deferred"][0]["reason"], "server_not_found")
        self.assertFalse(dst_mcp.exists())

        # sync-skills --scope all with conflicting project + user variants -> 0 written for conflict, unique migrated
        self.write(".cursor/skills/shared-sk/SKILL.md", "---\nname: shared-sk\ndescription: Project\n---\nProject body.\n")
        self.write(self.home / ".cursor/skills/shared-sk/SKILL.md", "---\nname: shared-sk\ndescription: User\n---\nUser body.\n")
        self.write(".cursor/skills/unique-sk/SKILL.md", "---\nname: unique-sk\ndescription: Unique\n---\nUnique body.\n")
        dst_skills = self.ws / ".claude/skills"
        synced = self.run_cli(
            "sync-skills", "--src-profile", "cursor", "--scope", "all",
            "--dst-dir", str(dst_skills), "--skills", "shared-sk,unique-sk,unique-sk",
            "--strict-conflicts",
            code=3,
        )
        self.assertEqual(synced["totals"]["by_outcome"]["conflict"], 1)
        self.assertEqual(synced["totals"]["by_outcome"]["migrated"], 1)
        self.assertEqual(synced["conflicts"][0]["reason"], "conflicting_skill_variants_across_scopes")
        self.assertFalse((dst_skills / "shared-sk").exists())
        self.assertTrue((dst_skills / "unique-sk/SKILL.md").is_file())

    def test_import_device_categories_filter_and_validation(self) -> None:
        canary = "sk-ant-IMPORT-CAT-CANARY-90210"
        self.write("CLAUDE.md", "Project instruction.\n")
        self.write(".claude/skills/helper/SKILL.md", "---\nname: helper\ndescription: Helper\n---\nBody.\n")
        self.write(".mcp.json", {"mcpServers": {"demo": {"command": "node", "args": ["srv.mjs"]}}})
        self.write(".env", f"ANTHROPIC_API_KEY={canary}\nMODE=offline\n")

        bundle = self.root / "cat-bundle"
        exp = run_raw(
            "export-device", "--output", str(bundle), "--profiles", "claude-code",
            "--scope", "project", "--workspace", str(self.ws), "--home", str(self.home),
            env=self.env,
        )
        self.assertEqual(exp.returncode, 0, exp.stderr)
        self.assertNotIn(canary, exp.stdout + exp.stderr)

        # Validation: empty CSV and unknown category exit 2 without writing
        bad_ws = self.root / "bad_cat_ws"
        bad_ws.mkdir()
        self.assertEqual(
            self.run_cli("import-device", "--input", str(bundle), "--target", "same", "--categories", " , ", workspace=bad_ws, code=2)["error"],
            "invalid_categories",
        )
        self.assertEqual(
            self.run_cli("import-device", "--input", str(bundle), "--target", "same", "--categories", "bogus", workspace=bad_ws, code=2)["error"],
            "unknown_category",
        )
        self.assertEqual(list(bad_ws.iterdir()), [])

        # Selective restore: skills,mcp only
        sel_ws = self.root / "sel_cat_ws"
        sel_ws.mkdir()
        sel = run_raw(
            "import-device", "--input", str(bundle), "--target", "same",
            "--categories", "skills,mcp", "--workspace", str(sel_ws), "--home", str(self.home),
            env=self.env,
        )
        self.assertEqual(sel.returncode, 0, sel.stderr)
        self.assertNotIn(canary, sel.stdout + sel.stderr)
        self.assertTrue((sel_ws / ".claude/skills/helper/SKILL.md").is_file())
        self.assertTrue((sel_ws / ".mcp.json").is_file())
        self.assertFalse((sel_ws / "CLAUDE.md").exists())
        self.assertFalse((sel_ws / ".env").exists())

        # Selective restore: env_secrets only (0600, zero canary leak)
        env_ws = self.root / "env_cat_ws"
        env_ws.mkdir()
        env_res = run_raw(
            "import-device", "--input", str(bundle), "--target", "same",
            "--categories", "env_secrets", "--workspace", str(env_ws), "--home", str(self.home),
            env=self.env,
        )
        self.assertEqual(env_res.returncode, 0, env_res.stderr)
        self.assertNotIn(canary, env_res.stdout + env_res.stderr)
        self.assertTrue((env_ws / ".env").is_file())
        self.assertIn(canary, (env_ws / ".env").read_text(encoding="utf-8"))
        if os.name != "nt":
            self.assertEqual(os.stat(env_ws / ".env").st_mode & 0o777, 0o600)
        self.assertFalse((env_ws / "CLAUDE.md").exists())
        self.assertFalse((env_ws / ".mcp.json").exists())

        # Default (all) restores all 4 categories cleanly
        all_ws = self.root / "all_cat_ws"
        all_ws.mkdir()
        all_res = run_raw(
            "import-device", "--input", str(bundle), "--target", "same",
            "--workspace", str(all_ws), "--home", str(self.home),
            env=self.env,
        )
        self.assertEqual(all_res.returncode, 0, all_res.stderr)
        self.assertNotIn(canary, all_res.stdout + all_res.stderr)
        self.assertTrue((all_ws / "CLAUDE.md").is_file())
        self.assertTrue((all_ws / ".claude/skills/helper/SKILL.md").is_file())
        self.assertTrue((all_ws / ".mcp.json").is_file())
        self.assertTrue((all_ws / ".env").is_file())


if __name__ == "__main__":
    unittest.main()
