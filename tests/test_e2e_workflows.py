"""End-to-end tests: single-sentence multi-profile workflows, 15-profile fan-out, and eval fixture runs."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import tempfile
import tomllib
import unittest

from support import ROOT, WorkspaceTestCase, run_cli


class EndToEndWorkflowTests(WorkspaceTestCase):
    def test_migrate_alias_targets_are_processed_once_in_first_seen_order(self) -> None:
        original = "---\nname: fixture\ndescription: Offline review\n---\nReview example.\n"
        source = self.write(".cursor/skills/fixture/SKILL.md", original)
        args = ("--source", "cursor", "--target", "claude,codex,Claude-Code",
                "--scope", "project", "--categories", "skills")

        preview = self.run_cli("migrate", *args, "--dry-run")
        self.assertEqual([(a["target_profile"], a["outcome"]) for a in preview["actions"]],
                         [("claude-code", "migrated"), ("codex", "migrated")])
        self.assertFalse((self.ws / ".claude").exists())
        self.assertFalse((self.ws / ".agents").exists())

        applied = self.run_cli("migrate", *args)
        self.assertEqual(applied["actions"], preview["actions"])
        for action in applied["actions"]:
            self.assertEqual((Path(action["destination"]) / "SKILL.md").read_bytes(), source.read_bytes())

        again = self.run_cli("migrate", *args)
        self.assertEqual([(a["target_profile"], a["outcome"]) for a in again["actions"]],
                         [("claude-code", "noop"), ("codex", "noop")])
        self.assertEqual(source.read_text(encoding="utf-8"), original)

    def test_scoped_rule_keeps_glob_after_indented_frontmatter_delimiter(self) -> None:
        original = (
            "---\n"
            "description: |-\n"
            "  Review examples that use a Markdown divider.\n"
            "  ---\n"
            "  Notes for this scoped check.\n"
            'globs: "docs/**/*.md"\n'
            "alwaysApply: false\n"
            "---  \n"
            "\n"
            "Use the project glossary when editing examples.\n"
        )
        source = self.write(".cursor/rules/example-review.mdc", original)
        root_instructions = self.write("CLAUDE.md", "# Preserve existing instructions.\n")
        args = ("--source", "cursor", "--target", "claude-code",
                "--scope", "project", "--categories", "instructions")

        preview = self.run_cli("migrate", *args, "--dry-run")
        self.assertFalse((self.ws / ".claude").exists())
        result = self.run_cli("migrate", *args)
        self.assertEqual(result["actions"], preview["actions"])

        rule = self.ws / ".claude/rules/example-review.md"
        self.assertTrue(rule.is_file(), result["actions"])
        migrated = rule.read_text(encoding="utf-8")
        self.assertIn('"docs/**/*.md"', migrated)
        self.assertTrue(migrated.endswith("Use the project glossary when editing examples.\n"))
        self.assertNotIn("alwaysApply", migrated)
        self.assertNotIn("Notes for this scoped check.", migrated)
        self.assertEqual(root_instructions.read_text(encoding="utf-8"), "# Preserve existing instructions.\n")
        self.assertEqual(source.read_text(encoding="utf-8"), original)
        self.assertEqual(self.run_cli("migrate", *args)["actions"][0]["outcome"], "noop")

    def test_one_sentence_full_cursor_to_claude_and_codex_workflow(self) -> None:
        canary = "sk-ant-E2E-WORKFLOW-KEY-776655"
        self.write(".cursor/skills/agent-skills-setup/SKILL.md", "---\nname: agent-skills-setup\ndescription: self\n---\nSelf\n")
        self.write(".cursor/skills/api-helper/SKILL.md", "---\nname: api-helper\ndescription: Generate OpenAPI client\n---\nUse scripts/gen.sh.\n")
        gen_sh = self.write(".cursor/skills/api-helper/scripts/gen.sh", "#!/usr/bin/env bash\necho ok\n")
        gen_sh.chmod(0o755)
        self.write(".cursor/rules/testing.mdc", '---\nglobs: "tests/**/*.py"\nalwaysApply: false\n---\nNo network in unit tests.\n')
        self.write(".cursor/commands/release-notes.md", "Draft concise release notes from git log.\n")
        self.write(".cursor/agents/security-reviewer.md", "---\nname: security-reviewer\ndescription: Audit auth paths\n---\nCheck authz boundaries.\n")
        self.write(".cursor/hooks.json", '{"hooks": {"afterFileEdit": [{"command": "ruff check"}]}}\n')
        self.write(".cursor/mcp.json", {
            "mcpServers": {
                "github": {
                    "command": "npx",
                    "args": ["-y", "@modelcontextprotocol/server-github"],
                    "env": {"GITHUB_PERSONAL_ACCESS_TOKEN": canary},
                }
            }
        })

        code, out, stderr = run_cli("migrate", "--source", "cursor", "--target", "claude-code,codex", "--workspace", str(self.ws), "--home", str(self.home))
        self.assertEqual(code, 0, out)
        self.assertNotIn(canary, json.dumps(out) + stderr)

        self.assertFalse((self.ws / ".claude/skills/agent-skills-setup").exists())
        migrated_sh = self.ws / ".claude/skills/api-helper/scripts/gen.sh"
        self.assertTrue(migrated_sh.is_file())
        if os.name != "nt":
            self.assertTrue(bool(migrated_sh.stat().st_mode & stat.S_IXUSR))
            self.assertEqual(os.stat(self.ws / ".mcp.json").st_mode & 0o777, 0o600)
            self.assertEqual(os.stat(self.ws / ".codex/config.toml").st_mode & 0o777, 0o600)
        self.assertTrue((self.ws / ".agents/skills/api-helper/SKILL.md").is_file())
        self.assertTrue((self.ws / ".claude/rules/testing.md").is_file())
        self.assertTrue((self.ws / ".claude/commands/release-notes.md").is_file())
        self.assertTrue((self.ws / ".claude/agents/security-reviewer.md").is_file())
        self.assertFalse((self.ws / ".claude/settings.json").exists())
        self.assertFalse((self.ws / ".migration-review").exists())
        self.assertTrue(any(a["category"] == "hooks" and a["outcome"] == "agent_handoff" for a in out.get("agent_handoff", [])))

    def test_device_transfer_and_all_15_profiles_coverage(self) -> None:
        canary = "sk-live-DEVICE-MOVE-CANARY-246810"
        self.write(self.home / ".claude/memory/style.md", "Prefer Python 3.11 stdlib.\n")
        self.write("GEMINI.md", "Keep functions small.\n")
        self.write(".gemini/settings.json", {
            "theme": "Dracula",
            "trust": {"folder": True},
            "mcpServers": {"stream-api": {"httpUrl": "https://api.example.com/mcp", "headers": {"Authorization": f"Bearer {canary}"}}},
        })
        self.write(".gemini/skills/db-check/SKILL.md", "---\nname: db-check\ndescription: Check schema\n---\nRun check.py.\n")
        check_py = self.write(".gemini/skills/db-check/scripts/check.py", "#!/usr/bin/env python3\nprint('ok')\n")
        check_py.chmod(0o755)

        bundle = self.root / "laptop-transfer"
        code_e, out_e, err_e = run_cli("export-device", "--output", str(bundle), "--workspace", str(self.ws), "--home", str(self.home), "--profiles", "all")
        self.assertEqual(code_e, 0, out_e)
        self.assertNotIn(canary, json.dumps(out_e) + err_e)
        gem_bundle_doc = json.loads((bundle / "files/gemini-cli/project/mcp/selected-mcp.json").read_text(encoding="utf-8"))
        self.assertNotIn("theme", gem_bundle_doc)
        self.assertNotIn("trust", gem_bundle_doc)

        new_ws, new_home = self.root / "new_ws", self.root / "new_home"
        new_ws.mkdir()
        new_home.mkdir()
        self.write(new_ws / "opencode.json", '{"mcp": {"servers": {}}}\n')
        self.write(new_ws / ".cursorrules", "Legacy cursor rule.\n")

        all_targets = "cursor,claude-code,codex,vscode,copilot-cli,gemini-cli,antigravity,windsurf,cline,kilocode,zed,opencode,kimi-code,qwen-code,pi"
        code_i, out_i, err_i = run_cli("import-device", "--input", str(bundle), "--target", all_targets, "--workspace", str(new_ws), "--home", str(new_home))
        self.assertEqual(code_i, 0, out_i)
        self.assertNotIn(canary, json.dumps(out_i) + err_i)

        oc = json.loads((new_ws / "opencode.json").read_text(encoding="utf-8"))
        self.assertEqual(oc["mcp"]["servers"]["stream-api"]["type"], "remote")
        self.assertEqual(json.loads((new_ws / ".agents/mcp_config.json").read_text(encoding="utf-8"))["mcpServers"]["stream-api"]["url"], "https://api.example.com/mcp")
        self.assertEqual(json.loads((new_ws / ".gemini/settings.json").read_text(encoding="utf-8"))["mcpServers"]["stream-api"]["httpUrl"], "https://api.example.com/mcp")
        self.assertTrue([w for w in out_i["warnings"] if w.get("code") == "zed_first_match_shadow_check"])
        restored_py = new_ws / ".kilo/skills/db-check/scripts/check.py"
        self.assertTrue(restored_py.is_file())
        if os.name != "nt":
            self.assertTrue(bool(restored_py.stat().st_mode & stat.S_IXUSR))
        self.assertTrue((new_home / ".claude/memory/style.md").is_file())

    def test_patch_mcp_openclaw_nodehost_preserves_standard_env_syntax(self) -> None:
        src = self.write(self.root / "junie-mcp.json", {
            "mcpServers": {"local-git": {"command": "uvx", "args": ["mcp-server-git"], "env": {"GIT_TOKEN": "${GIT_TOKEN}"}}}
        })
        dst = self.write(self.root / "openclaw.json", '{"mcp": {"servers": {"gateway-only": {"command": "node"}}}}\n')
        self.run_cli("patch-mcp", "--src-file", str(src), "--src-key-path", "mcpServers", "--dst-file", str(dst), "--dst-key-path", "nodeHost.mcp.servers", workspace=self.root, home=self.root)
        parsed = json.loads(dst.read_text(encoding="utf-8"))
        self.assertIn("gateway-only", parsed["mcp"]["servers"])
        nh_srv = parsed["nodeHost"]["mcp"]["servers"]["local-git"]
        self.assertEqual(nh_srv["env"]["GIT_TOKEN"], "${GIT_TOKEN}")
        self.assertNotIn("type", nh_srv)

    def test_evals_cases_json_fixtures_execute_cleanly_through_script(self) -> None:
        cases = {c["id"]: c for c in json.loads((ROOT / "evals/cases.json").read_text(encoding="utf-8"))["cases"]}

        with tempfile.TemporaryDirectory() as tmp:
            ws, home = Path(tmp) / "ws", Path(tmp) / "home"
            ws.mkdir()
            home.mkdir()
            for rel, content in cases["scoped-rule"]["input_files"].items():
                self.write(ws / rel, content)
            self.run_cli("migrate", "--source", "cursor", "--target", "claude-code", "--scope", "project", workspace=ws, home=home)
            self.assertEqual((ws / "CLAUDE.md").read_text(encoding="utf-8"), cases["scoped-rule"]["expected_files"]["CLAUDE.md"])
            self.assertIn('"tests/**/*.py"', (ws / ".claude/rules/python-tests.md").read_text(encoding="utf-8"))

        with tempfile.TemporaryDirectory() as tmp:
            ws, home = Path(tmp) / "ws", Path(tmp) / "home"
            ws.mkdir()
            home.mkdir()
            for rel, content in cases["mcp-toml"]["input_files"].items():
                self.write(ws / rel, content)
            self.run_cli(
                "patch-mcp", "--src-file", str(ws / "selected-mcp.json"), "--src-key-path", "mcpServers",
                "--dst-file", str(ws / ".codex/config.toml"), "--dst-key-path", "mcp_servers", workspace=ws, home=home,
            )
            self.assertEqual(
                tomllib.loads((ws / ".codex/config.toml").read_text(encoding="utf-8")),
                tomllib.loads(cases["mcp-toml"]["expected_files"][".codex/config.toml"]),
            )

    def test_evals_cases_json_additional_deterministic_fixtures(self) -> None:
        cases = {c["id"]: c for c in json.loads((ROOT / "evals/cases.json").read_text(encoding="utf-8"))["cases"]}

        # always-wins: alwaysApply: true overrides globs, preserving existing target rules
        with tempfile.TemporaryDirectory() as tmp:
            ws, home = Path(tmp) / "ws", Path(tmp) / "home"
            ws.mkdir()
            home.mkdir()
            for rel, content in cases["always-wins"]["input_files"].items():
                self.write(ws / rel, content)
            self.write(ws / "CLAUDE.md", "Keep existing Claude rules.\n")
            res = self.run_cli("migrate", "--source", "cursor", "--target", "claude-code", "--scope", "project", workspace=ws, home=home)
            self.assertEqual(res["summary"]["migrated"], 1)
            claude_md = (ws / "CLAUDE.md").read_text(encoding="utf-8")
            self.assertIn("Keep existing Claude rules.", claude_md)
            self.assertIn("Use the project style guide.", claude_md)
            self.assertFalse((ws / ".claude/rules/style.md").exists())
            # repeat case: second run is noop and preserves concurrent unrelated edits
            (ws / "CLAUDE.md").write_text(claude_md + "\nConcurrent local note.\n", encoding="utf-8")
            again = self.run_cli("migrate", "--source", "cursor", "--target", "claude-code", "--scope", "project", workspace=ws, home=home)
            self.assertEqual(again["summary"]["noop"], 1)
            self.assertIn("Concurrent local note.", (ws / "CLAUDE.md").read_text(encoding="utf-8"))

        # shared-settings: export only mcpServers, never theme or trust sibling state
        with tempfile.TemporaryDirectory() as tmp:
            ws, home = Path(tmp) / "ws", Path(tmp) / "home"
            ws.mkdir()
            home.mkdir()
            for rel, content in cases["shared-settings"]["input_files"].items():
                self.write(ws / rel, content)
            bundle = Path(tmp) / "bundle"
            self.run_cli(
                "export-device", "--output", str(bundle), "--profiles", "gemini-cli",
                "--scope", "project", "--categories", "mcp", workspace=ws, home=home,
            )
            exported_mcp = json.loads((bundle / "files/gemini-cli/project/mcp/selected-mcp.json").read_text(encoding="utf-8"))
            self.assertEqual(exported_mcp, json.loads(cases["shared-settings"]["expected_files"]["selected-mcp.json"]))

        # skill-conflict: two sources with shared conflicting skill + unique skills
        with tempfile.TemporaryDirectory() as tmp:
            ws, home = Path(tmp) / "ws", Path(tmp) / "home"
            ws.mkdir()
            home.mkdir()
            sc = cases["skill-conflict"]["input_files"]
            self.write(ws / ".cursor/skills/shared/SKILL.md", sc["A/shared/SKILL.md"])
            self.write(ws / ".cursor/skills/unique-a/SKILL.md", sc["A/unique-a/SKILL.md"])
            self.write(ws / ".windsurf/skills/shared/SKILL.md", sc["B/shared/SKILL.md"])
            self.write(ws / ".windsurf/skills/unique-b/SKILL.md", sc["B/unique-b/SKILL.md"])
            # preview: --dry-run writes nothing
            self.run_cli(
                "migrate", "--source", "cursor,windsurf", "--target", "claude-code",
                "--scope", "project", "--categories", "skills", "--dry-run", workspace=ws, home=home,
            )
            self.assertFalse((ws / ".claude").exists())
            applied = self.run_cli(
                "migrate", "--source", "cursor,windsurf", "--target", "claude-code",
                "--scope", "project", "--categories", "skills", "--strict-conflicts",
                workspace=ws, home=home, code=3,
            )
            self.assertEqual(applied["summary"]["migrated"], 2)
            self.assertEqual(applied["summary"]["conflict"], 1)
            self.assertTrue((ws / ".claude/skills/unique-a/SKILL.md").is_file())
            self.assertTrue((ws / ".claude/skills/unique-b/SKILL.md").is_file())
            self.assertFalse((ws / ".claude/skills/shared").exists())

        # mcp-conflict: two sources with same conflicting server + unique servers
        with tempfile.TemporaryDirectory() as tmp:
            ws, home = Path(tmp) / "ws", Path(tmp) / "home"
            ws.mkdir()
            home.mkdir()
            mc = cases["mcp-conflict"]["input_files"]
            self.write(ws / ".cursor/mcp.json", mc["A.json"])
            self.write(ws / ".gemini/settings.json", mc["B.json"])
            applied = self.run_cli(
                "migrate", "--source", "cursor,gemini-cli", "--target", "claude-code",
                "--scope", "project", "--categories", "mcp", "--strict-conflicts",
                workspace=ws, home=home, code=3,
            )
            self.assertEqual(applied["summary"]["migrated"], 2)
            self.assertEqual(applied["summary"]["conflict"], 1)
            written = json.loads((ws / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
            self.assertEqual(set(written), {"unique-a", "unique-b"})
            self.assertNotIn("same", written)


if __name__ == "__main__":
    unittest.main()
