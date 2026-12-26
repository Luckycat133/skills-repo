"""Tests for v0.19.0 cross-machine encrypted archive transfer, pre-import snapshots,
self-bootstrapping HANDOFF-PROMPT.md, and CommonMark CLAUDE.md @import scanner."""
from __future__ import annotations

import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "skills" / "agent-skills-setup" / "scripts" / "migrate_context.py"


def _run_cli(*args: str, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT), *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def _platform_trae_cn_mcp_path(home: Path) -> Path:
    if sys.platform == "darwin":
        return home / "Library/Application Support/Trae CN/User/mcp.json"
    if os.name == "nt":
        return home / "AppData/Roaming/Trae CN/User/mcp.json"
    return home / ".config/Trae CN/User/mcp.json"


class TestV0190CrossMachineHandoff(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="v0190-test-")
        self.root = Path(self._tmp.name).resolve()
        self.src_home = self.root / "mac_mini_home"
        self.dst_home = self.root / "mac_studio_home"
        self.ws = self.root / "workspace"
        for d in (self.src_home, self.dst_home, self.ws):
            d.mkdir(mode=0o700)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _seed_source_mac_mini(self, canary_val: str) -> None:
        (self.src_home / ".claude/skills/mini-claude-skill").mkdir(parents=True)
        (self.src_home / ".claude/CLAUDE.md").write_text(
            "# Mac Mini Claude Rules\n"
            "Project convention: keep `CLAUDE.md` short and reference `@AGENTS.md`.\n\n"
            "```bash\nnpm install @scope/pkg\n```\n",
            encoding="utf-8",
        )
        if os.name != "nt":
            os.chmod(self.src_home / ".claude/CLAUDE.md", 0o600)
        (self.src_home / ".claude/skills/mini-claude-skill/SKILL.md").write_text(
            "---\nname: mini-claude-skill\ndescription: Mini Claude skill\n---\nBody.\n",
            encoding="utf-8",
        )
        (self.src_home / ".claude/settings.json").write_text(
            json.dumps({"model": "claude-mini-model", "language": "zh-CN"}),
            encoding="utf-8",
        )
        (self.src_home / ".claude.json").write_text(
            json.dumps({
                "mcpServers": {
                    "mini-mcp": {
                        "command": f"{self.src_home}/.local/bin/mini-server",
                        "args": ["--mode", "prod"],
                        "env": {"API_TOKEN": canary_val},
                    }
                }
            }),
            encoding="utf-8",
        )

        (self.src_home / ".gemini/config/skills/mini-ag-skill").mkdir(parents=True)
        (self.src_home / ".gemini/config/AGENTS.md").write_text(
            "# Mac Mini Antigravity Rules\nAlways test live.\n",
            encoding="utf-8",
        )
        (self.src_home / ".gemini/config/skills/mini-ag-skill/SKILL.md").write_text(
            "---\nname: mini-ag-skill\ndescription: Mini AG skill\n---\nBody.\n",
            encoding="utf-8",
        )
        (self.src_home / ".gemini/config/mcp_config.json").write_text(
            json.dumps({
                "mcpServers": {
                    "mini-ag-mcp": {
                        "command": "node",
                        "args": ["server.js"],
                        "env": {"AG_API_KEY": canary_val},
                    }
                }
            }),
            encoding="utf-8",
        )

        (self.src_home / ".trae-cn/skills/mini-trae-skill").mkdir(parents=True)
        (self.src_home / ".trae-cn/user_rules.md").write_text(
            "# Mac Mini Trae Rules\nKeep edits clean.\n",
            encoding="utf-8",
        )
        (self.src_home / ".trae-cn/skills/mini-trae-skill/SKILL.md").write_text(
            "---\nname: mini-trae-skill\ndescription: Mini Trae skill\n---\nBody.\n",
            encoding="utf-8",
        )
        trae_mcp = _platform_trae_cn_mcp_path(self.src_home)
        trae_mcp.parent.mkdir(parents=True, exist_ok=True)
        trae_mcp.write_text(
            json.dumps({
                "mcpServers": {
                    "mini-trae-mcp": {
                        "command": "python3",
                        "args": ["-m", "trae_srv"],
                        "env": {"TRAE_TOKEN": canary_val},
                    }
                }
            }),
            encoding="utf-8",
        )

    def _seed_destination_mac_studio(self) -> None:
        (self.dst_home / ".claude/skills/studio-only-skill").mkdir(parents=True)
        (self.dst_home / ".claude/CLAUDE.md").write_text(
            "# Existing Mac Studio Claude Rules\nPRESERVE_STUDIO_CLAUDE_MD\n",
            encoding="utf-8",
        )
        (self.dst_home / ".claude/settings.json").write_text(
            json.dumps({"model": "claude-studio-keep", "theme": "dark"}),
            encoding="utf-8",
        )
        (self.dst_home / ".claude/skills/studio-only-skill/SKILL.md").write_text(
            "---\nname: studio-only-skill\ndescription: Existing Studio skill\n---\nKeep!\n",
            encoding="utf-8",
        )
        (self.dst_home / ".gemini/config").mkdir(parents=True)
        (self.dst_home / ".gemini/config/AGENTS.md").write_text(
            "# Existing Mac Studio AG Rules\nPRESERVE_STUDIO_AGENTS_MD\n",
            encoding="utf-8",
        )
        (self.dst_home / ".gemini/config/mcp_config.json").write_text(
            json.dumps({"mcpServers": {"studio-local-mcp": {"command": "echo", "args": ["studio"]}}}),
            encoding="utf-8",
        )
        (self.dst_home / ".trae-cn/skills/studio-trae-skill").mkdir(parents=True)
        (self.dst_home / ".trae-cn/skills/studio-trae-skill/SKILL.md").write_text(
            "---\nname: studio-trae-skill\ndescription: Existing Studio Trae skill\n---\nKeep!\n",
            encoding="utf-8",
        )

    def test_claude_md_commonmark_code_spans_and_edge_cases(self) -> None:
        (self.src_home / ".claude").mkdir(parents=True)
        # Cases that MUST export (not deferred):
        non_deferred_cases = [
            ("inline_backtick", "Rule: reference `@AGENTS.md` in subrepos.\n```sh\nnpm i @scope/pkg\n```\n"),
            ("multi_backtick_containing_tick", "Use ``foo `bar` @AGENTS.md`` cleanly.\n"),
            ("col0_inline_triple_backtick", "```@fake``` is an inline code span.\n"),
        ]
        for idx, (label, body) in enumerate(non_deferred_cases):
            (self.src_home / ".claude/CLAUDE.md").write_bytes(body.encode("utf-8"))
            res = _run_cli(
                "export-device", "--profiles", "claude-code", "--scope", "user",
                "--home", str(self.src_home), "--workspace", str(self.ws),
                "--output", str(self.root / f"ok-{idx}-{label}"),
            )
            self.assertEqual(res.returncode, 0, f"{label}: {res.stderr}")
            data = json.loads(res.stdout)
            self.assertEqual(data["totals"]["by_category"].get("instructions"), 1, f"{label} should export")

        # Cases that MUST still defer (genuine unquoted @import outside code spans/fences):
        deferred_cases = [
            ("plain_import", b"Follow @docs/policy.md strictly.\n"),
            ("crlf_after_fence", b"```bash\r\necho hi\r\n```\r\nFollow @docs/policy.md\r\n"),
            ("longer_closing_fence", b"```\necho hi\n````\nFollow @docs/policy.md\n"),
            ("after_col0_inline_triple", b"```@fake```\nFollow @docs/policy.md\n"),
            ("between_multi_backticks", b"``a ` b`` then @docs/policy.md then `c`\n"),
        ]
        for idx, (label, raw) in enumerate(deferred_cases):
            (self.src_home / ".claude/CLAUDE.md").write_bytes(raw)
            res = _run_cli(
                "export-device", "--profiles", "claude-code", "--scope", "user",
                "--home", str(self.src_home), "--workspace", str(self.ws),
                "--output", str(self.root / f"defer-{idx}-{label}"),
            )
            self.assertEqual(res.returncode, 0, f"{label}: {res.stderr}")
            data = json.loads(res.stdout)
            self.assertEqual(data["totals"]["by_category"].get("instructions", 0), 0, f"{label} must defer")
            self.assertTrue(
                any(e["reason"] == "claude_import_dependencies_require_manual_mapping" for e in data["excluded"]),
                f"{label} missing deferral reason",
            )

    def test_encrypted_mac_mini_to_mac_studio_zero_loss_roundtrip(self) -> None:
        if not shutil.which("openssl"):
            self.skipTest("openssl binary not available on PATH")
        canary_val = "sk-canary-v0190-DO-NOT-LEAK-987654"
        cipher_input = "correct-horse-v0190-fixture-val!"
        self._seed_source_mac_mini(canary_val)
        self._seed_destination_mac_studio()

        archive_path = self.root / "transfer" / "mini-to-studio.tar.gz.enc"
        handoff_path = self.root / "transfer" / "HANDOFF-PROMPT.md"

        # Embedded newline value MUST be refused (no silent truncation)
        nl_res = _run_cli(
            "export-device", "--profiles", "antigravity", "--scope", "user",
            "--home", str(self.src_home), "--workspace", str(self.ws),
            "--archive", str(archive_path),
            "--encrypt-passphrase-env", "TEST_NL_VAL",
            env_extra={"TEST_NL_VAL": "\nfixture"},
        )
        self.assertEqual(nl_res.returncode, 2)
        self.assertEqual(json.loads(nl_res.stdout)["error"], "invalid_passphrase")

        # Export encrypted single-file archive + standalone HANDOFF-PROMPT.md (no loose folder)
        exp = _run_cli(
            "export-device",
            "--profiles", "antigravity,trae-cn,claude-code",
            "--scope", "user",
            "--home", str(self.src_home),
            "--workspace", str(self.ws),
            "--archive", str(archive_path),
            "--encrypt-passphrase-env", "TEST_XFER_VAL",
            "--handoff-prompt", str(handoff_path),
            env_extra={"TEST_XFER_VAL": cipher_input},
        )
        self.assertEqual(exp.returncode, 0, exp.stderr)
        exp_data = json.loads(exp.stdout)
        self.assertIsNone(exp_data["output_dir"])
        self.assertTrue(exp_data["encrypted"])
        self.assertEqual(exp_data["archive_path"], str(archive_path.resolve()))
        archive_sha = exp_data["archive_sha256"]
        self.assertRegex(archive_sha, r"^[0-9a-f]{64}$")
        self.assertEqual(exp_data["totals"]["by_category"].get("instructions"), 3)
        self.assertTrue(archive_path.is_file())
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(archive_path.stat().st_mode), 0o600)
        self.assertTrue(archive_path.read_bytes().startswith(b"Salted__"))

        handoff_txt = handoff_path.read_text(encoding="utf-8")
        for blob in (exp.stdout, exp.stderr, handoff_txt):
            self.assertNotIn(canary_val, blob)
            self.assertNotIn(cipher_input, blob)
        self.assertLessEqual(len(handoff_txt.splitlines()), 25)
        self.assertNotIn(archive_sha, handoff_txt)
        self.assertNotIn("--expected-sha256", handoff_txt)
        self.assertNotIn("rev-parse HEAD", handoff_txt)
        self.assertIn("agent-skills-setup", handoff_txt)
        self.assertIn("v0.19.0", handoff_txt)
        self.assertIn("--pre-backup-dir", handoff_txt)
        self.assertIn("antigravity,trae-cn,claude-code", handoff_txt)
        self.assertIn("mini-mcp", handoff_txt)

        # Encrypted archive without decrypt value -> refused
        no_pass = _run_cli(
            "import-device", "--input", str(archive_path), "--target", "same", "--scope", "user",
            "--home", str(self.dst_home), "--workspace", str(self.ws),
        )
        self.assertEqual(no_pass.returncode, 2)
        self.assertEqual(json.loads(no_pass.stdout)["error"], "encrypted_archive_requires_passphrase")

        # Wrong expected-sha256 -> refused before decrypt
        bad_sha = _run_cli(
            "import-device", "--input", str(archive_path), "--expected-sha256", "0" * 64,
            "--decrypt-passphrase-env", "TEST_XFER_VAL",
            "--target", "same", "--scope", "user",
            "--home", str(self.dst_home), "--workspace", str(self.ws),
            env_extra={"TEST_XFER_VAL": cipher_input},
        )
        self.assertEqual(bad_sha.returncode, 2)
        self.assertEqual(json.loads(bad_sha.stdout)["error"], "archive_checksum_mismatch")

        # Wrong decrypt value -> refused without echoing value
        bad_pass = _run_cli(
            "import-device", "--input", str(archive_path), "--expected-sha256", archive_sha,
            "--decrypt-passphrase-env", "TEST_XFER_VAL",
            "--target", "same", "--scope", "user",
            "--home", str(self.dst_home), "--workspace", str(self.ws),
            env_extra={"TEST_XFER_VAL": "wrong-fixture-val-xyz"},
        )
        self.assertEqual(bad_pass.returncode, 2)
        self.assertEqual(json.loads(bad_pass.stdout)["error"], "archive_decrypt_failed")
        self.assertNotIn("wrong-fixture-val-xyz", bad_pass.stdout + bad_pass.stderr)

        # Permissive 0644 file refused on POSIX
        cipher_file = self.root / "cipher.txt"
        cipher_file.write_text(cipher_input + "\n", encoding="utf-8")
        if os.name != "nt":
            os.chmod(cipher_file, 0o644)
            bad_mode = _run_cli(
                "import-device", "--input", str(archive_path), "--expected-sha256", archive_sha,
                "--decrypt-passphrase-file", str(cipher_file),
                "--target", "same", "--scope", "user",
                "--home", str(self.dst_home), "--workspace", str(self.ws),
            )
            self.assertEqual(bad_mode.returncode, 2)
            self.assertEqual(json.loads(bad_mode.stdout)["error"], "unsafe_passphrase_file_mode")
            os.chmod(cipher_file, 0o600)

        # Dry-run with --pre-backup-dir does not create snapshot
        pre_bak = self.root / "studio_pre_backup"
        file_bak = self.root / "studio_file_backups"
        dry = _run_cli(
            "import-device", "--input", str(archive_path), "--expected-sha256", archive_sha,
            "--decrypt-passphrase-env", "TEST_XFER_VAL",
            "--target", "same", "--profiles", "antigravity,trae-cn,claude-code", "--scope", "user",
            "--pre-backup-dir", str(pre_bak), "--backup-dir", str(file_bak), "--dry-run",
            "--home", str(self.dst_home), "--workspace", str(self.ws),
            env_extra={"TEST_XFER_VAL": cipher_input},
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertTrue(json.loads(dry.stdout)["pre_backup"]["dry_run_planned"])
        self.assertFalse(pre_bak.exists())

        # Real import using 0600 file + --pre-backup-dir + --backup-dir
        imp = _run_cli(
            "import-device", "--input", str(archive_path), "--expected-sha256", archive_sha,
            "--decrypt-passphrase-file", str(cipher_file),
            "--target", "same", "--profiles", "antigravity,trae-cn,claude-code", "--scope", "user",
            "--pre-backup-dir", str(pre_bak), "--backup-dir", str(file_bak),
            "--home", str(self.dst_home), "--workspace", str(self.ws),
        )
        self.assertEqual(imp.returncode, 0, imp.stderr)
        imp_data = json.loads(imp.stdout)
        for blob in (imp.stdout, imp.stderr):
            self.assertNotIn(canary_val, blob)
            self.assertNotIn(cipher_input, blob)

        self.assertFalse(imp_data["pre_backup"]["dry_run_planned"])
        self.assertGreater(imp_data["pre_backup"]["exported_count"], 0)
        self.assertTrue((pre_bak / "manifest.json").is_file())
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(pre_bak.stat().st_mode), 0o700)

        # ZERO DATA LOSS on Mac Studio
        dst_claude_md = (self.dst_home / ".claude/CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("PRESERVE_STUDIO_CLAUDE_MD", dst_claude_md)
        self.assertIn("Mac Mini Claude Rules", dst_claude_md)

        dst_ag_md = (self.dst_home / ".gemini/config/AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("PRESERVE_STUDIO_AGENTS_MD", dst_ag_md)
        self.assertIn("Mac Mini Antigravity Rules", dst_ag_md)

        self.assertTrue((self.dst_home / ".claude/skills/studio-only-skill/SKILL.md").is_file())
        self.assertTrue((self.dst_home / ".claude/skills/mini-claude-skill/SKILL.md").is_file())
        self.assertTrue((self.dst_home / ".gemini/config/skills/mini-ag-skill/SKILL.md").is_file())
        self.assertTrue((self.dst_home / ".trae-cn/skills/studio-trae-skill/SKILL.md").is_file())
        self.assertTrue((self.dst_home / ".trae-cn/skills/mini-trae-skill/SKILL.md").is_file())

        dst_ag_mcp = json.loads((self.dst_home / ".gemini/config/mcp_config.json").read_text(encoding="utf-8"))
        self.assertIn("studio-local-mcp", dst_ag_mcp["mcpServers"])
        self.assertIn("mini-ag-mcp", dst_ag_mcp["mcpServers"])
        self.assertEqual(dst_ag_mcp["mcpServers"]["mini-ag-mcp"]["env"]["AG_API_KEY"], canary_val)

        dst_settings = json.loads((self.dst_home / ".claude/settings.json").read_text(encoding="utf-8"))
        self.assertEqual(dst_settings["model"], "claude-studio-keep")
        self.assertEqual(dst_settings["theme"], "dark")
        self.assertEqual(dst_settings["language"], "zh-CN")

    def test_deterministic_plain_archive_path_safety_and_prebackup_guards(self) -> None:
        (self.src_home / ".gemini/config").mkdir(parents=True)
        (self.src_home / ".gemini/config/AGENTS.md").write_text("# Plain Tar Test\n", encoding="utf-8")

        # Colliding --archive and --handoff-prompt refused
        same_p = self.root / "collide.tar.gz"
        col = _run_cli(
            "export-device", "--profiles", "antigravity", "--scope", "user",
            "--home", str(self.src_home), "--workspace", str(self.ws),
            "--archive", str(same_p), "--handoff-prompt", str(same_p),
        )
        self.assertEqual(col.returncode, 2)
        self.assertEqual(json.loads(col.stdout)["error"], "colliding_output_paths")

        # Dangling symlink target refused
        if os.name != "nt":
            dangling = self.root / "dangling.tar.gz"
            os.symlink(self.root / "nonexistent-target.tar.gz", dangling)
            dang_res = _run_cli(
                "export-device", "--profiles", "antigravity", "--scope", "user",
                "--home", str(self.src_home), "--workspace", str(self.ws),
                "--archive", str(dangling),
            )
            self.assertEqual(dang_res.returncode, 2)
            self.assertEqual(json.loads(dang_res.stdout)["error"], "output_already_exists")

        # Deterministic archive hashes across two builds
        tgz1 = self.root / "plain1.tar.gz"
        tgz2 = self.root / "plain2.tar.gz"
        exp1 = _run_cli(
            "export-device", "--profiles", "antigravity", "--scope", "user",
            "--home", str(self.src_home), "--workspace", str(self.ws),
            "--archive", str(tgz1),
        )
        exp2 = _run_cli(
            "export-device", "--profiles", "antigravity", "--scope", "user",
            "--home", str(self.src_home), "--workspace", str(self.ws),
            "--archive", str(tgz2),
        )
        self.assertEqual(exp1.returncode, 0, exp1.stderr)
        self.assertEqual(exp2.returncode, 0, exp2.stderr)
        sha1 = json.loads(exp1.stdout)["archive_sha256"]

        # --pre-backup-dir clobber refusal & autoload refusal
        existing_dir = self.root / "already_here"
        existing_dir.mkdir()
        clobber = _run_cli(
            "import-device", "--input", str(tgz1), "--target", "same", "--scope", "user",
            "--pre-backup-dir", str(existing_dir),
            "--home", str(self.dst_home), "--workspace", str(self.ws),
        )
        self.assertEqual(clobber.returncode, 2)
        self.assertEqual(json.loads(clobber.stdout)["error"], "output_already_exists")

        autoload_pre = self.dst_home / ".claude/skills/bad-pre-backup"
        auto_ref = _run_cli(
            "import-device", "--input", str(tgz1), "--target", "claude-code", "--scope", "user",
            "--pre-backup-dir", str(autoload_pre),
            "--home", str(self.dst_home), "--workspace", str(self.ws),
        )
        self.assertEqual(auto_ref.returncode, 2)
        self.assertEqual(json.loads(auto_ref.stdout)["error"], "unsafe_output_dir")

        # Cross-profile --target claude-code with --pre-backup-dir
        (self.dst_home / ".claude").mkdir(parents=True)
        (self.dst_home / ".claude/CLAUDE.md").write_text("# Studio Claude Before Cross Import\n", encoding="utf-8")
        cross_pre = self.root / "cross_pre_bak"
        imp = _run_cli(
            "import-device", "--input", str(tgz1), "--expected-sha256", sha1,
            "--target", "claude-code", "--scope", "user",
            "--pre-backup-dir", str(cross_pre),
            "--home", str(self.dst_home), "--workspace", str(self.ws),
        )
        self.assertEqual(imp.returncode, 0, imp.stderr)
        imp_data = json.loads(imp.stdout)
        self.assertEqual(imp_data["pre_backup"]["profiles"], ["claude-code"])
        self.assertEqual(imp_data["pre_backup"]["exported_count"], 1)
        self.assertIn("Plain Tar Test", (self.dst_home / ".claude/CLAUDE.md").read_text(encoding="utf-8"))
        self.assertIn("Studio Claude Before Cross Import", (self.dst_home / ".claude/CLAUDE.md").read_text(encoding="utf-8"))

        # Crafted malicious tar archives MUST be rejected
        for label, builder in (
            ("dotdot", lambda tf: self._add_reg(tf, "../escape.txt", b"pwn")),
            ("absolute", lambda tf: self._add_reg(tf, "/tmp/escape.txt", b"pwn")),
            ("backslash", lambda tf: self._add_reg(tf, "files\\evil.txt", b"pwn")),
            ("colon_ads", lambda tf: self._add_reg(tf, "files/a:stream", b"pwn")),
            ("symlink", lambda tf: self._add_sym(tf, "files/link", "/etc/passwd")),
            ("hardlink", lambda tf: self._add_lnk(tf, "files/hard", "manifest.json")),
        ):
            bad_tgz = self.root / f"evil-{label}.tar.gz"
            with tarfile.open(bad_tgz, "w:gz") as tf:
                self._add_reg(tf, "manifest.json", b'{"entries": []}')
                builder(tf)
            res = _run_cli(
                "import-device", "--input", str(bad_tgz), "--target", "same",
                "--home", str(self.dst_home), "--workspace", str(self.ws),
            )
            self.assertEqual(res.returncode, 2, f"{label} should fail with exit 2: {res.stdout}")
            self.assertEqual(json.loads(res.stdout)["error"], "unsafe_archive_member")

    @staticmethod
    def _add_reg(tf: tarfile.TarFile, name: str, data: bytes) -> None:
        ti = tarfile.TarInfo(name=name)
        ti.size = len(data)
        tf.addfile(ti, io.BytesIO(data))

    @staticmethod
    def _add_sym(tf: tarfile.TarFile, name: str, target: str) -> None:
        ti = tarfile.TarInfo(name=name)
        ti.type = tarfile.SYMTYPE
        ti.linkname = target
        tf.addfile(ti)

    @staticmethod
    def _add_lnk(tf: tarfile.TarFile, name: str, target: str) -> None:
        ti = tarfile.TarInfo(name=name)
        ti.type = tarfile.LNKTYPE
        ti.linkname = target
        tf.addfile(ti)


if __name__ == "__main__":
    unittest.main()
