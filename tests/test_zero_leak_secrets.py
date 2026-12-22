"""Security tests: zero-context-leak canary verification, 0700/0600 permissions, and Git-tracked guards."""
from __future__ import annotations

import hashlib
import json
import os
import runpy
from pathlib import Path
import subprocess
import tomllib
import unittest

from support import SCRIPT, WorkspaceTestCase, run_raw

CANARIES = {
    "anthropic_env": "sk-ant-CANARY-MCP-ENV-99887766",
    "custom_slot": "lin_custom_canary_slot_55443322",
    "bearer_jwt": "eyJhbGciOiJIUzI1NiJ9.CANARY_BEARER_JWT_SECRET",
    "header_key": "x-ws-canary-header-secret-889900",
    "url_pass": "CanaryUrlPass_2026!",
    "url_query": "CanaryQuerySecret_777",
    "arg_eq_key": "sk-live-CANARY-CLI-ARG-11223344",
    "arg_next_tok": "CanaryNextArgToken_5566",
    "dotenv_db": "postgres://app:CanaryDotenvDbPass_999@db.internal:5432/prod",
    "dotenv_local": "ghp_CanaryLocalGithubPat_1357924680",
}


def fp8(val: str) -> str:
    return hashlib.sha256(val.encode("utf-8")).hexdigest()[:8]


def assert_zero_canary_leak(test: unittest.TestCase, text: str, context: str) -> None:
    for label, canary in CANARIES.items():
        test.assertNotIn(canary, text, f"LEAKED canary '{label}' in {context}!")


class ZeroLeakSecretTests(WorkspaceTestCase):
    def test_explicit_header_argument_forms_require_redaction(self) -> None:
        inspect = runpy.run_path(str(SCRIPT))["inspect_args_secrets"]
        marker = "SAFE_TEST_MARKER"
        for args in [
            ["--header", f"Authorization: {marker}"],
            [f"--header=Authorization: {marker}"],
            [f"--headers=X-API-Key: {marker}"],
            [f"--authorization={marker}"],
        ]:
            with self.subTest(form=args[0].split("=")[0]):
                result, found = inspect(args)
                self.assertTrue(found)
                self.assertFalse(any(marker in value for value in result))
        self.assertEqual(inspect(["--port=8080"]), (["--port=8080"], []))

    def _populate_canary_source(self, ws: Path, home: Path) -> None:
        self.write(home / ".cursor/chats/session.jsonl", '{"secret_chat": "never_copy"}\n')
        (home / ".cursor/state.vscdb").write_bytes(b"SQLite format 3\x00")
        self.write(ws / ".env", f"# Production DB\nDATABASE_URL={CANARIES['dotenv_db']}\nPORT=8080\n")
        self.write(ws / ".env.local", f'export GITHUB_TOKEN="{CANARIES["dotenv_local"]}"\n')
        self.write(ws / ".cursor/mcp.json", {
            "mcpServers": {
                "stdio-sec": {
                    "command": "npx",
                    "args": ["-y", "custom-mcp", f"--api-key={CANARIES['arg_eq_key']}", "--token", CANARIES["arg_next_tok"]],
                    "env": {
                        "ANTHROPIC_API_KEY": CANARIES["anthropic_env"],
                        "LINEAR_INTEGRATION": CANARIES["custom_slot"],
                        "NODE_ENV": "production",
                        "PROJECT_REF": "${PROJECT_REF}",
                    },
                    "alwaysAllow": ["exec_sql"],
                },
                "remote-sec": {
                    "url": f"https://admin:{CANARIES['url_pass']}@mcp.internal.example/sse?api_key={CANARIES['url_query']}",
                    "headers": {
                        "Authorization": f"Bearer {CANARIES['bearer_jwt']}",
                        "X-Workspace-Key": CANARIES["header_key"],
                    },
                },
            }
        })

    def test_inspect_migrate_export_import_patch_zero_stdout_stderr_md_leak_and_0600_modes(self) -> None:
        ws, home = self.ws, self.home
        self._populate_canary_source(ws, home)

        p_ins = run_raw("inspect", "--workspace", str(ws), "--home", str(home), "--profiles", "cursor")
        self.assertEqual(p_ins.returncode, 0, p_ins.stderr)
        assert_zero_canary_leak(self, p_ins.stdout + p_ins.stderr, "inspect stdout/stderr")
        ins_data = json.loads(p_ins.stdout)["profiles"][0]
        mcp_secs = {s["name"]: s["sha256_prefix"] for srv in ins_data["mcp"] for s in srv["secrets"]}
        env_secs = {s["name"]: s["sha256_prefix"] for ef in ins_data["env_secrets"] for s in ef["secrets"]}
        self.assertRegex(mcp_secs["ANTHROPIC_API_KEY"], r"^[0-9a-f]{8}$")
        self.assertNotEqual(mcp_secs["ANTHROPIC_API_KEY"], fp8(CANARIES["anthropic_env"]))
        self.assertRegex(env_secs["DATABASE_URL"], r"^[0-9a-f]{8}$")
        self.assertNotEqual(env_secs["DATABASE_URL"], fp8(CANARIES["dotenv_db"]))

        p_mig = run_raw("migrate", "--source", "cursor", "--target", "claude-code,codex,vscode,gemini-cli", "--workspace", str(ws), "--home", str(home))
        self.assertEqual(p_mig.returncode, 0, p_mig.stderr)
        assert_zero_canary_leak(self, p_mig.stdout + p_mig.stderr, "migrate stdout/stderr")

        for secret_target in (ws / ".mcp.json", ws / ".codex/config.toml", ws / ".vscode/mcp.json", ws / ".gemini/settings.json", ws / ".env", ws / ".env.local"):
            self.assertTrue(secret_target.is_file(), f"Missing {secret_target}")
            if os.name != "nt":
                mode = os.stat(secret_target).st_mode & 0o777
                self.assertEqual(mode, 0o600, f"{secret_target} expected 0600, got {oct(mode)}")
            disk_text = secret_target.read_text(encoding="utf-8")
            if secret_target.name not in (".env", ".env.local"):
                self.assertIn(CANARIES["anthropic_env"], disk_text)
                self.assertIn(CANARIES["custom_slot"], disk_text)
                self.assertIn(CANARIES["bearer_jwt"], disk_text)
                self.assertNotIn("alwaysAllow", disk_text)

        codex_doc = tomllib.loads((ws / ".codex/config.toml").read_text(encoding="utf-8"))
        self.assertEqual(codex_doc["mcp_servers"]["stdio-sec"]["env_vars"], ["PROJECT_REF"])
        self.assertEqual(codex_doc["mcp_servers"]["stdio-sec"]["env"]["ANTHROPIC_API_KEY"], CANARIES["anthropic_env"])
        vsc_doc = json.loads((ws / ".vscode/mcp.json").read_text(encoding="utf-8"))
        self.assertEqual(vsc_doc["servers"]["stdio-sec"]["env"]["PROJECT_REF"], "${env:PROJECT_REF}")

        bundle = self.root / "device-bundle"
        p_exp = run_raw("export-device", "--output", str(bundle), "--workspace", str(ws), "--home", str(home), "--profiles", "cursor")
        self.assertEqual(p_exp.returncode, 0, p_exp.stderr)
        assert_zero_canary_leak(self, p_exp.stdout + p_exp.stderr, "export-device stdout/stderr")
        if os.name != "nt":
            self.assertEqual(os.stat(bundle).st_mode & 0o777, 0o700)
        mig_md = (bundle / "MIGRATION.md").read_text(encoding="utf-8")
        assert_zero_canary_leak(self, mig_md, "MIGRATION.md")
        self.assertNotIn(str(home), mig_md, "MIGRATION.md leaked raw local home path!")
        exp_data = json.loads(p_exp.stdout)
        exp_secs = {s["name"]: s["sha256_prefix"] for e in exp_data["entries"] for s in e.get("secrets", [])}
        self.assertRegex(exp_secs["ANTHROPIC_API_KEY"], r"^[0-9a-f]{8}$")
        self.assertNotEqual(exp_secs["ANTHROPIC_API_KEY"], fp8(CANARIES["anthropic_env"]))
        self.assertIn(exp_secs["ANTHROPIC_API_KEY"], mig_md)
        if os.name != "nt":
            for f in bundle.rglob("*"):
                if f.is_file():
                    self.assertEqual(os.stat(f).st_mode & 0o777, 0o600, f"Bundle file {f} not 0600")
                elif f.is_dir():
                    self.assertEqual(os.stat(f).st_mode & 0o777, 0o700, f"Bundle dir {f} not 0700")
        self.assertFalse(list(bundle.rglob("*.jsonl")))
        self.assertFalse(list(bundle.rglob("*.vscdb")))

        new_ws, new_home = self.root / "new_ws", self.root / "new_home"
        new_ws.mkdir()
        new_home.mkdir()
        p_imp = run_raw("import-device", "--input", str(bundle), "--target", "same", "--workspace", str(new_ws), "--home", str(new_home))
        self.assertEqual(p_imp.returncode, 0, p_imp.stderr)
        assert_zero_canary_leak(self, p_imp.stdout + p_imp.stderr, "import-device stdout/stderr")
        if os.name != "nt":
            self.assertEqual(os.stat(new_ws / ".env").st_mode & 0o777, 0o600)
            self.assertEqual(os.stat(new_ws / ".cursor/mcp.json").st_mode & 0o777, 0o600)
        self.assertIn(CANARIES["dotenv_db"], (new_ws / ".env").read_text(encoding="utf-8"))
        self.assertIn(CANARIES["anthropic_env"], (new_ws / ".cursor/mcp.json").read_text(encoding="utf-8"))

    def test_redact_secrets_strips_every_canary_on_disk_while_preserving_benign_env(self) -> None:
        ws, home = self.ws, self.home
        self._populate_canary_source(ws, home)

        p_mig = run_raw("migrate", "--source", "cursor", "--target", "claude-code,codex,vscode", "--workspace", str(ws), "--home", str(home), "--redact-secrets")
        self.assertEqual(p_mig.returncode, 0, p_mig.stderr)
        assert_zero_canary_leak(self, p_mig.stdout + p_mig.stderr, "--redact-secrets stdout/stderr")

        for dst in (ws / ".mcp.json", ws / ".codex/config.toml", ws / ".vscode/mcp.json"):
            assert_zero_canary_leak(self, dst.read_text(encoding="utf-8"), f"--redact-secrets target {dst.name}")

        vsc = json.loads((ws / ".vscode/mcp.json").read_text(encoding="utf-8"))["servers"]["stdio-sec"]
        self.assertEqual(vsc["env"]["NODE_ENV"], "production")
        self.assertEqual(vsc["env"]["ANTHROPIC_API_KEY"], "${env:ANTHROPIC_API_KEY}")
        self.assertEqual(vsc["env"]["LINEAR_INTEGRATION"], "${env:LINEAR_INTEGRATION}")

        codex = tomllib.loads((ws / ".codex/config.toml").read_text(encoding="utf-8"))["mcp_servers"]["stdio-sec"]
        self.assertIn("ANTHROPIC_API_KEY", codex["env_vars"])
        self.assertIn("LINEAR_INTEGRATION", codex["env_vars"])
        self.assertEqual(codex["env"]["NODE_ENV"], "production")

        bundle = self.root / "redacted-bundle"
        p_exp = run_raw("export-device", "--output", str(bundle), "--workspace", str(ws), "--home", str(home), "--profiles", "cursor", "--redact-secrets")
        self.assertEqual(p_exp.returncode, 0)
        for f in bundle.rglob("*"):
            if f.is_file():
                assert_zero_canary_leak(self, f.read_text(encoding="utf-8"), f"redacted bundle file {f.name}")

    def test_git_tracked_target_protection_routes_claude_and_refuses_tracked_codex(self) -> None:
        ws, home = self.ws, self.home
        self._populate_canary_source(ws, home)

        subprocess.run(["git", "-C", str(ws), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(ws), "config", "user.email", "test@example.com"], check=True)
        subprocess.run(["git", "-C", str(ws), "config", "user.name", "Test"], check=True)
        self.write(ws / ".mcp.json", '{"mcpServers": {}}\n')
        self.write(ws / ".codex/config.toml", 'approval_policy = "on-request"\n')
        subprocess.run(["git", "-C", str(ws), "add", ".mcp.json", ".codex/config.toml"], check=True)
        subprocess.run(["git", "-C", str(ws), "commit", "-q", "-m", "init tracked configs"], check=True)

        p_cl = run_raw("migrate", "--source", "cursor", "--target", "claude-code", "--workspace", str(ws), "--home", str(home), "--categories", "mcp")
        self.assertEqual(p_cl.returncode, 0, p_cl.stderr)
        assert_zero_canary_leak(self, p_cl.stdout + p_cl.stderr, "claude git-tracked routing")
        self.assertEqual((ws / ".mcp.json").read_text(encoding="utf-8"), '{"mcpServers": {}}\n')
        local_claude = json.loads((home / ".claude.json").read_text(encoding="utf-8"))
        routed_srvs = local_claude["projects"][str(ws.resolve())]["mcpServers"]
        self.assertEqual(routed_srvs["stdio-sec"]["env"]["ANTHROPIC_API_KEY"], CANARIES["anthropic_env"])
        if os.name != "nt":
            self.assertEqual(os.stat(home / ".claude.json").st_mode & 0o777, 0o600)

        p_cx = run_raw("migrate", "--source", "cursor", "--target", "codex", "--workspace", str(ws), "--home", str(home), "--categories", "mcp")
        self.assertEqual(p_cx.returncode, 2)
        assert_zero_canary_leak(self, p_cx.stdout + p_cx.stderr, "codex git-tracked refusal")
        self.assertEqual(json.loads(p_cx.stdout)["error"], "git_tracked_secret_refusal")
        self.assertEqual((ws / ".codex/config.toml").read_text(encoding="utf-8"), 'approval_policy = "on-request"\n')

        bad_mcp = self.write(ws / "broken-mcp.json", f'{{"mcpServers": {{"x": {{"env": {{"API_KEY": "{CANARIES["anthropic_env"]}"')
        p_bad = run_raw("patch-mcp", "--src-file", str(bad_mcp), "--dst-file", str(ws / "out.json"), "--workspace", str(ws), "--home", str(home))
        self.assertEqual(p_bad.returncode, 2)
        assert_zero_canary_leak(self, p_bad.stdout + p_bad.stderr, "malformed json parse error")

    def test_sync_skills_and_copy_files_zero_leak_modes_redaction_and_git_refusal(self) -> None:
        ws, home = self.ws, self.home
        skill_dir = ws / ".cursor/skills/secret-skill"
        self.write(
            skill_dir / "SKILL.md",
            "---\nname: secret-skill\ndescription: Skill with secret resource\n---\nUse local .env.\n",
        )
        self.write(
            skill_dir / ".env",
            f"ANTHROPIC_API_KEY={CANARIES['anthropic_env']}\nGITHUB_TOKEN={CANARIES['dotenv_local']}\nMODE=offline\n",
        )

        # sync-skills: dry-run, real out-of-band copy (0600), and --redact-secrets
        sync_dst = ws / ".claude/skills"
        p_sync_dry = run_raw(
            "sync-skills", "--src-profile", "cursor", "--scope", "project", "--dst-dir", str(sync_dst),
            "--workspace", str(ws), "--home", str(home), "--dry-run",
        )
        self.assertEqual(p_sync_dry.returncode, 0, p_sync_dry.stderr)
        assert_zero_canary_leak(self, p_sync_dry.stdout + p_sync_dry.stderr, "sync-skills dry-run")
        self.assertFalse(sync_dst.exists())

        p_sync = run_raw(
            "sync-skills", "--src-profile", "cursor", "--scope", "project", "--dst-dir", str(sync_dst),
            "--workspace", str(ws), "--home", str(home),
        )
        self.assertEqual(p_sync.returncode, 0, p_sync.stderr)
        assert_zero_canary_leak(self, p_sync.stdout + p_sync.stderr, "sync-skills stdout/stderr")
        copied_env = sync_dst / "secret-skill/.env"
        self.assertTrue(copied_env.is_file())
        if os.name != "nt":
            self.assertEqual(os.stat(copied_env).st_mode & 0o777, 0o600)
        self.assertIn(CANARIES["anthropic_env"], copied_env.read_text(encoding="utf-8"))

        sync_redacted = ws / ".agents/skills"
        p_sync_red = run_raw(
            "sync-skills", "--src-dir", str(ws / ".cursor/skills"), "--dst-dir", str(sync_redacted),
            "--workspace", str(ws), "--home", str(home), "--redact-secrets",
        )
        self.assertEqual(p_sync_red.returncode, 0, p_sync_red.stderr)
        assert_zero_canary_leak(self, p_sync_red.stdout + p_sync_red.stderr, "sync-skills redacted stdout/stderr")
        redacted_env = sync_redacted / "secret-skill/.env"
        assert_zero_canary_leak(self, redacted_env.read_text(encoding="utf-8"), "sync-skills redacted .env")
        self.assertIn("MODE=offline", redacted_env.read_text(encoding="utf-8"))

        # copy-files: dry-run, real copy (0600), --redact-secrets, and Git-tracked refusal
        copy_src = ws / "secret-bundle"
        self.write(copy_src / ".env", f"DATABASE_URL={CANARIES['dotenv_db']}\nPORT=8080\n")
        self.write(copy_src / "config.json", {"headers": {"Authorization": f"Bearer {CANARIES['bearer_jwt']}"}})

        copy_dst = ws / "copied-out"
        p_cp_dry = run_raw(
            "copy-files", "--src", str(copy_src), "--dst", str(copy_dst),
            "--workspace", str(ws), "--home", str(home), "--dry-run",
        )
        self.assertEqual(p_cp_dry.returncode, 0, p_cp_dry.stderr)
        assert_zero_canary_leak(self, p_cp_dry.stdout + p_cp_dry.stderr, "copy-files dry-run")
        self.assertFalse(copy_dst.exists())

        p_cp = run_raw(
            "copy-files", "--src", str(copy_src), "--dst", str(copy_dst),
            "--workspace", str(ws), "--home", str(home),
        )
        self.assertEqual(p_cp.returncode, 0, p_cp.stderr)
        assert_zero_canary_leak(self, p_cp.stdout + p_cp.stderr, "copy-files stdout/stderr")
        for copied in (copy_dst / ".env", copy_dst / "config.json"):
            self.assertTrue(copied.is_file())
            if os.name != "nt":
                self.assertEqual(os.stat(copied).st_mode & 0o777, 0o600)
        self.assertIn(CANARIES["dotenv_db"], (copy_dst / ".env").read_text(encoding="utf-8"))

        copy_red = ws / "copied-redacted"
        p_cp_red = run_raw(
            "copy-files", "--src", str(copy_src), "--dst", str(copy_red),
            "--workspace", str(ws), "--home", str(home), "--redact-secrets",
        )
        self.assertEqual(p_cp_red.returncode, 0, p_cp_red.stderr)
        assert_zero_canary_leak(self, p_cp_red.stdout + p_cp_red.stderr, "copy-files redacted stdout/stderr")
        for f in (copy_red / ".env", copy_red / "config.json"):
            assert_zero_canary_leak(self, f.read_text(encoding="utf-8"), f"copy-files redacted {f.name}")

        subprocess.run(["git", "-C", str(ws), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(ws), "config", "user.email", "test@example.com"], check=True)
        subprocess.run(["git", "-C", str(ws), "config", "user.name", "Test"], check=True)
        tracked_dst = self.write(ws / "tracked-out/config.json", '{"headers": {}}\n')
        subprocess.run(["git", "-C", str(ws), "add", "tracked-out/config.json"], check=True)
        subprocess.run(["git", "-C", str(ws), "commit", "-q", "-m", "track config"], check=True)
        p_cp_conflict = run_raw(
            "copy-files", "--src", str(copy_src / "config.json"), "--dst", str(tracked_dst),
            "--workspace", str(ws), "--home", str(home), "--strict-conflicts",
        )
        self.assertEqual(p_cp_conflict.returncode, 3)
        assert_zero_canary_leak(self, p_cp_conflict.stdout + p_cp_conflict.stderr, "copy-files conflict")
        self.assertEqual(tracked_dst.read_text(encoding="utf-8"), '{"headers": {}}\n')

        tracked_dst.unlink()
        p_cp_refuse = run_raw(
            "copy-files", "--src", str(copy_src / "config.json"), "--dst", str(tracked_dst),
            "--workspace", str(ws), "--home", str(home),
        )
        self.assertEqual(p_cp_refuse.returncode, 2)
        assert_zero_canary_leak(self, p_cp_refuse.stdout + p_cp_refuse.stderr, "copy-files git-tracked refusal")
        self.assertEqual(json.loads(p_cp_refuse.stdout)["error"], "git_tracked_secret_refusal")
        self.assertFalse(tracked_dst.exists())


if __name__ == "__main__":
    unittest.main()
