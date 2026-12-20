"""Regression tests for v0.12.0 built-in profile additions and refreshed paths."""

from __future__ import annotations

import json
import unittest

from support import WorkspaceTestCase, run_raw, write_text_or_json


class V0120ProfileTests(WorkspaceTestCase):
    def test_list_profiles_reports_55_canonical_profiles_and_version_0130(self) -> None:
        res = run_raw("inspect", "--list-profiles", env=self.env)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["version"], "0.14.3")
        canonical = data["canonical_profiles"]
        self.assertEqual(len(canonical), 55)
        self.assertGreaterEqual(len(canonical), 45)
        for pid in ("gitlab-duo", "rovodev", "blackbox", "replit", "zencoder"):
            self.assertIn(pid, canonical)
        self.assertEqual(data["aliases"]["rovo-dev"], "rovodev")

    def test_refreshed_builtin_profiles_discover_updated_paths(self) -> None:
        write_text_or_json(
            self.workspace / ".qoder/skills/cn-check/SKILL.md",
            "---\nname: cn-check\ndescription: Qoder CN skill\n---\nBody\n",
        )
        write_text_or_json(
            self.home / ".qoder-cn/skills/user-cn/SKILL.md",
            "---\nname: user-cn\ndescription: User Qoder CN skill\n---\nBody\n",
        )
        write_text_or_json(
            self.workspace / ".warp/skills/warp-skill/SKILL.md",
            "---\nname: warp-skill\ndescription: Warp skill\n---\nBody\n",
        )
        write_text_or_json(
            self.workspace / ".warp/.mcp.json",
            {"mcpServers": {"warp-srv": {"command": "echo", "args": ["ok"]}}},
        )
        write_text_or_json(
            self.workspace / ".github/mcp.json",
            {"mcpServers": {"gh-srv": {"command": "echo", "args": ["ok"]}}},
        )
        write_text_or_json(
            self.workspace / ".devin/mcp_config.local.json",
            {"mcpServers": {"devin-local": {"command": "echo", "args": ["ok"]}}},
        )

        data = self.run_cli(
            "inspect",
            "--profiles",
            "qoder-cn,warp,copilot-cli,windsurf",
            "--summary",
        )
        summary = {p["profile"]: p["counts"] for p in data["profiles"]}
        self.assertGreaterEqual(summary["qoder-cn"]["skills"], 2)
        self.assertGreaterEqual(summary["warp"]["skills"], 1)
        self.assertGreaterEqual(summary["warp"]["mcp"], 1)
        self.assertGreaterEqual(summary["copilot-cli"]["mcp"], 1)
        self.assertGreaterEqual(summary["windsurf"]["mcp"], 1)

    def test_five_new_builtin_profiles_migrate_and_keep_secrets_out_of_stdout(self) -> None:
        canary = "sk-v0120-zero-leak-canary-998877"
        write_text_or_json(
            self.workspace / ".gitlab/duo/skills/gl-skill/SKILL.md",
            "---\nname: gl-skill\ndescription: GitLab skill\n---\nRun checks.\n",
        )
        write_text_or_json(
            self.workspace / ".gitlab/duo/mcp.json",
            {
                "mcpServers": {
                    "gl-mcp": {
                        "command": "npx",
                        "args": ["-y", "demo-mcp"],
                        "env": {"API_TOKEN": canary},
                    }
                }
            },
        )
        write_text_or_json(
            self.workspace / "replit.md",
            "# Replit Instructions\nAlways run tests.\n",
        )

        res = run_raw(
            "migrate",
            "--source",
            "gitlab-duo",
            "--target",
            "rovodev,blackbox,zencoder",
            "--workspace",
            str(self.workspace),
            "--home",
            str(self.home),
            "--scope",
            "all",
            env=self.env,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertNotIn(canary, res.stdout)
        self.assertNotIn(canary, res.stderr)

        self.assertTrue((self.workspace / ".rovodev/skills/gl-skill/SKILL.md").is_file())
        self.assertTrue((self.workspace / ".blackbox/skills/gl-skill/SKILL.md").is_file())
        self.assertTrue((self.workspace / ".agents/skills/gl-skill/SKILL.md").is_file())
        rovo_mcp = json.loads((self.home / ".rovodev/mcp.json").read_text(encoding="utf-8"))
        self.assertEqual(rovo_mcp["mcpServers"]["gl-mcp"]["env"]["API_TOKEN"], canary)
        bb_mcp = json.loads((self.home / ".blackbox/mcp.json").read_text(encoding="utf-8"))
        self.assertEqual(bb_mcp["mcpServers"]["gl-mcp"]["env"]["API_TOKEN"], canary)

        rep = self.run_cli("inspect", "--profiles", "replit", "--summary")
        rep_counts = {p["profile"]: p["counts"] for p in rep["profiles"]}
        self.assertGreaterEqual(rep_counts["replit"]["instructions"], 1)


if __name__ == "__main__":
    unittest.main()
