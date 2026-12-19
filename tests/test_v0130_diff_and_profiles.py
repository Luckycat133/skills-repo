"""Tests for v0.13.0 diff command, hook preview, and 10 new built-in profiles."""

from __future__ import annotations

import json
import unittest

from support import WorkspaceTestCase, load_script_module, run_raw, write_text_or_json

NEW_V0130_PROFILES = (
    "openclaw",
    "hermes",
    "trae-work",
    "jetbrains-ai",
    "ona",
    "codebuff",
    "amazon-q",
    "firebase-studio",
    "ibm-bob",
    "letta-code",
)


class V0130DiffAndProfilesTests(WorkspaceTestCase):
    def test_list_profiles_v0130_and_aliases(self) -> None:
        res = run_raw("inspect", "--list-profiles", env=self.env)
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["version"], "0.13.0")
        canonical = payload["canonical_profiles"]
        self.assertEqual(len(canonical), 55)
        for prof in NEW_V0130_PROFILES:
            self.assertIn(prof, canonical)
        aliases = payload["aliases"]
        self.assertEqual(aliases.get("gitpod"), "ona")
        self.assertEqual(aliases.get("freebuff"), "codebuff")
        self.assertEqual(aliases.get("jetbrains-air"), "jetbrains-ai")

    def test_diff_end_to_end_drift_summary_zero_writes_and_zero_secret_leak(self) -> None:
        env_canary = "ENV_CANARY_SECRET_V0130_9988"
        mcp_canary = "MCP_CANARY_SECRET_V0130_1122"

        write_text_or_json(self.work / ".env", f"API_KEY={env_canary}\n")
        write_text_or_json(self.work / "CLAUDE.md", "Source instruction v1.\n")
        write_text_or_json(
            self.work / ".claude/skills/shared-skill/SKILL.md",
            "---\nname: shared-skill\ndescription: Shared skill\n---\nSource body.\n",
        )
        write_text_or_json(
            self.work / ".claude/skills/only-src/SKILL.md",
            "---\nname: only-src\ndescription: Only in source\n---\nSrc only.\n",
        )
        write_text_or_json(
            self.work / ".mcp.json",
            {
                "mcpServers": {
                    "shared-mcp": {"command": "npx", "args": ["-y", "mcp-a"], "env": {"TOKEN": mcp_canary}},
                    "eq-mcp": {"command": "npx", "args": ["-y", "mcp-eq"]},
                    "src-mcp": {"command": "npx", "args": ["-y", "mcp-b"]},
                }
            },
        )

        # Seed target with divergent skill, identical mcp, and extra target-only skill
        write_text_or_json(
            self.work / ".trae/skills/shared-skill/SKILL.md",
            "---\nname: shared-skill\ndescription: Shared skill\n---\nDiverged body.\n",
        )
        write_text_or_json(
            self.work / ".trae/skills/only-tgt/SKILL.md",
            "---\nname: only-tgt\ndescription: Only in target\n---\nTgt only.\n",
        )
        write_text_or_json(
            self.work / ".trae/mcp.json",
            {
                "mcpServers": {
                    "shared-mcp": {"command": "npx", "args": ["-y", "mcp-a"]},
                    "eq-mcp": {"command": "npx", "args": ["-y", "mcp-eq"]},
                }
            },
        )

        # Target profile dir that must remain absent during diff
        absent_target = self.work / ".bob"
        self.assertFalse(absent_target.exists())

        res = run_raw(
            "diff",
            "--source", "claude-code",
            "--target", "trae-cn",
            "--workspace", str(self.work),
            "--home", str(self.home),
            "--scope", "project",
            "--categories", "instructions,skills,mcp",
            "--fail-on-drift",
            env=self.env,
        )
        self.assertNotIn(env_canary, res.stdout + res.stderr)
        self.assertNotIn(mcp_canary, res.stdout + res.stderr)
        self.assertEqual(res.returncode, 3, res.stderr)

        diff_data = json.loads(res.stdout)
        self.assertTrue(diff_data["drifted"])
        tgt = diff_data["targets"][0]
        self.assertTrue(tgt["drifted"])
        self.assertGreater(tgt["counts"]["only_in_source"], 0)
        self.assertGreater(tgt["counts"]["only_in_target"], 0)
        self.assertGreater(tgt["counts"]["diverged"], 0)
        self.assertGreater(tgt["counts"]["identical"], 0)
        self.assertIn("by_category", tgt)

        # Zero filesystem writes check on absent target profile
        res_absent = run_raw(
            "diff",
            "--source", "claude-code",
            "--target", "ibm-bob",
            "--workspace", str(self.work),
            "--home", str(self.home),
            "--scope", "project",
            env=self.env,
        )
        self.assertEqual(res_absent.returncode, 0, res_absent.stderr)
        self.assertFalse(absent_target.exists())
        self.assertNotIn(env_canary, res_absent.stdout + res_absent.stderr)
        self.assertNotIn(mcp_canary, res_absent.stdout + res_absent.stderr)

        # --summary omits verbose lists while keeping counts and drifted
        res_sum = run_raw(
            "diff",
            "--source", "claude-code",
            "--target", "trae-cn",
            "--workspace", str(self.work),
            "--home", str(self.home),
            "--scope", "project",
            "--categories", "instructions,skills,mcp",
            "--summary",
            env=self.env,
        )
        self.assertEqual(res_sum.returncode, 0, res_sum.stderr)
        sum_tgt = json.loads(res_sum.stdout)["targets"][0]
        self.assertIn("counts", sum_tgt)
        self.assertIn("drifted", sum_tgt)
        self.assertNotIn("by_category", sum_tgt)
        self.assertNotIn("identical", sum_tgt)

        # Migrate to a clean target (cursor), then re-diff with --fail-on-drift -> exit 0
        self.run_cli(
            "migrate",
            "--source", "claude-code",
            "--target", "cursor",
            "--scope", "project",
            "--categories", "skills,mcp",
        )
        res_after = run_raw(
            "diff",
            "--source", "claude-code",
            "--target", "cursor",
            "--workspace", str(self.work),
            "--home", str(self.home),
            "--scope", "project",
            "--categories", "skills,mcp",
            "--fail-on-drift",
            env=self.env,
        )
        self.assertEqual(res_after.returncode, 0, res_after.stderr)
        after_data = json.loads(res_after.stdout)
        self.assertFalse(after_data["drifted"])

    def test_diff_invalid_source_or_target_exits_2(self) -> None:
        for args in (
            ["--source", "", "--target", "cursor"],
            ["--source", "claude-code", "--target", ""],
            ["--source", "claude-code,cursor", "--target", "trae-cn"],
        ):
            with self.subTest(args=args):
                res = run_raw(
                    "diff", *args, "--workspace", str(self.work), "--home", str(self.home), env=self.env,
                )
                self.assertEqual(res.returncode, 2, res.stderr)

    def test_cross_ide_hook_event_translation_preview_stays_inactive(self) -> None:
        mod = load_script_module("migrate_context_hook_preview")
        hook_json = json.dumps(
            {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo ok"}]}]}}
        ).encode("utf-8")

        for src, dst in (
            ("claude-code", "cursor"),
            ("cursor", "claude-code"),
            ("claude-code", "antigravity"),
            ("claude-code", "kiro"),
        ):
            with self.subTest(src=src, dst=dst):
                preview = mod._preview_cross_ide_hook_mapping(hook_json, src, dst)
                self.assertEqual(preview["source_profile"], src)
                self.assertEqual(preview["target_profile"], dst)
                self.assertIn("PreToolUse", preview["events"])
                self.assertTrue(len(preview["events"]["PreToolUse"]) >= 1)

        # End-to-end migrate without --activate-hooks keeps hooks inactive on disk
        write_text_or_json(
            self.work / ".claude/settings.json",
            {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo hi"}]}]}},
        )
        mig = self.run_cli(
            "migrate",
            "--source", "claude-code",
            "--target", "cursor",
            "--scope", "project",
        )
        self.assertFalse((self.work / ".cursor/hooks.json").exists())
        hook_handoffs = [h for h in mig.get("agent_handoff", []) if h.get("category") == "hooks"]
        self.assertTrue(hook_handoffs)
        self.assertIn("mapped_hook_events", hook_handoffs[0])

    def test_ten_new_builtin_profiles_inspect_and_migrate(self) -> None:
        write_text_or_json(self.work / "AGENTS.md", "Shared agent instructions.\n")
        write_text_or_json(
            self.work / ".idx/mcp.json",
            {"mcpServers": {"idx-srv": {"command": "npx", "args": ["-y", "idx-mcp"]}}},
        )
        write_text_or_json(
            self.work / ".agents/skills/v0130-skill/SKILL.md",
            "---\nname: v0130-skill\ndescription: v0.13.0 skill\n---\nBody.\n",
        )
        write_text_or_json(
            self.work / ".trae/rules/work.md",
            "---\nalwaysApply: true\n---\nTrae work rule.\n",
        )
        write_text_or_json(
            self.work / "skills/oc-skill/SKILL.md",
            "---\nname: oc-skill\ndescription: OpenClaw skill\n---\nBody.\n",
        )

        insp = self.run_cli(
            "inspect",
            "--profiles", ",".join(NEW_V0130_PROFILES),
            "--summary",
        )
        self.assertTrue(insp["ok"])
        insp_map = {p["profile"]: p for p in insp["profiles"]}
        for prof in NEW_V0130_PROFILES:
            self.assertIn(prof, insp_map)

        mig = self.run_cli(
            "migrate",
            "--source", "firebase-studio,codebuff",
            "--target", "claude-code,trae-work,openclaw,hermes,jetbrains-ai,ona,amazon-q,ibm-bob,letta-code",
            "--scope", "project",
            "--categories", "instructions,skills,mcp",
        )
        self.assertTrue(mig["ok"])
        self.assertEqual(mig["conflicts"], [])
        self.assertTrue((self.work / ".mcp.json").is_file())
        self.assertTrue((self.work / ".agents/skills/v0130-skill/SKILL.md").is_file())
        self.assertTrue((self.work / "skills/v0130-skill/SKILL.md").is_file())


if __name__ == "__main__":
    unittest.main()
