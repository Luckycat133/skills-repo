"""Tests for Trae CN built-in profile, composable sync-skills, and 16-profile smoke roundtrip."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

from support import load_script_module, run_cli


class TraeCnAndSyncSkillsTests(unittest.TestCase):
    def test_claude_code_to_trae_cn_full_migration_and_exclusions(self) -> None:
        canary = "sk-ant-TRAE-CANARY-11223344"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws, home = base / "ws", base / "home"
            ws.mkdir()
            home.mkdir()

            # Claude Code project + user fixtures
            (ws / "CLAUDE.md").write_text("Project coding rules.\n", encoding="utf-8")
            (ws / ".claude" / "rules").mkdir(parents=True)
            (ws / ".claude" / "rules" / "py.md").write_text(
                '---\npaths:\n  - "*.py"\n  - "tests/**/*.py"\n---\nUse dataclasses.\n',
                encoding="utf-8",
            )
            (home / ".claude").mkdir(parents=True)
            (home / ".claude" / "CLAUDE.md").write_text("Global Claude guidelines.\n", encoding="utf-8")

            # Skills (project + user) including manual skill
            proj_sk = ws / ".claude" / "skills" / "deploy-check"
            (proj_sk / "scripts").mkdir(parents=True)
            (proj_sk / "SKILL.md").write_text(
                "---\nname: deploy-check\ndescription: Run deploy checks.\n---\nCheck build.\n",
                encoding="utf-8",
            )
            (proj_sk / "scripts" / "run.sh").write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
            os.chmod(proj_sk / "scripts" / "run.sh", 0o755)

            user_sk = home / ".claude" / "skills" / "doc-helper"
            user_sk.mkdir(parents=True)
            (user_sk / "SKILL.md").write_text(
                "---\nname: doc-helper\ndescription: Format docs cleanly.\n---\nKeep headings concise.\n",
                encoding="utf-8",
            )

            # Commands & agents
            (home / ".claude" / "commands").mkdir(parents=True)
            (home / ".claude" / "commands" / "review.md").write_text("Review diff carefully.\n", encoding="utf-8")
            (home / ".claude" / "agents").mkdir(parents=True)
            (home / ".claude" / "agents" / "auditor.md").write_text(
                "---\nname: auditor\ndescription: Audit files.\ntools: Read, Grep\n---\nAudit cleanly.\n",
                encoding="utf-8",
            )

            # Hooks (must stay parked unless --activate-hooks)
            (ws / ".claude" / "settings.json").write_text(
                json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo hi"}]}]}}),
                encoding="utf-8",
            )

            # MCP (user) with secret
            (home / ".claude.json").write_text(
                json.dumps({
                    "mcpServers": {
                        "context7": {"command": "npx", "args": ["-y", "@upstash/context7"], "env": {"API_KEY": canary}},
                    }
                }),
                encoding="utf-8",
            )

            # Trae CN runtime/token/builtin files that must be excluded on inspect
            (home / ".trae-cn" / "builtin_skills" / "arkcli").mkdir(parents=True)
            (home / ".trae-cn" / "builtin_skills" / "arkcli" / "SKILL.md").write_text("---\nname: arkcli\n---\n", encoding="utf-8")
            (home / ".trae-cn" / "trae-jwt-token").write_text("jwt-secret-placeholder\n", encoding="utf-8")
            (home / ".trae-cn" / "hub_event_cache").mkdir(parents=True)

            code, mig, err = run_cli(
                "migrate", "--source", "claude-code", "--target", "trae-cn",
                "--workspace", str(ws), "--home", str(home), "--scope", "all",
            )
            self.assertEqual(code, 0, err)
            self.assertTrue(mig["ok"])
            self.assertNotIn(canary, json.dumps(mig) + err)

            # Skills migrated cleanly
            self.assertTrue((ws / ".trae" / "skills" / "deploy-check" / "SKILL.md").is_file())
            self.assertTrue((home / ".trae-cn" / "skills" / "doc-helper" / "SKILL.md").is_file())
            # Glob-scoped rule preserved (globs + alwaysApply: false)
            rule_txt = (ws / ".trae" / "rules" / "py.md").read_text(encoding="utf-8")
            self.assertIn("globs:", rule_txt)
            self.assertIn("alwaysApply: false", rule_txt)
            # User instruction mapped to ~/.trae-cn/user_rules.md
            self.assertIn("Global Claude guidelines.", (home / ".trae-cn" / "user_rules.md").read_text(encoding="utf-8"))
            # Hooks handed off cleanly (NO live .trae/hooks.json and NO stray .migration-review/ folder)
            self.assertFalse((ws / ".trae" / "hooks.json").exists())
            self.assertFalse((ws / ".migration-review").exists())
            self.assertFalse((home / ".agent-skills-setup-backups").exists())
            self.assertTrue(any(a["category"] == "hooks" and a["outcome"] == "agent_handoff" for a in mig.get("agent_handoff", [])))
            # Commands & agents copied to Trae CN user dirs
            self.assertTrue((home / ".trae-cn" / "commands" / "review.md").is_file())
            self.assertTrue((home / ".trae-cn" / "agents" / "auditor.md").is_file())

            # Global MCP written to OS-specific Trae CN User mcp.json with 0600 permissions
            if sys.platform == "darwin":
                expected_mcp = home / "Library/Application Support/Trae CN/User/mcp.json"
            elif os.name == "nt":
                expected_mcp = home / "AppData/Roaming/Trae CN/User/mcp.json"
            else:
                expected_mcp = home / ".config/Trae CN/User/mcp.json"
            self.assertTrue(expected_mcp.is_file(), f"Missing Trae CN global MCP at {expected_mcp}")
            if os.name != "nt":
                self.assertEqual(stat.S_IMODE(expected_mcp.stat().st_mode), 0o600)
            mcp_doc = json.loads(expected_mcp.read_text(encoding="utf-8"))
            self.assertEqual(mcp_doc["mcpServers"]["context7"]["env"]["API_KEY"], canary)

            # Repeat run must be noop / agent_handoff (no conflicts)
            code2, mig2, err2 = run_cli(
                "migrate", "--source", "claude-code", "--target", "trae-cn",
                "--workspace", str(ws), "--home", str(home), "--scope", "all",
            )
            self.assertEqual(code2, 0, err2)
            self.assertEqual(mig2["conflicts"], [])
            self.assertTrue(all(a["outcome"] in ("noop", "agent_handoff") for a in mig2["actions"]))

            # Inspect trae-cn confirms excluded built-in & jwt token
            code3, insp, err3 = run_cli(
                "inspect", "--profiles", "trae-cn", "--workspace", str(ws), "--home", str(home), "--summary",
            )
            self.assertEqual(code3, 0, err3)
            self.assertGreaterEqual(insp["totals"]["by_category"]["skills"], 2)
            self.assertGreaterEqual(insp["profiles"][0]["counts"]["excluded"], 2)

    def test_sync_skills_composable_for_any_tool(self) -> None:
        canary = "sk-sync-CANARY-99112233"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws, home = base / "ws", base / "home"
            ws.mkdir()
            home.mkdir()

            # Create two skills under ~/.claude/skills (one without frontmatter, one with secret in helper)
            sk1 = home / ".claude" / "skills" / "plain-skill"
            sk1.mkdir(parents=True)
            (sk1 / "SKILL.md").write_text("# Plain Title\nAnalyze logs quickly.\n", encoding="utf-8")

            sk2 = home / ".claude" / "skills" / "secret-skill"
            (sk2 / "scripts").mkdir(parents=True)
            (sk2 / "SKILL.md").write_text("---\nname: secret-skill\ndescription: Has helper.\n---\nRun.\n", encoding="utf-8")
            (sk2 / "scripts" / "run.py").write_text(f'TOKEN = "{canary}"\n', encoding="utf-8")
            os.chmod(sk2 / "scripts" / "run.py", 0o755)

            dst_dir = base / "custom-tool" / "skills"

            # 1) Dry-run writes nothing
            c0, r0, e0 = run_cli(
                "sync-skills", "--src-profile", "claude", "--scope", "user",
                "--dst-dir", str(dst_dir), "--workspace", str(ws), "--home", str(home), "--dry-run",
            )
            self.assertEqual(c0, 0, e0)
            self.assertEqual(r0["totals"]["by_outcome"]["migrated"], 2)
            self.assertFalse(dst_dir.exists())

            # 2) Sync plain-skill with --synthesize-frontmatter
            c1, r1, e1 = run_cli(
                "sync-skills", "--src-profile", "claude", "--scope", "user",
                "--dst-dir", str(dst_dir), "--skills", "plain-skill", "--synthesize-frontmatter",
                "--workspace", str(ws), "--home", str(home),
            )
            self.assertEqual(c1, 0, e1)
            self.assertTrue((dst_dir / "plain-skill" / "SKILL.md").is_file())
            plain_out = (dst_dir / "plain-skill" / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("name: plain-skill", plain_out)
            self.assertIn("Analyze logs quickly.", plain_out)

            # 3) Sync from --src-dir with --redact-secrets
            c2, r2, e2 = run_cli(
                "sync-skills", "--src-dir", str(home / ".claude" / "skills"),
                "--dst-dir", str(dst_dir), "--skills", "secret-skill,missing-skill", "--redact-secrets",
                "--workspace", str(ws), "--home", str(home),
            )
            self.assertEqual(c2, 0, e2)
            self.assertNotIn(canary, json.dumps(r2) + e2)
            run_py = (dst_dir / "secret-skill" / "scripts" / "run.py").read_text(encoding="utf-8")
            self.assertNotIn(canary, run_py)
            self.assertEqual(len(r2["deferred"]), 1)
            self.assertEqual(r2["deferred"][0]["id"], "missing-skill")

            # 4) Divergent target causes conflict (no overwrite); identical is noop
            (dst_dir / "plain-skill" / "SKILL.md").write_text("modified locally\n", encoding="utf-8")
            c3, r3, e3 = run_cli(
                "sync-skills", "--src-dir", str(home / ".claude" / "skills"),
                "--dst-dir", str(dst_dir), "--skills", "plain-skill", "--synthesize-frontmatter",
                "--workspace", str(ws), "--home", str(home), "--strict-conflicts",
            )
            self.assertEqual(c3, 3, e3)
            self.assertEqual(r3["conflicts"][0]["id"], "plain-skill")
            self.assertEqual((dst_dir / "plain-skill" / "SKILL.md").read_text(encoding="utf-8"), "modified locally\n")

    def test_sync_explicit_empty_selection_never_copies_all_skills(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src, dst, home = root / "src", root / "dst", root / "home"
            home.mkdir()
            for name in ("alpha", "beta"):
                folder = src / name
                folder.mkdir(parents=True)
                (folder / "SKILL.md").write_text("# " + name + "\n", encoding="utf-8")

            def sync(*opts):
                return run_cli("sync-skills", "--src-dir", str(src), "--dst-dir", str(dst),
                               "--workspace", str(root), "--home", str(home), *opts)

            for raw in ("", "  ", " , , "):
                for mode in ((), ("--dry-run",), ("--strict-conflicts",)):
                    with self.subTest(raw=raw, mode=mode):
                        code, report, err = sync("--skills", raw, *mode)
                        self.assertEqual(code, 2, (report, err))
                        self.assertEqual(report["error"], "invalid_skills")
                        self.assertFalse(dst.exists())

            dst.mkdir()
            manual = dst / "unrelated.md"
            manual.write_bytes(b"original destination bytes\r\n")
            for raw in ("", ",", "   "):
                self.assertEqual(sync("--skills", raw)[0], 2)
                self.assertEqual(list(dst.iterdir()), [manual])
                self.assertEqual(manual.read_bytes(), b"original destination bytes\r\n")

            code, _, err = sync("--skills", " alpha, ")
            self.assertEqual(code, 0, err)
            self.assertEqual(sorted(p.name for p in dst.iterdir()), ["alpha", "unrelated.md"])
            code, _, err = sync()  # Only omission means all discovered Skills.
            self.assertEqual(code, 0, err)
            self.assertEqual(sorted(p.name for p in dst.iterdir()), ["alpha", "beta", "unrelated.md"])

    def test_all_builtin_profiles_smoke_roundtrip(self) -> None:
        mod = load_script_module()
        profiles = list(mod.CANONICAL_PROFILES)
        self.assertEqual(len(profiles), 55)
        for p in (
            "trae-cn", "trae", "kiro", "junie", "codebuddy", "codebuddy-ide", "qoder", "qoder-cn",
            "roo-code", "augment-code", "factory-droid", "continue", "amp", "goose", "devin",
            "warp", "openhands", "aider", "comate", "minimax-code", "mistral-vibe", "crush",
            "forge", "codely", "zcode",
        ):
            self.assertIn(p, profiles)

        import shutil

        base = Path(tempfile.mkdtemp(prefix="smoke-profiles-"))
        skill_src = (
            "---\nname: smoke-skill\ndescription: Smoke test skill.\n---\nFollow instructions.\n"
        )
        mcp_src = json.dumps({"mcpServers": {"smoke-mcp": {"command": "npx", "args": ["-y", "smoke"]}}})
        try:
            for prof in profiles:
                with self.subTest(profile=prof):
                    pdir = base / prof
                    ws1, home1 = pdir / "ws1", pdir / "home1"
                    ws2, home2 = pdir / "ws2", pdir / "home2"
                    sk = ws1 / ".claude" / "skills" / "smoke-skill"
                    sk.mkdir(parents=True)
                    home1.mkdir(parents=True)
                    ws2.mkdir(parents=True)
                    home2.mkdir(parents=True)

                    # Seed minimal Claude Code source project Skill, rule, MCP
                    (ws1 / "CLAUDE.md").write_text("Shared root note.\n", encoding="utf-8")
                    (sk / "SKILL.md").write_text(skill_src, encoding="utf-8")
                    (ws1 / ".mcp.json").write_text(mcp_src, encoding="utf-8")

                    c_m, d_m, e_m = run_cli(
                        "migrate", "--source", "claude-code", "--target", prof,
                        "--workspace", str(ws1), "--home", str(home1),
                        "--scope", "project", "--categories", "instructions,skills,mcp",
                    )
                    self.assertEqual(c_m, 0, f"{prof} migrate failed: {e_m}")
                    self.assertTrue(d_m["ok"])
                    self.assertEqual(d_m["conflicts"], [])
                    self.assertFalse((ws1 / ".migration-review").exists())
                    self.assertFalse((home1 / ".agent-skills-setup-backups").exists())

                    c_i, d_i, e_i = run_cli(
                        "inspect", "--profiles", prof, "--workspace", str(ws1), "--home", str(home1), "--summary",
                    )
                    self.assertEqual(c_i, 0, f"{prof} inspect failed: {e_i}")
                    self.assertTrue(d_i["ok"])

                    bundle = pdir / "bundle"
                    c_ex, d_ex, e_ex = run_cli(
                        "export-device", "--profiles", prof, "--workspace", str(ws1), "--home", str(home1),
                        "--scope", "all", "--output", str(bundle),
                    )
                    self.assertEqual(c_ex, 0, f"{prof} export-device failed: {e_ex}")
                    self.assertTrue((bundle / "MIGRATION.md").is_file())

                    c_im, d_im, e_im = run_cli(
                        "import-device", "--input", str(bundle), "--target", "same",
                        "--workspace", str(ws2), "--home", str(home2),
                    )
                    self.assertEqual(c_im, 0, f"{prof} import-device failed: {e_im}")
                    self.assertTrue(d_im["ok"])
                    self.assertEqual(d_im["conflicts"], [])
                    self.assertFalse((ws2 / ".migration-review").exists())
                    self.assertFalse((home2 / ".agent-skills-setup-backups").exists())
                    # Verify full-copy (zero symlinks anywhere under migrated targets)
                    for root_dir in (ws2, home2):
                        for dirpath, dirnames, filenames in os.walk(root_dir, followlinks=False):
                            dp = Path(dirpath)
                            self.assertFalse(dp.is_symlink(), f"Unexpected symlink dir for {prof}: {dp}")
                            for name in (*dirnames, *filenames):
                                entry = dp / name
                                self.assertFalse(entry.is_symlink(), f"Unexpected symlink created for {prof}: {entry}")
        finally:
            shutil.rmtree(base, ignore_errors=True)

    def test_strict_boundary_no_stray_dirs_and_agent_handoff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws, home = base / "ws", base / "home"
            ws.mkdir()
            home.mkdir()

            # Untouched sibling IDEs (cursor + codex) must NEVER be modified when targeting trae-cn or importing --profiles claude-code
            (home / ".cursor" / "rules").mkdir(parents=True)
            cursor_sentinel = home / ".cursor" / "rules" / "keep.mdc"
            cursor_sentinel.write_text("---\nalwaysApply: true\n---\nUntouched Cursor.\n", encoding="utf-8")
            (home / ".codex").mkdir(parents=True)
            codex_sentinel = home / ".codex" / "config.toml"
            codex_sentinel.write_text('model = "gpt-5.4"\n', encoding="utf-8")

            # Seed Claude Code with a restricted agent (isolation + permissionMode) that must emit agent_handoff cleanly
            (home / ".claude" / "skills" / "ok-skill").mkdir(parents=True)
            (home / ".claude" / "skills" / "ok-skill" / "SKILL.md").write_text(
                "---\nname: ok-skill\ndescription: Clean skill.\n---\nRun clean.\n", encoding="utf-8",
            )
            (home / ".claude" / "agents").mkdir(parents=True)
            (home / ".claude" / "agents" / "isolated.md").write_text(
                "---\nname: isolated\ndescription: Isolated agent.\nisolation: worktree\npermissionMode: acceptEdits\ntools: Read, CustomMCP\n---\nIsolate.\n",
                encoding="utf-8",
            )

            c, out, err = run_cli(
                "migrate", "--source", "claude-code", "--target", "trae-cn",
                "--workspace", str(ws), "--home", str(home), "--scope", "all",
            )
            self.assertEqual(c, 0, err)
            self.assertTrue((home / ".trae-cn" / "skills" / "ok-skill" / "SKILL.md").is_file())
            self.assertFalse((home / ".trae-cn" / "agents" / "isolated.md").exists())
            handoffs = [a for a in out["agent_handoff"] if a["id"] == "isolated.md"]
            self.assertEqual(len(handoffs), 1)
            self.assertEqual(handoffs[0]["target_profile"], "trae-cn")
            self.assertIn("source_path", handoffs[0])
            self.assertIn("guidance", handoffs[0])

            # Export multi-profile bundle, then import --profiles claude-code into fresh home: codex/cursor must stay absent
            bundle = base / "multi-bundle"
            c_ex, _, e_ex = run_cli(
                "export-device", "--profiles", "claude-code,cursor,codex",
                "--workspace", str(ws), "--home", str(home), "--scope", "user", "--output", str(bundle),
            )
            self.assertEqual(c_ex, 0, e_ex)

            new_ws, new_home = base / "new_ws", base / "new_home"
            new_ws.mkdir()
            new_home.mkdir()
            c_im, d_im, e_im = run_cli(
                "import-device", "--input", str(bundle), "--target", "same",
                "--profiles", "claude-code", "--workspace", str(new_ws), "--home", str(new_home),
            )
            self.assertEqual(c_im, 0, e_im)
            self.assertTrue((new_home / ".claude" / "skills" / "ok-skill" / "SKILL.md").is_file())
            self.assertFalse((new_home / ".cursor").exists())
            self.assertFalse((new_home / ".codex").exists())
            self.assertFalse((new_ws / ".migration-review").exists())
            self.assertFalse((new_home / ".agent-skills-setup-backups").exists())
            self.assertEqual(cursor_sentinel.read_text(encoding="utf-8"), "---\nalwaysApply: true\n---\nUntouched Cursor.\n")
            self.assertEqual(codex_sentinel.read_text(encoding="utf-8"), 'model = "gpt-5.4"\n')

    def test_kiro_junie_codebuddy_qoder_augment_trae_rules_and_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws, home = base / "ws", base / "home"
            ws.mkdir()
            home.mkdir()

            # 1) Kiro steering <-> Claude paths & manual steering
            (ws / ".kiro" / "steering").mkdir(parents=True)
            (ws / ".kiro" / "steering" / "api.md").write_text(
                '---\ninclusion: fileMatch\nfileMatchPattern: "src/api/*.ts"\n---\nValidate DTOs.\n',
                encoding="utf-8",
            )
            (ws / ".kiro" / "steering" / "release.md").write_text(
                "---\ninclusion: manual\n---\nTag release.\n",
                encoding="utf-8",
            )
            c1, _, e1 = run_cli(
                "migrate", "--source", "kiro", "--target", "claude-code",
                "--workspace", str(ws), "--home", str(home), "--scope", "project",
            )
            self.assertEqual(c1, 0, e1)
            self.assertIn('"src/api/*.ts"', (ws / ".claude" / "rules" / "api.md").read_text(encoding="utf-8"))
            self.assertIn("disable-model-invocation: true", (ws / ".claude" / "skills" / "release" / "SKILL.md").read_text(encoding="utf-8"))

            # Round-trip Claude -> Kiro renders fileMatch
            (ws / ".claude" / "rules" / "py.md").write_text('---\npaths:\n  - "*.py"\n---\nUse ruff.\n', encoding="utf-8")
            c2, _, e2 = run_cli(
                "migrate", "--source", "claude-code", "--target", "kiro",
                "--workspace", str(ws), "--home", str(home), "--scope", "project",
            )
            self.assertEqual(c2, 0, e2)
            self.assertIn("inclusion: fileMatch", (ws / ".kiro" / "steering" / "py.md").read_text(encoding="utf-8"))
            self.assertIn("fileMatchPattern:", (ws / ".kiro" / "steering" / "py.md").read_text(encoding="utf-8"))

            # 2) Augment user-scope glob MUST emit agent_handoff (user rules always apply!)
            (home / ".claude" / "rules").mkdir(parents=True)
            (home / ".claude" / "rules" / "sql.md").write_text('---\npaths:\n  - "*.sql"\n---\nCheck SQL.\n', encoding="utf-8")
            c3, d3, e3 = run_cli(
                "migrate", "--source", "claude-code", "--target", "augment-code",
                "--workspace", str(ws), "--home", str(home), "--scope", "user",
            )
            self.assertEqual(c3, 0, e3)
            self.assertFalse((home / ".augment" / "rules" / "sql.md").exists())
            self.assertTrue(any(a["id"] == "sql" and a["outcome"] == "agent_handoff" and "augment_user_rules" in a["reason"] for a in d3["agent_handoff"]))

            # 3) Qoder CN (.lingma), Junie, CodeBuddy, TRAE International Skill migration
            (home / ".claude" / "skills" / "shared-sk").mkdir(parents=True)
            (home / ".claude" / "skills" / "shared-sk" / "SKILL.md").write_text(
                "---\nname: shared-sk\ndescription: Cross IDE.\n---\nRun.\n", encoding="utf-8",
            )
            c4, _, e4 = run_cli(
                "migrate", "--source", "claude-code", "--target", "qoder-cn,junie,codebuddy,trae",
                "--workspace", str(ws), "--home", str(home), "--scope", "user", "--categories", "skills",
            )
            self.assertEqual(c4, 0, e4)
            self.assertTrue((home / ".lingma" / "skills" / "shared-sk" / "SKILL.md").is_file())
            self.assertTrue((home / ".junie" / "skills" / "shared-sk" / "SKILL.md").is_file())
            self.assertTrue((home / ".codebuddy" / "skills" / "shared-sk" / "SKILL.md").is_file())
            self.assertTrue((home / ".trae" / "skills" / "shared-sk" / "SKILL.md").is_file())

    def test_inspect_list_profiles_and_copy_files_primitive(self) -> None:
        canary = "sk-copy-CANARY-77889900"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws, home = base / "ws", base / "home"
            ws.mkdir()
            home.mkdir()

            c_lp, d_lp, e_lp = run_cli("inspect", "--list-profiles")
            self.assertEqual(c_lp, 0, e_lp)
            self.assertEqual(len(d_lp["canonical_profiles"]), 55)
            self.assertIn("antigravity", d_lp["canonical_profiles"])
            self.assertIn("trae-cn", d_lp["canonical_profiles"])
            for invented in ("anti", "agy", "cc", "cx", "traecn"):
                self.assertNotIn(invented, d_lp["aliases"])

            src_dir = base / "forge-cmds"
            src_dir.mkdir()
            (src_dir / "deploy.md").write_text(f"API_KEY={canary}\nRun deploy.\n", encoding="utf-8")
            (src_dir / "run.sh").write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
            os.chmod(src_dir / "run.sh", 0o755)
            dst_dir = home / ".qoder" / "commands"

            # 1) Full-copy directory out-of-band (0600 secret file, zero stdout secret leak, zero symlinks)
            c_cp, d_cp, e_cp = run_cli(
                "copy-files", "--src", str(src_dir), "--dst", str(dst_dir),
                "--workspace", str(ws), "--home", str(home),
            )
            self.assertEqual(c_cp, 0, e_cp)
            self.assertNotIn(canary, json.dumps(d_cp) + e_cp)
            deploy_dst = dst_dir / "deploy.md"
            self.assertTrue(deploy_dst.is_file() and not deploy_dst.is_symlink())
            self.assertIn(canary, deploy_dst.read_text(encoding="utf-8"))
            copied_script = dst_dir / "run.sh"
            self.assertEqual(copied_script.read_bytes(), (src_dir / "run.sh").read_bytes())
            if os.name == "nt":
                # Query the result independently of the helper, using native NTFS ACLs.
                permissions = subprocess.check_output(
                    ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                     "$ErrorActionPreference = 'Stop'; "
                     "$acl = [System.IO.File]::GetAccessControl($env:FIXTURE_FILE); "
                     "$sid = [System.Security.Principal.SecurityIdentifier]; "
                     "[System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value; "
                     "foreach ($rule in $acl.GetAccessRules($true, $true, $sid)) { "
                     "if ($rule.AccessControlType -eq 'Allow') { $rule.IdentityReference.Value } }"],
                    env={**os.environ, "FIXTURE_FILE": str(deploy_dst)}, text=True,
                )
                user, *allowed = permissions.splitlines()
                self.assertTrue(allowed)
                self.assertLessEqual(set(allowed), {user, "S-1-3-4", "S-1-5-18", "S-1-5-32-544"})

                # An existing shared directory must never receive the private payload.
                shared = home / "shared"
                shared.mkdir()
                subprocess.run(["icacls.exe", str(shared), "/grant", "*S-1-1-0:(OI)(CI)R"],
                               check=True, capture_output=True)
                c_shared, d_shared, e_shared = run_cli(
                    "copy-files", "--src", str(src_dir / "deploy.md"), "--dst", str(shared),
                    "--workspace", str(ws), "--home", str(home),
                )
                self.assertEqual(c_shared, 2, e_shared)
                self.assertEqual(d_shared["error"], "unsafe_windows_acl")
                self.assertNotIn(canary, json.dumps(d_shared) + e_shared)
                self.assertEqual(list(shared.iterdir()), [])

                # A matching existing file with broader permissions cannot pass as a safe no-op.
                exposed = home / "existing.md"
                exposed.write_bytes((src_dir / "deploy.md").read_bytes())
                subprocess.run(["icacls.exe", str(exposed), "/grant", "*S-1-1-0:R"],
                               check=True, capture_output=True)
                c_noop, d_noop, e_noop = run_cli(
                    "copy-files", "--src", str(src_dir / "deploy.md"), "--dst", str(exposed),
                    "--workspace", str(ws), "--home", str(home),
                )
                self.assertEqual(c_noop, 2, e_noop)
                self.assertEqual(d_noop["error"], "unsafe_windows_acl")
                self.assertNotIn(canary, json.dumps(d_noop) + e_noop)
            else:
                self.assertEqual(deploy_dst.stat().st_mode & 0o777, 0o600)
                self.assertTrue(copied_script.stat().st_mode & 0o100)

            # 2) Divergent file causes conflict without overwriting; identical is noop
            deploy_dst.write_text("custom\n", encoding="utf-8")
            c_cf, d_cf, e_cf = run_cli(
                "copy-files", "--src", str(src_dir / "deploy.md"), "--dst", str(deploy_dst),
                "--workspace", str(ws), "--home", str(home), "--strict-conflicts",
            )
            self.assertEqual(c_cf, 3, e_cf)
            self.assertEqual(d_cf["conflicts"][0]["outcome"], "conflict")
            self.assertEqual(deploy_dst.read_text(encoding="utf-8"), "custom\n")

            # 3) --redact-secrets strips canary cleanly
            redacted_dst = home / ".qoder" / "deploy-redacted.md"
            c_rd, d_rd, e_rd = run_cli(
                "copy-files", "--src", str(src_dir / "deploy.md"), "--dst", str(redacted_dst),
                "--workspace", str(ws), "--home", str(home), "--redact-secrets",
            )
            self.assertEqual(c_rd, 0, e_rd)
            self.assertNotIn(canary, redacted_dst.read_text(encoding="utf-8"))

    def test_official_doc_path_and_semantic_fixes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws, home = base / "ws", base / "home"
            ws.mkdir()
            home.mkdir()

            # 1) Kiro inclusion: auto round-trip (model_selected <-> Kiro auto)
            (ws / ".kiro" / "steering").mkdir(parents=True)
            (ws / ".kiro" / "steering" / "perf.md").write_text(
                "---\ninclusion: auto\ndescription: Performance budgets\n---\nAvoid N+1 queries.\n",
                encoding="utf-8",
            )
            c1, _, e1 = run_cli(
                "migrate", "--source", "kiro", "--target", "claude-code",
                "--workspace", str(ws), "--home", str(home), "--scope", "project",
            )
            self.assertEqual(c1, 0, e1)
            self.assertTrue((ws / ".claude" / "skills" / "perf" / "SKILL.md").is_file())

            (ws / ".cursor" / "rules").mkdir(parents=True)
            (ws / ".cursor" / "rules" / "db.mdc").write_text(
                "---\ndescription: DB index tips\nalwaysApply: false\n---\nUse partial indexes.\n",
                encoding="utf-8",
            )
            c2, _, e2 = run_cli(
                "migrate", "--source", "cursor", "--target", "kiro",
                "--workspace", str(ws), "--home", str(home), "--scope", "project",
            )
            self.assertEqual(c2, 0, e2)
            db_kiro = (ws / ".kiro" / "steering" / "db.md").read_text(encoding="utf-8")
            self.assertIn("inclusion: auto", db_kiro)
            self.assertIn("description: DB index tips", db_kiro)

            # 2) Roo Code glob-scoped rules emit agent_handoff (never widen silently into always-on)
            (ws / ".claude" / "rules").mkdir(parents=True)
            (ws / ".claude" / "rules" / "go.md").write_text(
                '---\npaths:\n  - "*.go"\n---\nUse errwrap.\n', encoding="utf-8",
            )
            c3, d3, e3 = run_cli(
                "migrate", "--source", "claude-code", "--target", "roo-code",
                "--workspace", str(ws), "--home", str(home), "--scope", "project", "--categories", "instructions",
            )
            self.assertEqual(c3, 0, e3)
            self.assertFalse((ws / ".roo" / "rules" / "go.md").exists())
            self.assertTrue(any(a["id"] == "go" and a["outcome"] == "agent_handoff" for a in d3["agent_handoff"]))

            # 3) Junie primary .junie/AGENTS.md + legacy .junie/guidelines.md discovery
            (ws / "CLAUDE.md").write_text("Root project standard.\n", encoding="utf-8")
            c4, _, e4 = run_cli(
                "migrate", "--source", "claude-code", "--target", "junie",
                "--workspace", str(ws), "--home", str(home), "--scope", "project", "--categories", "instructions",
            )
            self.assertEqual(c4, 0, e4)
            self.assertTrue((ws / ".junie" / "AGENTS.md").is_file())
            (ws / ".junie" / "guidelines.md").write_text("Legacy Junie note.\n", encoding="utf-8")
            c5, d5, e5 = run_cli(
                "inspect", "--profiles", "junie", "--workspace", str(ws), "--home", str(home), "--scope", "project",
            )
            self.assertEqual(c5, 0, e5)
            instr_sources = [r["source"] for r in d5["profiles"][0]["instructions"]]
            self.assertTrue(any(".junie/AGENTS.md" in s for s in instr_sources))
            self.assertTrue(any(".junie/guidelines.md" in s for s in instr_sources))

            # 4) Antigravity reads legacy serverUrl and writes canonical url
            (ws / ".mcp.json").write_text(
                json.dumps({"mcpServers": {"legacy-ag": {"serverUrl": "https://ag.example.com/mcp"}}}),
                encoding="utf-8",
            )
            c6, _, e6 = run_cli(
                "migrate", "--source", "claude-code", "--target", "antigravity",
                "--workspace", str(ws), "--home", str(home), "--scope", "project", "--categories", "mcp",
            )
            self.assertEqual(c6, 0, e6)
            ag_mcp = json.loads((ws / ".agents" / "mcp_config.json").read_text(encoding="utf-8"))
            self.assertEqual(ag_mcp["mcpServers"]["legacy-ag"]["url"], "https://ag.example.com/mcp")
            self.assertNotIn("serverUrl", ag_mcp["mcpServers"]["legacy-ag"])


if __name__ == "__main__":
    unittest.main()
