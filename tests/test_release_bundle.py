"""Unit tests for scripts/build_release_bundle.py deterministic 3-asset Gate C bundler."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_release_bundle.py"
SKILL = ROOT / "skills" / "agent-skills-setup"

_spec = importlib.util.spec_from_file_location("build_release_bundle", SCRIPT)
assert _spec is not None and _spec.loader is not None
bundler = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bundler)


def _copy_fixture_repo(dest: Path) -> Path:
    shutil.copytree(
        SKILL,
        dest / "skills" / "agent-skills-setup",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    shutil.copyfile(ROOT / "llms.txt", dest / "llms.txt")
    shutil.copyfile(ROOT / "CHANGELOG.md", dest / "CHANGELOG.md")
    return dest


class ReleaseBundleTests(unittest.TestCase):
    def test_cli_builds_reproducible_three_asset_release_bundle(self) -> None:
        version = bundler.detect_skill_version(ROOT)
        tag = f"v{version}"
        commit = "c9e6bfd93f58baf9275afd354c3fe6d2ec482476"
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "release-assets"
            proc = subprocess.run(
                [
                    sys.executable, "-B", str(SCRIPT),
                    "--output-dir", str(out_dir),
                    "--version", version,
                    "--tag", tag,
                    "--commit", commit,
                    "--stamp", "2026-12-19",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["ok"])
            self.assertTrue(payload["reproducible_double_build"])
            self.assertEqual(payload["version"], version)
            self.assertEqual(payload["tag"], tag)
            self.assertEqual(payload["commit"], commit)
            self.assertEqual(payload["stamp"], "2026-12-19")

            install_name = f"agent-skills-setup-{version}.zip"
            bundle_name = f"skills-repo-{tag}-bundle.zip"
            self.assertEqual(set(payload["assets"]), {install_name, bundle_name, "SHA256SUMS"})
            self.assertEqual(
                {p.name for p in out_dir.iterdir()},
                {install_name, bundle_name, "SHA256SUMS"},
            )

            # Verify standalone package_skill output matches installable asset byte-for-byte
            direct_zip = Path(tmp) / "direct.zip"
            direct_sha = bundler.package_skill.build(direct_zip, skill=SKILL)
            self.assertEqual(payload["assets"][install_name]["sha256"], direct_sha)

            # Verify SOURCE.txt and outer SHA256SUMS contents
            with zipfile.ZipFile(out_dir / bundle_name) as z:
                source_txt = z.read("SOURCE.txt").decode("utf-8")
                self.assertEqual(
                    source_txt,
                    f"Repository: Luckycat133/skills-repo\nTag: {tag}\nCommit: {commit}\n",
                )
                self.assertIn("llms.txt", z.namelist())
                self.assertIn("SHA256SUMS", z.namelist())

            sums_lines = (out_dir / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(sums_lines), 2)
            for asset_name in (install_name, bundle_name):
                digest = hashlib.sha256((out_dir / asset_name).read_bytes()).hexdigest()
                self.assertIn(f"{digest}  {asset_name}", sums_lines)

    def test_refuses_nonempty_file_and_inside_skill_output_dirs(self) -> None:
        commit = "c9e6bfd93f58baf9275afd354c3fe6d2ec482476"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = _copy_fixture_repo(root / "repo")

            nonempty = root / "nonempty"
            nonempty.mkdir()
            (nonempty / "keep.txt").write_text("existing\n", encoding="utf-8", newline="\n")
            with self.assertRaisesRegex(ValueError, "non-empty output directory"):
                bundler.build_release(nonempty, source_root=fixture, commit=commit, stamp=(2026, 12, 19, 0, 0, 0))
            self.assertEqual([p.name for p in nonempty.iterdir()], ["keep.txt"])

            existing_file = root / "not-a-dir.txt"
            existing_file.write_text("x\n", encoding="utf-8", newline="\n")
            with self.assertRaisesRegex(ValueError, "not a directory"):
                bundler.build_release(existing_file, source_root=fixture, commit=commit, stamp=(2026, 12, 19, 0, 0, 0))

            inside_skill = fixture / "skills" / "agent-skills-setup" / "release-out"
            with self.assertRaisesRegex(ValueError, "outside the Skill source"):
                bundler.build_release(inside_skill, source_root=fixture, commit=commit, stamp=(2026, 12, 19, 0, 0, 0))
            self.assertFalse(inside_skill.exists())

    def test_refuses_version_mismatch_in_changelog_or_llms(self) -> None:
        commit = "c9e6bfd93f58baf9275afd354c3fe6d2ec482476"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture_cl = _copy_fixture_repo(root / "repo_cl")
            (fixture_cl / "CHANGELOG.md").write_text("# Changelog\n\n## [0.1.0]\n", encoding="utf-8", newline="\n")
            out_cl = root / "out_cl"
            with self.assertRaisesRegex(ValueError, "CHANGELOG.md does not contain"):
                bundler.build_release(out_cl, source_root=fixture_cl, commit=commit, stamp=(2026, 12, 19, 0, 0, 0))
            self.assertFalse(out_cl.exists())

            fixture_llms = _copy_fixture_repo(root / "repo_llms")
            (fixture_llms / "llms.txt").write_text("Source version: 0.0.1.\n", encoding="utf-8", newline="\n")
            out_llms = root / "out_llms"
            with self.assertRaisesRegex(ValueError, "llms.txt Source version"):
                bundler.build_release(out_llms, source_root=fixture_llms, commit=commit, stamp=(2026, 12, 19, 0, 0, 0))
            self.assertFalse(out_llms.exists())

    def test_refuses_credential_like_material_without_echoing_secret(self) -> None:
        commit = "c9e6bfd93f58baf9275afd354c3fe6d2ec482476"
        canary = "sk-ant-api03-TESTCANARYSECRETVALUE1234567890"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = _copy_fixture_repo(root / "repo_sec")
            (fixture / "skills/agent-skills-setup/references/canary-note.md").write_text(
                f"# Note\nDo not ship {canary}\n", encoding="utf-8", newline="\n",
            )
            out_dir = root / "out_sec"
            with self.assertRaisesRegex(ValueError, "credential-like material") as ctx:
                bundler.build_release(out_dir, source_root=fixture, commit=commit, stamp=(2026, 12, 19, 0, 0, 0))
            self.assertNotIn(canary, str(ctx.exception))
            self.assertFalse(out_dir.exists())

    def test_parse_stamp_validates_format_and_zip_year_floor(self) -> None:
        self.assertEqual(bundler.parse_stamp("2026-12-19"), (2026, 12, 19, 0, 0, 0))
        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
            bundler.parse_stamp("2026/12/19")
        with self.assertRaisesRegex(ValueError, "year >= 1980"):
            bundler.parse_stamp("1979-12-31")


if __name__ == "__main__":
    unittest.main()
