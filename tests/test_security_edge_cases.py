"""Security and CLI edge-case tests: --allow-broaden-scope, --dst-format, manifest tampering, and BackupManager guards."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import subprocess
import tomllib
import unittest

from support import WorkspaceTestCase, load_script_module


class SecurityAndCliEdgeCaseTests(WorkspaceTestCase):
    def test_allow_broaden_scope_on_migrate_and_import_device_including_zed_shadow_warning(self) -> None:
        self.write(
            ".cursor/rules/py-tests.mdc",
            '---\nglobs: "tests/**/*.py"\nalwaysApply: false\n---\nUse deterministic fixtures.\n',
        )

        # Default (without --allow-broaden-scope): glob rule to Codex is not widened into AGENTS.md
        default_res = self.run_cli(
            "migrate", "--source", "cursor", "--target", "codex",
            "--scope", "project", "--categories", "instructions", "--strict-conflicts",
            code=3,
        )
        self.assertEqual(default_res["summary"]["migrated"], 0)
        self.assertFalse((self.ws / "AGENTS.md").exists())

        # Opt-in --allow-broaden-scope: merges scoped guideline into AGENTS.md and is idempotent
        broad_args = (
            "migrate", "--source", "cursor", "--target", "codex",
            "--scope", "project", "--categories", "instructions",
            "--allow-broaden-scope", "--strict-conflicts",
        )
        first = self.run_cli(*broad_args)
        self.assertEqual(first["summary"]["migrated"], 1)
        self.assertIn("--allow-broaden-scope", first["actions"][0].get("note", ""))
        agents_text = (self.ws / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("tests/**/*.py", agents_text)
        self.assertIn("Use deterministic fixtures.", agents_text)
        again = self.run_cli(*broad_args)
        self.assertEqual(again["summary"]["migrated"], 0)
        self.assertEqual(again["summary"]["conflict"], 0)
        self.assertGreaterEqual(again["summary"]["noop"], 1)
        self.assertEqual((self.ws / "AGENTS.md").read_text(encoding="utf-8"), agents_text)

        # Zed target with higher-priority AGENT.md must emit zed_first_match_shadow_check when broadening
        zed_ws = self.root / "zed_ws"
        zed_ws.mkdir()
        self.write(
            zed_ws / ".cursor/rules/py-tests.mdc",
            '---\nglobs: "tests/**/*.py"\nalwaysApply: false\n---\nUse deterministic fixtures.\n',
        )
        self.write(zed_ws / "AGENT.md", "Higher-priority Zed file.\n")
        zed_res = self.run_cli(
            "migrate", "--source", "cursor", "--target", "zed",
            "--scope", "project", "--categories", "instructions", "--allow-broaden-scope",
            workspace=zed_ws,
        )
        self.assertEqual(zed_res["summary"]["migrated"], 1)
        shadow_warns = [w for w in zed_res["warnings"] if w.get("code") == "zed_first_match_shadow_check"]
        self.assertEqual([w["present_files"] for w in shadow_warns], [["AGENT.md"]])

        # import-device --allow-broaden-scope from a clean Cursor bundle containing only the glob rule
        exp_ws = self.root / "exp_ws"
        exp_ws.mkdir()
        self.write(
            exp_ws / ".cursor/rules/py-tests.mdc",
            '---\nglobs: "tests/**/*.py"\nalwaysApply: false\n---\nUse deterministic fixtures.\n',
        )
        bundle = self.root / "glob-bundle"
        self.run_cli(
            "export-device", "--output", str(bundle), "--profiles", "cursor",
            "--scope", "project", "--categories", "instructions",
            workspace=exp_ws,
        )
        imp_ws = self.root / "imp_ws"
        imp_ws.mkdir()
        imp_default = self.run_cli(
            "import-device", "--input", str(bundle), "--target", "codex",
            "--scope", "project", "--strict-conflicts", workspace=imp_ws, code=3,
        )
        self.assertEqual(imp_default["summary"]["migrated"], 0)
        self.assertFalse((imp_ws / "AGENTS.md").exists())

        imp_broad = self.run_cli(
            "import-device", "--input", str(bundle), "--target", "codex",
            "--scope", "project", "--allow-broaden-scope", "--strict-conflicts",
            workspace=imp_ws,
        )
        self.assertEqual(imp_broad["summary"]["migrated"], 1)
        self.assertIn("Use deterministic fixtures.", (imp_ws / "AGENTS.md").read_text(encoding="utf-8"))

    def test_patch_mcp_explicit_dst_format_on_extensionless_targets(self) -> None:
        src = self.write("src-mcp.json", {
            "mcpServers": {
                "local-db": {
                    "command": "node",
                    "args": ["server.mjs"],
                    "env": {"DB_URL": "${DB_URL}"},
                }
            }
        })

        json_target = self.ws / "mcp_json_no_ext"
        first_json = self.run_cli(
            "patch-mcp", "--src-file", str(src), "--dst-file", str(json_target),
            "--dst-format", "json", "--dst-key-path", "mcpServers",
        )
        self.assertEqual(first_json["totals"]["by_outcome"]["migrated"], 1)
        parsed_json = json.loads(json_target.read_text(encoding="utf-8"))
        self.assertEqual(parsed_json["mcpServers"]["local-db"]["command"], "node")
        repeat_json = self.run_cli(
            "patch-mcp", "--src-file", str(src), "--dst-file", str(json_target),
            "--dst-format", "json", "--dst-key-path", "mcpServers",
        )
        self.assertEqual(repeat_json["totals"]["by_outcome"]["noop"], 1)

        toml_target = self.ws / "mcp_toml_no_ext"
        first_toml = self.run_cli(
            "patch-mcp", "--src-file", str(src), "--dst-file", str(toml_target),
            "--dst-format", "toml", "--dst-key-path", "mcp_servers",
        )
        self.assertEqual(first_toml["totals"]["by_outcome"]["migrated"], 1)
        parsed_toml = tomllib.loads(toml_target.read_text(encoding="utf-8"))
        self.assertEqual(parsed_toml["mcp_servers"]["local-db"]["command"], "node")
        self.assertEqual(parsed_toml["mcp_servers"]["local-db"]["env_vars"], ["DB_URL"])
        repeat_toml = self.run_cli(
            "patch-mcp", "--src-file", str(src), "--dst-file", str(toml_target),
            "--dst-format", "toml", "--dst-key-path", "mcp_servers",
        )
        self.assertEqual(repeat_toml["totals"]["by_outcome"]["noop"], 1)

    def test_import_device_manifest_corruption_and_tampering_refusals(self) -> None:
        self.write("CLAUDE.md", "Keep clean.\n")
        clean_bundle = self.root / "clean-bundle"
        self.run_cli(
            "export-device", "--output", str(clean_bundle), "--profiles", "claude-code",
            "--scope", "project", "--categories", "instructions",
        )
        clean_manifest = json.loads((clean_bundle / "manifest.json").read_text(encoding="utf-8"))
        first_entry = clean_manifest["entries"][0]

        def import_fails(bundle_dir: Path, expected_error: str) -> None:
            dst_ws = self.root / f"dst_{expected_error}_{bundle_dir.name}"
            dst_ws.mkdir(exist_ok=True)
            err = self.run_cli(
                "import-device", "--input", str(bundle_dir), "--target", "same",
                workspace=dst_ws, code=2,
            )
            self.assertEqual(err["error"], expected_error)
            self.assertEqual(list(dst_ws.iterdir()), [])

        # 1. missing_manifest
        empty_dir = self.root / "missing-manifest"
        empty_dir.mkdir()
        import_fails(empty_dir, "missing_manifest")

        # 2. corrupt_manifest (non-list entries and non-dict entry)
        for label, bad_doc in (
            ("nonlist", {"schema_version": 1, "entries": "bad"}),
            ("nondict", {"schema_version": 1, "entries": ["not-an-object"]}),
        ):
            bad_dir = self.root / f"corrupt-{label}"
            self.write(bad_dir / "manifest.json", bad_doc)
            import_fails(bad_dir, "corrupt_manifest")

        # 3. duplicate_bundle_path
        dup_dir = self.root / "dup-bundle"
        dup_file = dup_dir / first_entry["bundle_path"]
        dup_file.parent.mkdir(parents=True, exist_ok=True)
        dup_file.write_bytes((clean_bundle / first_entry["bundle_path"]).read_bytes())
        dup_manifest = {**clean_manifest, "entries": [first_entry, dict(first_entry)]}
        self.write(dup_dir / "manifest.json", dup_manifest)
        import_fails(dup_dir, "duplicate_bundle_path")

        # 4. missing_bundle_file
        miss_dir = self.root / "miss-file-bundle"
        self.write(miss_dir / "manifest.json", clean_manifest)
        import_fails(miss_dir, "missing_bundle_file")

        # 5. traversal in bundle_path rejected before touching disk
        trav_dir = self.root / "trav-bundle"
        trav_entry = {**first_entry, "bundle_path": "../escape.md"}
        self.write(trav_dir / "manifest.json", {**clean_manifest, "entries": [trav_entry]})
        dst_trav = self.root / "dst_trav"
        dst_trav.mkdir()
        err_trav = self.run_cli(
            "import-device", "--input", str(trav_dir), "--target", "same",
            workspace=dst_trav, code=2,
        )
        self.assertIn(err_trav["error"], {"path_traversal", "invalid_document_path"})
        self.assertEqual(list(dst_trav.iterdir()), [])

    def test_backup_manager_refuses_existing_backup_and_target_collision(self) -> None:
        self.write(".cursor/rules/style.mdc", "---\nalwaysApply: true\n---\nNew cursor rule.\n")
        existing_claude = self.write("CLAUDE.md", "# Original Claude instructions\n")
        original_bytes = existing_claude.read_bytes()

        # backup_already_exists: pre-existing backup file must not be overwritten
        backup_dir = self.root / "existing-backups"
        prior_backup = self.write(backup_dir / "workspace/CLAUDE.md", "Prior rollback snapshot\n")
        err_exists = self.run_cli(
            "migrate", "--source", "cursor", "--target", "claude-code",
            "--scope", "project", "--categories", "instructions",
            "--backup-dir", str(backup_dir),
            code=2,
        )
        self.assertEqual(err_exists["error"], "backup_already_exists")
        self.assertEqual(existing_claude.read_bytes(), original_bytes)
        self.assertEqual(prior_backup.read_text(encoding="utf-8"), "Prior rollback snapshot\n")

        # backup_target_collision: backup_dir/workspace IS the workspace itself
        collision_root = self.root / "collision-root"
        collision_ws = collision_root / "workspace"
        collision_ws.mkdir(parents=True)
        self.write(collision_ws / ".cursor/rules/style.mdc", "---\nalwaysApply: true\n---\nNew cursor rule.\n")
        col_claude = self.write(collision_ws / "CLAUDE.md", "# Original Claude instructions\n")
        err_col = self.run_cli(
            "migrate", "--source", "cursor", "--target", "claude-code",
            "--scope", "project", "--categories", "instructions",
            "--backup-dir", str(collision_root),
            workspace=collision_ws,
            code=2,
        )
        self.assertEqual(err_col["error"], "backup_target_collision")
        self.assertEqual(col_claude.read_text(encoding="utf-8"), "# Original Claude instructions\n")

    def test_backup_manager_refuses_symlinked_backup_subpath(self) -> None:
        self.write(".cursor/rules/style.mdc", "---\nalwaysApply: true\n---\nNew cursor rule.\n")
        existing_claude = self.write("CLAUDE.md", "# Original Claude instructions\n")

        # External symlink inside backup dir -> symlink_escape
        ext_backup_dir = self.root / "sym-backups-ext"
        ext_backup_dir.mkdir()
        outside = self.root / "outside-dir"
        outside.mkdir()
        try:
            os.symlink(outside, ext_backup_dir / "workspace", target_is_directory=True)
        except OSError:
            self.skipTest("Platform/account does not permit creating directory symlinks")

        err_ext = self.run_cli(
            "migrate", "--source", "cursor", "--target", "claude-code",
            "--scope", "project", "--categories", "instructions",
            "--backup-dir", str(ext_backup_dir),
            code=2,
        )
        self.assertEqual(err_ext["error"], "symlink_escape")
        self.assertEqual(existing_claude.read_text(encoding="utf-8"), "# Original Claude instructions\n")
        self.assertEqual(list(outside.iterdir()), [])

        # Contained internal symlink inside backup dir -> unsafe_backup_path
        int_backup_dir = self.root / "sym-backups-int"
        real_sub = int_backup_dir / "real-sub"
        real_sub.mkdir(parents=True)
        os.symlink(real_sub, int_backup_dir / "workspace", target_is_directory=True)

        err_int = self.run_cli(
            "migrate", "--source", "cursor", "--target", "claude-code",
            "--scope", "project", "--categories", "instructions",
            "--backup-dir", str(int_backup_dir),
            code=2,
        )
        self.assertEqual(err_int["error"], "unsafe_backup_path")
        self.assertEqual(existing_claude.read_text(encoding="utf-8"), "# Original Claude instructions\n")
        self.assertEqual(list(real_sub.iterdir()), [])

    def test_atomic_write_bytes_enforces_0600_and_rejects_symlink_dst(self) -> None:
        mod = load_script_module()
        dst = self.ws / "secret.env"
        mod.atomic_write_bytes(dst, b"API_KEY=tok\n", mode=0o600, private_parent=True)
        self.assertTrue(dst.is_file())
        # POSIX file mode bits (0o600 / 0o700) are not enforceable on Windows:
        # stat.S_IMODE reports 0o666 there regardless of the requested mode.
        # atomic_write_bytes already applies the Windows ACL-based private path
        # check instead (see _require_private_windows_path).
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(dst.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(self.ws.stat().st_mode), 0o700)

        outside = self.root / "outside_secret.env"
        outside.write_text("ORIGINAL", encoding="utf-8")
        link_dst = self.ws / "linked_secret.env"
        os.symlink(outside, link_dst)
        with self.assertRaises(mod.SafetyRefusalError) as ctx:
            mod.atomic_write_bytes(link_dst, b"OVERWRITE", mode=0o600)
        self.assertEqual(ctx.exception.code, "symlink_escape")
        with self.assertRaises(mod.SafetyRefusalError) as ctx_nr:
            mod.atomic_write_bytes(link_dst, b"OVERWRITE", mode=0o600, no_replace=True)
        self.assertEqual(ctx_nr.exception.code, "symlink_escape")
        self.assertEqual(outside.read_text(encoding="utf-8"), "ORIGINAL")

    def test_malformed_jsonc_and_dotenv_redaction_no_secret_leak(self) -> None:
        mod = load_script_module()
        secret_tok = "sk-live-secret-token-999999"
        raw_env = f"OPENAI_API_KEY={secret_tok}\nAPP_ENV=prod\n"
        redacted, found = mod.parse_dotenv_secrets(raw_env, redact=True)
        self.assertNotIn(secret_tok, redacted)
        self.assertEqual([s["name"] for s in found], ["OPENAI_API_KEY"])
        self.assertEqual(mod.load_jsonc(""), {})
        with self.assertRaises(json.JSONDecodeError):
            mod.load_jsonc("{\n  \"broken\": [1, 2\n}")

    def test_git_path_status_transitions_with_worktree_cache(self) -> None:
        mod = load_script_module()
        repo_dir = self.root / "git_cache_repo"
        repo_dir.mkdir()
        target = repo_dir / "notes.md"
        target.write_text("hello\n", encoding="utf-8")

        self.assertEqual(mod.git_path_status(target), "not-git")

        subprocess.run(["git", "init", "-q", str(repo_dir)], check=True)
        self.assertIsInstance(mod._GIT_WORKTREE_ROOT_CACHE, dict)
        self.assertEqual(mod.git_path_status(target), "untracked-unignored")

        subprocess.run(["git", "-C", str(repo_dir), "add", "notes.md"], check=True)
        self.assertEqual(mod.git_path_status(target), "tracked")

        (repo_dir / ".gitignore").write_text("*.log\n", encoding="utf-8")
        ignored_target = repo_dir / "debug.log"
        ignored_target.write_text("trace\n", encoding="utf-8")
        self.assertEqual(mod.git_path_status(ignored_target), "ignored")


if __name__ == "__main__":
    unittest.main()
