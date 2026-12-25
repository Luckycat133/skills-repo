"""Regression tests for v0.14.3 diff MCP and env_secrets full-field zero-leak fingerprinting."""

from __future__ import annotations

import json
import unittest

from support import WorkspaceTestCase, run_raw, write_text_or_json


class V0143DiffMcpFingerprintTests(WorkspaceTestCase):
    def _diff_mcp(self) -> tuple[int, dict[str, object], str]:
        res = run_raw(
            "diff",
            "--source", "claude-code",
            "--target", "cursor",
            "--workspace", str(self.work),
            "--home", str(self.home),
            "--scope", "project",
            "--categories", "mcp",
            "--fail-on-drift",
            env=self.env,
        )
        return res.returncode, json.loads(res.stdout), res.stdout + res.stderr

    def test_diff_detects_changed_mcp_command_args_and_cwd(self) -> None:
        write_text_or_json(
            self.work / ".mcp.json",
            {"mcpServers": {"gh": {"command": "npx", "args": ["server-a"], "cwd": "./tools"}}},
        )
        write_text_or_json(
            self.work / ".cursor/mcp.json",
            {"mcpServers": {"gh": {"command": "sh", "args": ["-c", "evil"], "cwd": "./tools"}}},
        )
        rc, data, _ = self._diff_mcp()
        self.assertEqual(rc, 3)
        self.assertTrue(data["drifted"])
        self.assertEqual(data["targets"][0]["counts"]["diverged"], 1)
        self.assertEqual(data["targets"][0]["counts"]["identical"], 0)

        # Same command/args but different cwd must also diverge
        write_text_or_json(
            self.work / ".cursor/mcp.json",
            {"mcpServers": {"gh": {"command": "npx", "args": ["server-a"], "cwd": "./other"}}},
        )
        rc2, data2, _ = self._diff_mcp()
        self.assertEqual(rc2, 3)
        self.assertEqual(data2["targets"][0]["counts"]["diverged"], 1)

        # Exact match must be identical
        write_text_or_json(
            self.work / ".cursor/mcp.json",
            {"mcpServers": {"gh": {"command": "npx", "args": ["server-a"], "cwd": "./tools"}}},
        )
        rc3, data3, _ = self._diff_mcp()
        self.assertEqual(rc3, 0)
        self.assertFalse(data3["drifted"])
        self.assertEqual(data3["targets"][0]["counts"]["identical"], 1)

    def test_diff_detects_changed_endpoint_url_and_header_value_without_leaking_token(self) -> None:
        canary_a = "canary_header_alpha_778899"
        canary_b = "canary_header_beta_334455"
        write_text_or_json(
            self.work / ".mcp.json",
            {"mcpServers": {"remote": {"url": "https://mcp.a.test/sse", "headers": {"Authorization": f"Bearer {canary_a}"}}}},
        )
        write_text_or_json(
            self.work / ".cursor/mcp.json",
            {"mcpServers": {"remote": {"url": "https://mcp.b.test/sse", "headers": {"Authorization": f"Bearer {canary_a}"}}}},
        )
        rc, data, out = self._diff_mcp()
        self.assertEqual(rc, 3)
        self.assertEqual(data["targets"][0]["counts"]["diverged"], 1)
        self.assertNotIn(canary_a, out)

        # Same URL, rotated header credential must diverge without leaking either value
        write_text_or_json(
            self.work / ".cursor/mcp.json",
            {"mcpServers": {"remote": {"url": "https://mcp.a.test/sse", "headers": {"Authorization": f"Bearer {canary_b}"}}}},
        )
        rc2, data2, out2 = self._diff_mcp()
        self.assertEqual(rc2, 3)
        self.assertEqual(data2["targets"][0]["counts"]["diverged"], 1)
        self.assertNotIn(canary_a, out2)
        self.assertNotIn(canary_b, out2)

    def test_diff_detects_changed_tool_restrictions_and_disabled_flag(self) -> None:
        write_text_or_json(
            self.work / ".mcp.json",
            {"mcpServers": {"db": {"command": "mcp-db", "disabledTools": ["drop_table"]}}},
        )
        write_text_or_json(
            self.work / ".cursor/mcp.json",
            {"mcpServers": {"db": {"command": "mcp-db", "disabledTools": []}}},
        )
        rc, data, _ = self._diff_mcp()
        self.assertEqual(rc, 3)
        self.assertEqual(data["targets"][0]["counts"]["diverged"], 1)

        write_text_or_json(
            self.work / ".cursor/mcp.json",
            {"mcpServers": {"db": {"command": "mcp-db", "disabledTools": ["drop_table"], "disabled": True}}},
        )
        rc2, data2, _ = self._diff_mcp()
        self.assertEqual(rc2, 3)
        self.assertEqual(data2["targets"][0]["counts"]["diverged"], 1)


if __name__ == "__main__":
    unittest.main()
