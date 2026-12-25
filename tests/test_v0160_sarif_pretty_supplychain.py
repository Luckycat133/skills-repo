import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "skills" / "agent-skills-setup" / "scripts" / "migrate_context.py"


def run_cli(*args: str, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    env.pop("NO_COLOR", None)
    if env_extra:
        for k, v in env_extra.items():
            if v is None:
                env.pop(k, None)
            else:
                env[k] = v
    return subprocess.run([sys.executable, "-B", str(SCRIPT), *args], capture_output=True, text=True, env=env, check=False)


class TestV0160SarifPrettySupplychain(unittest.TestCase):
    def test_pretty_and_markdown_formats_and_no_secret_leak(self) -> None:
        canary = "SK_CANARY_V0160_DO_NOT_LEAK_999"
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "ws"
            home = Path(td) / "home"
            (ws / ".cursor" / "rules").mkdir(parents=True)
            (ws / ".cursor" / "rules" / "rule.mdc").write_text("# Rule\nKeep safe.\n", encoding="utf-8")
            (ws / ".env").write_text(f"API_KEY={canary}\n", encoding="utf-8")
            home.mkdir(parents=True)

            r1 = run_cli("doctor", "--workspace", str(ws), "--home", str(home), "--scope", "project", "--format", "pretty", "--no-color")
            self.assertEqual(r1.returncode, 0, r1.stderr)
            self.assertNotIn("\x1b[", r1.stdout)
            self.assertNotIn(canary, r1.stdout)
            self.assertIn("ms)", r1.stdout)

            r2 = run_cli("--format", "pretty", "--color", "doctor", "--workspace", str(ws), "--home", str(home), "--scope", "project")
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertIn("\x1b[", r2.stdout)
            self.assertNotIn(canary, r2.stdout)

            r3 = run_cli("doctor", "--workspace", str(ws), "--home", str(home), "--scope", "project", "--format", "markdown")
            self.assertEqual(r3.returncode, 0, r3.stderr)
            self.assertIn("# agent-skills-setup: `doctor`", r3.stdout)
            self.assertNotIn(canary, r3.stdout)

            r4 = run_cli("inspect", "--workspace", str(ws), "--home", str(home), "--scope", "project", "--profiles", "cursor", "--format", "markdown")
            self.assertEqual(r4.returncode, 0, r4.stderr)
            self.assertIn("# agent-skills-setup: `inspect`", r4.stdout)

            r5 = run_cli("diff", "--source", "cursor", "--target", "claude-code", "--workspace", str(ws), "--home", str(home), "--scope", "project", "--format", "pretty", "--no-color")
            self.assertEqual(r5.returncode, 0, r5.stderr)

            r6 = run_cli("migrate", "--source", "cursor", "--target", "claude-code", "--workspace", str(ws), "--home", str(home), "--scope", "project", "--dry-run", "--format", "markdown")
            self.assertEqual(r6.returncode, 0, r6.stderr)

    def test_sarif_format_and_unsupported_subcommand(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "ws"
            home = Path(td) / "home"
            rules_dir = ws / ".cursor" / "rules"
            rules_dir.mkdir(parents=True)
            (rules_dir / "bad.mdc").write_text("Hello\u202eWorld\n", encoding="utf-8")
            home.mkdir(parents=True)

            r = run_cli("doctor", "--workspace", str(ws), "--home", str(home), "--scope", "project", "--profiles", "cursor", "--format", "sarif")
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(r.stdout)
            self.assertEqual(data["version"], "2.1.0")
            self.assertIn("json.schemastore.org/sarif-2.1.0.json", data["$schema"])
            run_obj = data["runs"][0]
            self.assertEqual(run_obj["tool"]["driver"]["name"], "agent-skills-setup")
            self.assertEqual(run_obj["tool"]["driver"]["version"], "0.16.0")
            self.assertTrue(any(res["ruleId"] == "hidden_unicode_text" and res["level"] == "error" for res in run_obj["results"]))

            bad = run_cli("diff", "--source", "cursor", "--target", "claude-code", "--workspace", str(ws), "--home", str(home), "--format", "sarif")
            self.assertEqual(bad.returncode, 2)
            err_json = json.loads(bad.stdout)
            self.assertEqual(err_json["error"], "unsupported_format")

    def test_hidden_unicode_text_detection_and_false_positives(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "ws"
            home = Path(td) / "home"
            (ws / ".cursor" / "rules").mkdir(parents=True)
            (ws / ".cursor" / "rules" / "bidi.mdc").write_text("safe\u202eoverride\n", encoding="utf-8")
            (ws / "CLAUDE.md").write_text("zero\u200bwidth\n", encoding="utf-8")
            skill_dir = ws / ".claude" / "skills" / "demo"
            skill_dir.mkdir(parents=True)
            tag_char = chr(0xE0041)
            (skill_dir / "SKILL.md").write_bytes(f"---\nname: demo\ndescription: test\n---\n{tag_char}\n".encode("utf-8"))
            (ws / ".cursor" / "rules" / "intl.mdc").write_text("\ufeff你好世界 こんにちは ¡Hola! 🚀\n", encoding="utf-8")
            home.mkdir(parents=True)

            r = run_cli("doctor", "--workspace", str(ws), "--home", str(home), "--scope", "project", "--fail-on-issues")
            self.assertEqual(r.returncode, 4, r.stdout)
            payload = json.loads(r.stdout)
            unicode_paths = {f.get("path", "") for f in payload["findings"] if f.get("code") == "hidden_unicode_text"}
            self.assertTrue(any("bidi.mdc" in p for p in unicode_paths), unicode_paths)
            self.assertTrue(any("CLAUDE.md" in p for p in unicode_paths), unicode_paths)
            self.assertTrue(any("SKILL.md" in p for p in unicode_paths), unicode_paths)
            self.assertFalse(any("intl.mdc" in p for p in unicode_paths), unicode_paths)

    def test_unpinned_package_exec_audit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "ws"
            home = Path(td) / "home"
            mcp_path = ws / ".cursor" / "mcp.json"
            mcp_path.parent.mkdir(parents=True)
            secret_token = "MCP_SECRET_TOKEN_XYZ"
            mcp_path.write_text(json.dumps({"mcpServers": {"unpinned_scoped": {"command": "npx", "args": ["-y", "@scope/pkg"]}, "unpinned_latest": {"command": "npx", "args": ["pkg@latest"], "env": {"TOKEN": secret_token}}, "unpinned_uvx": {"command": "uvx", "args": ["mcp-sqlite"]}, "unpinned_wild": {"command": "uvx", "args": ["mcp-sqlite==1.*"]}, "unpinned_url": {"command": "uvx", "args": ["pkg@https://example.com/repo.git"]}, "unpinned_bunx": {"command": "bunx", "args": ["foo"]}, "unpinned_pnpm": {"command": "pnpm", "args": ["dlx", "bar"]}, "pinned_scoped": {"command": "npx", "args": ["-y", "@scope/pkg@1.2.3"]}, "pinned_pkg": {"command": "npx", "args": ["pkg@0.4.0"]}, "pinned_uvx": {"command": "uvx", "args": ["mcp-sqlite==0.3.1"]}, "local_node": {"command": "node", "args": ["./server.js"]}}}), encoding="utf-8")
            home.mkdir(parents=True)

            r = run_cli("doctor", "--workspace", str(ws), "--home", str(home), "--scope", "project", "--profiles", "cursor")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn(secret_token, r.stdout)
            payload = json.loads(r.stdout)
            flagged_servers = {f.get("server") for f in payload["findings"] if f.get("code") == "unpinned_package_exec"}
            self.assertEqual(flagged_servers, {"unpinned_scoped", "unpinned_latest", "unpinned_uvx", "unpinned_wild", "unpinned_url", "unpinned_bunx", "unpinned_pnpm"})

    def test_action_yml_contract(self) -> None:
        action_path = REPO_ROOT / "action.yml"
        self.assertTrue(action_path.is_file())
        content = action_path.read_text(encoding="utf-8")
        self.assertIn("actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0", content)
        self.assertTrue(re.search(r"actions/setup-python@[0-9a-f]{40}", content))
        run_blocks = re.findall(r"run:\s*\|\n(.*?)(?=\n\s{4,6}[a-zA-Z_-]+:|\Z)", content, flags=re.S)
        for block in run_blocks:
            self.assertNotIn("${{ inputs.", block)


if __name__ == "__main__":
    unittest.main()
