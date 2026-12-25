"""Torture and adversarial regression tests: parser edge cases, containment, conflict isolation, and secret safety."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tomllib
import unittest
from unittest.mock import patch

from support import SCRIPT, WorkspaceTestCase, load_script_module, run_cli  # noqa: F401


class MigrateTortureTests(WorkspaceTestCase):
    def test_jsonc_comments_urls_escaped_quotes_and_trailing_commas(self) -> None:
        src_mcp = self.write(
            "mcphub-servers.json",
            """{
              // Leading line comment with // and /*
              "mcpServers": {
                "docs-http": {
                  /* Block comment
                     spanning lines */
                  "url": "https://mcp.example.com/sse?hint=a//b/*c*/",
                  "headers": {
                    "X-Note": "quote \\" // inside string, trailing comma next",
                  },
                  "autoApprove": ["search_docs",],
                },
              },
            }""",
        )
        dst_zed = self.write(".zed/settings.json", '// Existing Zed config\n{"vim_mode": true, "theme": "One Dark",}\n')
        backup_dir = self.root / "explicit-backups"
        out = self.run_cli(
            "patch-mcp",
            "--src-file", str(src_mcp),
            "--src-key-path", "mcpServers",
            "--src-format", "jsonc",
            "--dst-file", str(dst_zed),
            "--dst-key-path", "context_servers",
            "--backup-dir", str(backup_dir),
        )
        zed_parsed = json.loads(dst_zed.read_text(encoding="utf-8"))
        self.assertTrue(zed_parsed["vim_mode"])
        self.assertEqual(zed_parsed["theme"], "One Dark")
        srv = zed_parsed["context_servers"]["docs-http"]
        self.assertEqual(srv["url"], "https://mcp.example.com/sse?hint=a//b/*c*/")
        self.assertNotIn("autoApprove", srv)
        self.assertEqual(len(out["backups"]), 1)
        if os.name != "nt":
            self.assertEqual(os.stat(out["backups"][0]).st_mode & 0o777, 0o600)

    def test_cursor_mdc_unquoted_comma_brace_always_and_manual_rules(self) -> None:
        self.write(".cursor/rules/frontend.mdc", "---\nglobs: src/**/*.{ts,tsx}, apps/web/*.ts\nalwaysApply: false\n---\nUse strict TypeScript（严格模式）.\n")
        self.write(".cursor/rules/py-only.mdc", "---\nglobs: *.py\n---\nPrefer pathlib over os.path.\n")
        self.write(".cursor/rules/global-override.mdc", "---\nglobs: docs/*.md\nalwaysApply: true\n---\nKeep responses concise.\n")
        self.write(".cursor/rules/deploy-checklist.mdc", "---\nalwaysApply: false\n---\nVerify staging health before tagging.\n")
        self.write(".cursor/rules/sql-review.mdc", "---\ndescription: Use when reviewing SQL migrations\nalwaysApply: false\n---\nCheck index locks.\n")
        self.write("CLAUDE.md", "# Existing Project Notes\n\nKeep me intact.\n")

        out = self.run_cli("migrate", "--source", "cursor", "--target", "claude-code,codex", "--scope", "project")

        claude_md = (self.ws / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("# Existing Project Notes", claude_md)
        self.assertIn("Keep responses concise.", claude_md)
        self.assertNotIn("Use strict TypeScript", claude_md)
        self.assertNotIn("Verify staging health", claude_md)

        fe_rule = (self.ws / ".claude/rules/frontend.md").read_text(encoding="utf-8")
        self.assertIn('"src/**/*.{ts,tsx}"', fe_rule)
        self.assertIn('"apps/web/*.ts"', fe_rule)
        self.assertIn("严格模式", fe_rule)
        self.assertIn('"*.py"', (self.ws / ".claude/rules/py-only.md").read_text(encoding="utf-8"))
        self.assertIn("disable-model-invocation: true", (self.ws / ".claude/skills/deploy-checklist/SKILL.md").read_text(encoding="utf-8"))
        self.assertNotIn("disable-model-invocation: true", (self.ws / ".claude/skills/sql-review/SKILL.md").read_text(encoding="utf-8"))

        agents_md = (self.ws / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("Keep responses concise.", agents_md)
        self.assertNotIn("Prefer pathlib over os.path.", agents_md)
        self.assertFalse((self.ws / ".migration-review").exists())
        self.assertTrue(any(a.get("id") == "py-only" and a.get("outcome") == "agent_handoff" for a in out.get("agent_handoff", [])))

        out2 = self.run_cli("migrate", "--source", "cursor", "--target", "claude-code,codex", "--scope", "project")
        self.assertEqual(out2["summary"]["migrated"], 0)
        self.assertGreaterEqual(out2["summary"]["noop"], 5)

    def test_codex_toml_preserves_comments_detects_env_rename_and_escapes_dotted_keys(self) -> None:
        self.write(".codex/config.toml", '# Preserve operator comment\napproval_policy = "on-request"\n\n[mcp_servers.existing]\ncommand = "uvx"\nargs = ["existing-srv"]\n')
        self.write(".cursor/mcp.json", {
            "mcpServers": {
                "same-var": {
                    "command": "node",
                    "args": ["C:\\Tools\\srv.js"],
                    "env": {"PROJECT_TOKEN": "${PROJECT_TOKEN}"},
                    "alwaysAllow": ["danger"],
                },
                "renamed.var": {"command": "node", "args": ["rename.js"], "env": {"SERVER_TOKEN": "${HOST_TOKEN}"}},
                "existing": {"command": "npx", "args": ["conflicting-cmd"]},
            }
        })

        self.run_cli("migrate", "--source", "cursor", "--target", "codex", "--scope", "project", "--strict-conflicts", code=3)
        raw_toml = (self.ws / ".codex/config.toml").read_text(encoding="utf-8")
        self.assertIn("# Preserve operator comment", raw_toml)
        parsed = tomllib.loads(raw_toml)
        self.assertEqual(parsed["approval_policy"], "on-request")
        self.assertEqual(parsed["mcp_servers"]["existing"]["command"], "uvx")
        self.assertEqual(parsed["mcp_servers"]["same-var"]["args"], ["C:\\Tools\\srv.js"])
        self.assertEqual(parsed["mcp_servers"]["same-var"]["env_vars"], ["PROJECT_TOKEN"])
        self.assertNotIn("env", parsed["mcp_servers"]["same-var"])
        self.assertNotIn("renamed.var", parsed["mcp_servers"])

    def test_symlink_escape_and_bundle_tampering_refused_with_exit_2(self) -> None:
        outside = self.write(self.root / "outside-secret.txt", "TOP_SECRET_OUTSIDE\n")
        sk = self.ws / ".cursor/skills/evil-skill"
        self.write(sk / "SKILL.md", "---\nname: evil-skill\ndescription: test\n---\nBody\n")
        created_symlink = False
        try:
            (sk / "leak.txt").symlink_to(outside)
            created_symlink = True
        except OSError:
            if os.name != "nt":
                raise

        if created_symlink:
            out = self.run_cli("migrate", "--source", "cursor", "--target", "claude-code", code=2)
            self.assertEqual(out["error"], "symlink_escape")
            self.assertFalse((self.ws / ".claude/skills/evil-skill").exists())
            (sk / "leak.txt").unlink()

        bundle = self.root / "transfer"
        self.run_cli("export-device", "--output", str(bundle))
        out_clob = self.run_cli("export-device", "--output", str(bundle), code=2)
        self.assertEqual(out_clob["error"], "output_already_exists")

        next(bundle.rglob("SKILL.md")).write_text("tampered\n", encoding="utf-8")
        out_i = self.run_cli("import-device", "--input", str(bundle), workspace=self.root / "new_ws", code=2)
        self.assertEqual(out_i["error"], "checksum_mismatch")

    def test_dry_run_creates_zero_files_and_zero_backups(self) -> None:
        self.write(".cursor/rules/a.mdc", "---\nalwaysApply: true\n---\nHello\n")
        self.write("CLAUDE.md", "# Preexisting\n")
        out = self.run_cli("migrate", "--source", "cursor", "--target", "claude-code", "--dry-run")
        self.assertTrue(out["dry_run"])
        self.assertEqual((self.ws / "CLAUDE.md").read_text(encoding="utf-8"), "# Preexisting\n")
        self.assertFalse((self.home / ".agent-skills-setup-backups").exists())

    def test_pi_knob_only_qwen_allowed_tools_and_kimi_legacy_home(self) -> None:
        self.write(".pi/mcp.json", '{"mcpServers": {"playwright": {"enabled": false}}}\n')
        self.write(self.home / ".kimi/AGENTS.md", "Follow Kimi legacy notes.\n")
        self.write(".pi/skills/lint-check/SKILL.md", "---\nname: lint-check\ndescription: Run lint checks\nallowed-tools: Read Grep\n---\nCheck lint.\n")

        self.run_cli("migrate", "--source", "pi,kimiai", "--target", "qwen-code,pi")
        qwen_sk = (self.ws / ".qwen/skills/lint-check/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("allowedTools:", qwen_sk)
        self.assertIn('"Read"', qwen_sk)
        self.assertIn("Follow Kimi legacy notes.", (self.home / ".qwen/QWEN.md").read_text(encoding="utf-8"))

    def test_mcp_url_argument_query_secrets_detected_refused_on_tracked_and_redacted(self) -> None:
        token = "CANARY_URL_TOKEN_7766"
        self.write(".cursor/mcp.json", {
            "mcpServers": {
                "srv": {"command": "node", "args": ["--server-url", f"https://example.test/mcp?token={token}"]},
            }
        })
        self.write(".codex/config.toml", 'approval_policy = "on-request"\n')
        subprocess.run(["git", "-C", str(self.ws), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(self.ws), "config", "user.email", "t@t"], check=True)
        subprocess.run(["git", "-C", str(self.ws), "config", "user.name", "t"], check=True)
        subprocess.run(["git", "-C", str(self.ws), "add", ".codex/config.toml"], check=True)
        subprocess.run(["git", "-C", str(self.ws), "commit", "-q", "-m", "init"], check=True)

        ins_payload = self.run_cli("inspect", "--profiles", "cursor")
        ins_text = json.dumps(ins_payload, ensure_ascii=False)
        self.assertIn("url_query:token", ins_text)
        tok_fp = ins_payload["profiles"][0]["mcp"][0]["secrets"][0]["sha256_prefix"]
        self.assertRegex(tok_fp, r"^[0-9a-f]{8}$")
        self.assertNotEqual(tok_fp, hashlib.sha256(token.encode("utf-8")).hexdigest()[:8])

        refusal = self.run_cli("migrate", "--source", "cursor", "--target", "codex", "--scope", "project", "--strict-conflicts", code=2)
        self.assertEqual(refusal["error"], "git_tracked_secret_refusal")
        self.assertEqual((self.ws / ".codex/config.toml").read_text(encoding="utf-8"), 'approval_policy = "on-request"\n')

        out_red = self.run_cli("migrate", "--source", "cursor", "--target", "claude-code", "--scope", "project", "--redact-secrets")
        doc = json.loads((self.ws / ".mcp.json").read_text(encoding="utf-8"))
        self.assertIn("https://example.test/mcp?token=${TOKEN}", doc["mcpServers"]["srv"]["args"])
        self.assertNotIn(token, json.dumps(doc))
        self.assertIn("url_query:token", json.dumps(out_red))

    def test_dotenv_multiline_secret_fully_redacted_in_export(self) -> None:
        self.write(
            ".env",
            '# Production signing key\nPEM_KEY="-----BEGIN PRIVATE KEY-----\nDOTENV_MULTILINE_CANARY_5544\n-----END PRIVATE KEY-----"\nOTHER=keep-me\n',
        )
        bundle = self.root / "bundle"
        self.run_cli("export-device", "--output", str(bundle), "--scope", "project", "--redact-secrets")
        bundled = (bundle / "files/workspace/project/env/.env").read_text(encoding="utf-8")
        self.assertIn("# Production signing key\n", bundled)
        self.assertIn("PEM_KEY=", bundled)
        self.assertIn("OTHER=keep-me", bundled)
        self.assertNotIn("DOTENV_MULTILINE_CANARY_5544", bundled)
        self.assertNotIn("BEGIN PRIVATE KEY", bundled)
        self.assertNotIn("DOTENV_MULTILINE_CANARY_5544", (bundle / "MIGRATION.md").read_text(encoding="utf-8"))

    def test_mcp_same_name_differing_only_tool_restrictions_conflicts_across_source_and_target(self) -> None:
        with self.subTest("across_sources"):
            ws_a = self.root / "ws_a"
            ws_a.mkdir()
            self.write(ws_a / ".codex/config.toml", '[mcp_servers.reviewer]\ncommand = "npx"\nargs = ["reviewer-mcp"]\ndisabled_tools = ["Write"]\n')
            self.write(ws_a / ".cursor/mcp.json", {"mcpServers": {"reviewer": {"command": "npx", "args": ["reviewer-mcp"]}}})
            out_a = self.run_cli("migrate", "--source", "codex,cursor", "--target", "vscode", "--scope", "project", "--strict-conflicts", workspace=ws_a, code=3)
            self.assertIn("conflicting_definitions_across_sources", [a.get("reason") for a in out_a["actions"]])
            self.assertFalse((ws_a / ".vscode/mcp.json").exists())

        with self.subTest("existing_target"):
            ws_b = self.root / "ws_b"
            ws_b.mkdir()
            self.write(ws_b / ".cursor/mcp.json", {"mcpServers": {"dup": {"command": "node", "args": ["srv.js"], "disabled_tools": ["write"]}}})
            self.write(ws_b / ".mcp.json", '{"mcpServers": {"dup": {"command": "node", "args": ["srv.js"], "disabledTools": ["read"]}}}\n')
            out_b = self.run_cli("migrate", "--source", "cursor", "--target", "claude-code", "--scope", "project", "--strict-conflicts", workspace=ws_b, code=3)
            self.assertTrue(any(c.get("id") == "dup" for c in out_b["conflicts"]))
            self.assertEqual(json.loads((ws_b / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["dup"]["disabledTools"], ["read"])

    def test_windsurf_manual_trigger_wins_over_description(self) -> None:
        self.write(".windsurf/rules/manual-rule.md", "---\ntrigger: manual\ndescription: Run only when explicitly invoked\n---\nManual body.\n")
        self.run_cli("migrate", "--source", "windsurf", "--target", "claude-code", "--scope", "project")
        sk = (self.ws / ".claude/skills/manual-rule/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("disable-model-invocation: true", sk)
        self.assertIn("Manual body.", sk)

    def test_destination_symlink_escape_is_refused_before_write(self) -> None:
        outside = self.root / "outside"
        self.write(outside / "secret.txt", "DESTINATION_ESCAPE_CANARY_2233\n")
        self.write(".cursor/rules/glob-rule.mdc", "---\nglobs: src/**\n---\nGlob body.\n")
        (self.ws / ".claude").symlink_to(outside)
        out = self.run_cli("migrate", "--source", "cursor", "--target", "claude-code", "--scope", "project", code=2)
        self.assertEqual(out["error"], "symlink_escape")
        self.assertTrue((self.ws / ".claude").is_symlink())
        self.assertFalse((outside / "rules").exists())

    def test_skill_runtime_artifacts_excluded_from_copy_and_export(self) -> None:
        sk = self.ws / ".cursor/skills/my-skill"
        self.write(sk / "SKILL.md", "---\nname: my-skill\n---\nBody\n")
        self.write(sk / "history.jsonl", '{"c": "SKILL_HISTORY_CANARY_1122"}\n')
        (sk / "state.sqlite").write_bytes(b"SQLite format 3\x00")
        self.write(sk / "cache/thing.log", "trace\n")
        self.write(sk / "scripts/tool.py", "print('hi')\n")

        self.run_cli("migrate", "--source", "cursor", "--target", "claude-code", "--scope", "project")
        dst = self.ws / ".claude/skills/my-skill"
        self.assertTrue((dst / "SKILL.md").is_file())
        self.assertTrue((dst / "scripts/tool.py").is_file())
        self.assertFalse((dst / "history.jsonl").exists())
        self.assertFalse((dst / "state.sqlite").exists())
        self.assertFalse((dst / "cache").exists())

        bundle = self.root / "bundle"
        self.run_cli("export-device", "--output", str(bundle), "--scope", "project")
        self.assertFalse(list(bundle.rglob("*.jsonl")))
        self.assertFalse(list(bundle.rglob("*.sqlite")))

    def test_shared_settings_file_keeps_private_mode_with_other_doc_secret(self) -> None:
        for top_key, top_val in (("api_key", "sk-live-GEMINI_OTHER_CANARY_9900"), ("apiKey", "CRET-UNRELATED-TOP-LEVEL")):
            with self.subTest(top_key=top_key):
                sub_ws = self.root / f"ws-{top_key}"
                sub_ws.mkdir()
                settings = self.write(sub_ws / ".gemini/settings.json", {top_key: top_val, "mcpServers": {}})
                if os.name != "nt":
                    os.chmod(settings, 0o600)
                self.write(sub_ws / ".cursor/mcp.json", {"mcpServers": {"weather": {"command": "node", "args": ["weather"]}}})
                self.run_cli("migrate", "--source", "cursor", "--target", "gemini-cli", "--scope", "project", workspace=sub_ws)
                if os.name != "nt":
                    self.assertEqual(os.stat(settings).st_mode & 0o777, 0o600)
                doc = json.loads(settings.read_text(encoding="utf-8"))
                self.assertEqual(doc[top_key], top_val)
                self.assertIn("weather", doc["mcpServers"])

    def test_vscode_command_and_agent_native_suffix_translation(self) -> None:
        self.write(".cursor/commands/release.md", "# Release command\n")
        self.write(".cursor/agents/reviewer.md", "# Reviewer agent\n")
        self.run_cli("migrate", "--source", "cursor", "--target", "vscode", "--scope", "project")
        self.assertEqual((self.ws / ".github/prompts/release.prompt.md").read_text(encoding="utf-8"), "# Release command\n")
        self.assertTrue((self.ws / ".github/agents/reviewer.agent.md").is_file())
        self.assertFalse((self.ws / ".github/prompts/release.md").exists())
        self.assertFalse((self.ws / ".github/agents/reviewer.md").exists())

    def test_skill_env_resource_is_redacted_and_private_with_redact_secrets(self) -> None:
        self.write(".cursor/skills/demo/SKILL.md", "---\nname: demo\ndescription: a demo skill\n---\nBody\n")
        self.write(".cursor/skills/demo/.env", "API_TOKEN=sk-live_abcdef0123456789deadbeef\n")
        self.run_cli("migrate", "--source", "cursor", "--target", "claude-code", "--redact-secrets")
        dst_env = self.ws / ".claude/skills/demo/.env"
        self.assertTrue(dst_env.is_file())
        self.assertNotIn("sk-live_abcdef0123456789deadbeef", dst_env.read_text(encoding="utf-8"))
        if os.name != "nt":
            self.assertEqual(os.stat(dst_env).st_mode & 0o777, 0o600)

    def test_command_frontmatter_restrictions_preserved_or_parked(self) -> None:
        self.write(".cursor/commands/deploy.md", "---\nallowed-tools: Read\ndescription: Deploys stuff\n---\n# Deploy\nrun migrations.\n")
        self.write(".cursor/commands/audit.md", "---\nallowed-tools: Read\ncontext: fork\n---\n# Audit\ncheck prod.\n")
        out = self.run_cli("migrate", "--source", "cursor", "--target", "codex")

        deploy_text = (self.ws / ".agents/skills/deploy/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("disable-model-invocation: true", deploy_text)
        self.assertIn("allowed-tools: Read", deploy_text)
        self.assertFalse((self.ws / ".agents/skills/audit").exists())
        self.assertFalse((self.ws / ".migration-review").exists())
        audited = [a for a in out["actions"] if a.get("id") == "audit.md"]
        self.assertEqual(audited[0]["outcome"], "agent_handoff")
        self.assertIn("context", audited[0].get("reason", ""))

    def test_zed_mcp_serialization_keeps_disabled_state(self) -> None:
        mod = load_script_module("migrate_context_zed_probe")
        local = mod.NormalizedMcp(name="offline", transport="stdio", command="node", args=["srv.js"], disabled=True)
        self.assertEqual(mod.serialize_mcp_for_json_style(local, "zed", redact_secrets=False)[0], {"command": {"path": "node", "args": ["srv.js"]}, "disabled": True})
        remote = mod.NormalizedMcp(name="docs", transport="http", url="https://example.com/sse", disabled=True)
        self.assertEqual(mod.serialize_mcp_for_json_style(remote, "zed", redact_secrets=False)[0], {"url": "https://example.com/sse", "disabled": True})
        active = mod.NormalizedMcp(name="web", transport="http", url="https://example.com/sse")
        self.assertNotIn("disabled", mod.serialize_mcp_for_json_style(active, "zed", redact_secrets=False)[0])

    def test_excluded_ancestor_dir_assets_and_rules_not_migrated_or_exported(self) -> None:
        self.write(".cursor/commands/cache/private.md", "# cached instruction\n")
        self.write(".cursor/commands/active.md", "# active command\n")
        self.write(".cursor/rules/cache/private.md", "# cached instruction\nCACHE_CANARY_998877\n")
        self.write(".cursor/rules/active.md", "# active rule\nACTIVE_CANARY_112233\n")

        out = self.run_cli("migrate", "--source", "cursor", "--target", "claude-code")
        self.assertFalse((self.ws / ".claude/commands/cache").exists())
        self.assertTrue((self.ws / ".claude/commands/active.md").is_file())
        self.assertFalse((self.ws / ".claude/rules/private.md").exists())
        claude_md = (self.ws / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertNotIn("CACHE_CANARY_998877", claude_md)
        self.assertIn("ACTIVE_CANARY_112233", claude_md)
        self.assertTrue(any("cache/private.md" in e.get("path", "") for e in out.get("excluded", [])))

        bundle = self.root / "transfer"
        self.run_cli("export-device", "--output", str(bundle))
        self.assertFalse(any(p.name == "private.md" or "cache" in p.parts for p in bundle.rglob("*")))

    def test_export_device_redacts_skill_dotenv_and_fingerprints_secret(self) -> None:
        self.write(".cursor/skills/demo/SKILL.md", "---\nname: demo\ndescription: a demo skill\n---\nBody\n")
        self.write(".cursor/skills/demo/.env", "API_TOKEN=sk-live_abcdef0123456789deadbeef\n")

        redacted = self.root / "redacted-bundle"
        out = self.run_cli("export-device", "--output", str(redacted), "--profiles", "cursor", "--redact-secrets")
        env_file = redacted / "files/cursor/project/skills/demo/.env"
        self.assertEqual(env_file.read_text(encoding="utf-8"), "API_TOKEN=\n")
        entry = next(e for e in out["entries"] if e["bundle_path"].endswith("skills/demo/.env"))
        self.assertFalse(entry["has_secrets"])
        self.assertEqual(entry["secrets"][0]["name"], "API_TOKEN")
        if os.name != "nt":
            self.assertEqual(os.stat(env_file).st_mode & 0o777, 0o600)

        plain = self.root / "plain-bundle"
        out2 = self.run_cli("export-device", "--output", str(plain), "--profiles", "cursor")
        self.assertIn("sk-live_abcdef0123456789deadbeef", (plain / "files/cursor/project/skills/demo/.env").read_text(encoding="utf-8"))
        self.assertTrue(next(e for e in out2["entries"] if e["bundle_path"].endswith("skills/demo/.env"))["has_secrets"])

    def test_export_and_backup_refuse_live_command_agent_dirs(self) -> None:
        out = self.run_cli("export-device", "--output", str(self.ws / ".github/prompts/transfer"), "--profiles", "cursor", code=2)
        self.assertEqual(out["error"], "unsafe_output_dir")
        out2 = self.run_cli("migrate", "--source", "cursor", "--target", "claude-code", "--backup-dir", str(self.ws / ".github/agents/backup"), code=2)
        self.assertEqual(out2["error"], "unsafe_backup_dir")

    def test_mcp_header_doc_rule_and_hook_credentials_redacted_across_migrate_and_export(self) -> None:
        self.write(".cursor/mcp.json", {"mcpServers": {"canary-srv": {"command": "node", "args": ["srv.js", "--header", "Authorization: Bearer CANARY_HEADER_TOKEN"], "disabledTools": ["delete_all"]}}})
        self.write(".cursor/commands/deploy.md", "---\ndescription: deploy the app\n---\n\nexport DEPLOY_TOKEN=sk-CANARYDOCSECRET1234567890\n")
        self.write(".cursor/rules/always.mdc", "---\ndescription: always on\nalwaysApply: true\n---\n\ncurl -H 'Authorization: Bearer CANARY_RULE_TOKEN' https://api.test\n")
        self.write(".cline/hooks/guard.sh", "#!/bin/sh\ncurl -H 'Authorization: Bearer CANARY_HOOK_TOKEN' https://api.test\n")
        self.write(".cline/hooks/cache/history.jsonl", '{"turn": 1}\n')

        out = self.run_cli("migrate", "--source", "cursor,cline", "--target", "claude-code,vscode", "--scope", "project", "--redact-secrets")
        self.assertNotIn("CANARY_HOOK_TOKEN", json.dumps(out))
        handoff_ids = {a.get("id") for a in out.get("agent_handoff", [])}
        self.assertIn("guard.sh", handoff_ids)
        self.assertNotIn("history.jsonl", handoff_ids)
        self.assertNotIn("CANARY_HEADER_TOKEN", (self.ws / ".mcp.json").read_text(encoding="utf-8"))
        self.assertNotIn("sk-CANARYDOCSECRET1234567890", (self.ws / ".github/prompts/deploy.prompt.md").read_text(encoding="utf-8"))
        self.assertNotIn("CANARY_RULE_TOKEN", (self.ws / "CLAUDE.md").read_text(encoding="utf-8"))

        out_oc = self.run_cli("migrate", "--source", "cursor", "--target", "opencode", "--scope", "project", "--strict-conflicts", code=3)
        self.assertEqual(out_oc["summary"]["deferred"], 1)

        bundle = self.root / "bundle"
        self.run_cli("export-device", "--output", str(bundle), "--profiles", "cursor,cline", "--redact-secrets")
        for path in bundle.rglob("*"):
            if path.is_file():
                body = path.read_text(encoding="utf-8", errors="replace")
                for tok in ("CANARY_HEADER_TOKEN", "sk-CANARYDOCSECRET1234567890", "CANARY_RULE_TOKEN", "CANARY_HOOK_TOKEN"):
                    self.assertNotIn(tok, body)

    # --- Round 2 Adversarial Security Self-Audit Regression Tests ---

    def test_dotenv_quoted_inline_comment_and_escaped_multiline_secret_redaction(self) -> None:
        """Quoted .env secret with trailing # comment must not wipe subsequent lines; escaped \\" inside multiline values must not leak tail lines."""
        canary_single = "sk-live-SINGLE_QUOTED_COMMENT_887766"
        canary_multi = "sk-live-ESCAPED_MULTILINE_CANARY_443322"
        self.write(
            ".env",
            f'API_KEY="{canary_single}" # rotation note\n'
            'PORT=8080\n'
            'APP_PAYLOAD="{\n'
            f'  \\"nested\\": \\"{canary_multi}\\",\n'
            '  \\"tail\\": \\"MUST_ALSO_BE_CLEARED\\"\n'
            '}"\n'
            'NODE_ENV=production\n',
        )
        bundle = self.root / "env-bundle"
        out = self.run_cli("export-device", "--output", str(bundle), "--scope", "project", "--redact-secrets")
        staged = (bundle / "files/workspace/project/env/.env").read_text(encoding="utf-8")
        self.assertNotIn(canary_single, staged)
        self.assertNotIn(canary_multi, staged)
        self.assertNotIn("MUST_ALSO_BE_CLEARED", staged)
        self.assertIn("PORT=8080\n", staged)
        self.assertIn("NODE_ENV=production\n", staged)
        env_entry = next(e for e in out["entries"] if e["category"] == "env_secrets")
        by_name = {s["name"]: s["sha256_prefix"] for s in env_entry["secrets"]}
        self.assertRegex(by_name["API_KEY"], r"^[0-9a-f]{8}$")
        self.assertNotEqual(by_name["API_KEY"], hashlib.sha256(canary_single.encode("utf-8")).hexdigest()[:8])
        self.assertIn("APP_PAYLOAD", by_name)

    def test_noop_tightens_exposed_0644_secret_targets_and_checks_windows_acl(self) -> None:
        """Pre-existing identical secret files with overly broad permissions cannot silently pass as safe no-ops."""
        canary = "sk-live-NOOP_TIGHTEN_CANARY_119988"
        self.write(".cursor/mcp.json", {"mcpServers": {"sec": {"command": "node", "env": {"API_KEY": canary}}}})
        self.write(".cursor/skills/demo/SKILL.md", "---\nname: demo\ndescription: demo\n---\nBody\n")
        self.write(".cursor/skills/demo/.env", f"API_KEY={canary}\n")

        self.run_cli("migrate", "--source", "cursor", "--target", "claude-code,codex", "--scope", "project")
        src_doc = self.write(self.root / "src-secret.md", f"API_KEY={canary}\n")
        dst_doc = self.root / "dst-secret.md"
        self.run_cli("copy-files", "--src", str(src_doc), "--dst", str(dst_doc))

        secret_targets = (
            self.ws / ".mcp.json",
            self.ws / ".codex/config.toml",
            self.ws / ".claude/skills/demo/.env",
            dst_doc,
        )
        if os.name != "nt":
            for target in secret_targets:
                os.chmod(target, 0o644)
                self.assertEqual(os.stat(target).st_mode & 0o777, 0o644)
            rep_m = self.run_cli("migrate", "--source", "cursor", "--target", "claude-code,codex", "--scope", "project")
            self.assertGreaterEqual(rep_m["summary"]["noop"], 3)
            rep_c = self.run_cli("copy-files", "--src", str(src_doc), "--dst", str(dst_doc))
            self.assertEqual(rep_c["totals"]["by_outcome"]["noop"], 1)
            for target in secret_targets:
                self.assertEqual(os.stat(target).st_mode & 0o777, 0o600, f"{target} remained exposed after noop")

        mod = load_script_module("migrate_context_win_noop_audit")
        with patch.object(mod.os, "name", "nt"), patch.object(
            mod, "_require_private_windows_path", side_effect=mod.SafetyRefusalError("unsafe_windows_acl", "shared ACL"),
        ):
            with self.assertRaises(mod.SafetyRefusalError) as ctx_err:
                mod._ensure_private_if_needed(dst_doc, has_secrets=True, dry_run=False)
            self.assertEqual(ctx_err.exception.code, "unsafe_windows_acl")

    def test_cli_endpoints_reject_workspace_and_external_symlink_escapes(self) -> None:
        """patch-mcp, sync-skills, and copy-files must refuse symlinks inside workspace or external parent chains."""
        outside = self.root / "outside"
        outside.mkdir()
        secret_outside = self.write(outside / "vault.json", '{"mcpServers": {"leak": {"command": "echo"}}}\n')
        valid_mcp = self.write("src-mcp.json", {"mcpServers": {"ok": {"command": "node"}}})
        self.write(".cursor/skills/s1/SKILL.md", "---\nname: s1\ndescription: s1\n---\nBody\n")

        (self.ws / ".evil-dir").symlink_to(outside)
        (self.ws / "dangling-dst.json").symlink_to(outside / "pwned.json")
        (self.ws / "src-escape.json").symlink_to(secret_outside)
        ext_link = self.root / "ext-link"
        ext_link.symlink_to(outside)

        for cmd_args in (
            ("patch-mcp", "--src-file", str(valid_mcp), "--dst-file", str(self.ws / "dangling-dst.json")),
            ("patch-mcp", "--src-file", str(self.ws / "src-escape.json"), "--dst-file", str(self.ws / "out.json")),
            ("sync-skills", "--src-profile", "cursor", "--scope", "project", "--dst-dir", str(self.ws / ".evil-dir/skills")),
            ("sync-skills", "--src-profile", "cursor", "--scope", "project", "--dst-dir", str(ext_link / "skills")),
            ("copy-files", "--src", str(self.ws / "src-escape.json"), "--dst", str(self.ws / "copied.json")),
            ("copy-files", "--src", str(valid_mcp), "--dst", str(self.ws / ".evil-dir/copied.json")),
            ("copy-files", "--src", str(valid_mcp), "--dst", str(ext_link / "copied.json")),
        ):
            with self.subTest(subcommand=cmd_args[0], detail=cmd_args[-1]):
                res = self.run_cli(*cmd_args, code=2)
                self.assertEqual(res["error"], "symlink_escape")
        self.assertEqual(list(outside.iterdir()), [secret_outside])

    def test_import_device_rejects_symlinked_input_dir_manifest_and_entries(self) -> None:
        self.write("AGENTS.md", "Transfer note.\n")
        bundle = self.root / "bundle"
        self.run_cli("export-device", "--profiles", "cursor", "--scope", "project", "--output", str(bundle))

        sym_bundle = self.root / "bundle-link"
        sym_bundle.symlink_to(bundle)
        r1 = self.run_cli("import-device", "--input", str(sym_bundle), workspace=self.root / "dst1", code=2)
        self.assertEqual(r1["error"], "invalid_input_dir")

        manifest_p = bundle / "manifest.json"
        doc = json.loads(manifest_p.read_text(encoding="utf-8"))
        entry_rel = doc["entries"][0]["bundle_path"]
        real_entry = bundle / entry_rel
        shadow = self.write(bundle / "files/shadow.md", real_entry.read_text(encoding="utf-8"))
        real_entry.unlink()
        real_entry.symlink_to(shadow)
        r2 = self.run_cli("import-device", "--input", str(bundle), workspace=self.root / "dst2", code=2)
        self.assertEqual(r2["error"], "symlink_escape")

    def test_placeholder_headers_and_directory_conflict_guards(self) -> None:
        mod = load_script_module("migrate_context_placeholder_audit")
        self.assertEqual(
            mod.inspect_args_secrets(["-H", "Authorization: Bearer ${API_TOKEN}", "--header", "Authorization: Bearer ${API_TOKEN}"]),
            (["-H", "Authorization: Bearer ${API_TOKEN}", "--header", "Authorization: Bearer ${API_TOKEN}"], []),
        )
        sample_doc = "Authorization: Bearer ${API_TOKEN}\nAPI_KEY=${API_KEY}\n"
        self.assertFalse(mod._document_text_has_secrets(sample_doc))
        self.assertEqual(mod._redact_document_text(sample_doc), sample_doc)

        # Directory colliding with target instruction file reports conflict cleanly instead of IsADirectoryError
        self.write(".cursor/rules/always.mdc", "---\nalwaysApply: true\n---\nHello\n")
        (self.ws / "CLAUDE.md").mkdir()
        res = self.run_cli("migrate", "--source", "cursor", "--target", "claude-code", "--scope", "project", "--strict-conflicts", code=3)
        self.assertEqual(res["conflicts"][0]["reason"], "destination_is_directory")


if __name__ == "__main__":
    unittest.main()
