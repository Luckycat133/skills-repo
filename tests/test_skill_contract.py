"""Structural and fixture checks only; these do NOT simulate a real agent/IDE."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock
from urllib.parse import unquote
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "agent-skills-setup"
DEV = ROOT / "dev" / "skills" / "maintain-agent-skills-setup"
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")

spec = importlib.util.spec_from_file_location("package_skill", ROOT / "scripts/package_skill.py")
assert spec is not None and spec.loader is not None
package = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package)


def heading_slugs(path: Path) -> set[str]:
    slugs: set[str] = set()
    in_fence = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or not line.startswith("#"):
            continue
        title = line.lstrip("#").strip().lower()
        slug = re.sub(r"[^a-z0-9 -]", "", title)
        slug = re.sub(r"\s+", "-", slug).strip("-")
        slugs.add(slug)
    return slugs


def _copy_clean_skill(dst: Path) -> None:
    shutil.copytree(SKILL, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))


class SkillContract(unittest.TestCase):
    def test_package_allowlist_and_authorized_script_only(self) -> None:
        files = package.package_files()
        rels = {p.relative_to(SKILL).as_posix() for p in files}
        self.assertTrue(set(package.REQUIRED_ROOT_FILES).issubset(rels))
        top_products = [r for r in rels if re.fullmatch(r"references/products/[^/]+\.md", r)]
        self.assertEqual(len(top_products), 91)
        py_files = sorted(r for r in rels if r.endswith(".py"))
        self.assertEqual(py_files, sorted(["scripts/migrate_context.py", *package.SIBLING_SCRIPT_REL_PATHS]))
        helper_text = (SKILL / "scripts/migrate_context.py").read_text(encoding="utf-8")
        self.assertIn("# /// script", helper_text)
        self.assertIn('requires-python = ">=3.11"', helper_text)
        self.assertIn("dependencies = []", helper_text)
        for retired in ("acb_bundle", "ed25519", "import sqlite3"):
            self.assertNotIn(retired, helper_text.lower())

    def test_small_entrypoints(self) -> None:
        for directory in (SKILL, DEV):
            text = (directory / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\n"))
            frontmatter = text.split("---", 2)[1]
            self.assertIn(f"name: {directory.name}", frontmatter)
            self.assertIn("description:", frontmatter)
            self.assertLess(len(text.splitlines()), 140)
            self.assertNotIn("allowed-tools:", frontmatter)

    def test_all_local_package_links_and_anchors_resolve(self) -> None:
        for base in (SKILL, DEV):
            for path in sorted(base.rglob("*.md")):
                in_fence = False
                for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                    if line.startswith("```"):
                        in_fence = not in_fence
                        continue
                    if in_fence:
                        continue
                    for raw_link in LINK_RE.findall(line):
                        link = raw_link.split()[0]
                        if "://" in link or link.startswith("mailto:"):
                            continue
                        self.assertFalse(link.startswith("/"), (path, lineno, link))
                        rel_part, _, fragment = link.partition("#")
                        target = (path.parent / unquote(rel_part)).resolve() if rel_part else path.resolve()
                        self.assertTrue(target.is_relative_to(base.resolve()), (path, lineno, link))
                        self.assertTrue(target.is_file(), (path, lineno, link))
                        if fragment and target.suffix == ".md":
                            self.assertIn(fragment.lower(), heading_slugs(target), (path, lineno, link))

    def test_references_are_directly_discoverable(self) -> None:
        entry = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        for path in (SKILL / "references").glob("*.md"):
            self.assertIn("references/" + path.name, entry)

    def test_workflow_keeps_non_engine_categories_and_zero_leak_rules(self) -> None:
        entry = (SKILL / "SKILL.md").read_text(encoding="utf-8").lower()
        for word in ("prompts", "commands", "agents", "hooks", "memory", "migrate_context.py", "--dry-run", "full copy", "agent_handoff"):
            self.assertIn(word, entry)
        self.assertIn("user-authored memory", entry)

    def test_agent_usage_contract_stays_documented(self) -> None:
        entry = (SKILL / "SKILL.md").read_text(encoding="utf-8").lower()
        self.assertIn("verify the latest stable release", entry)
        self.assertIn("pinned", entry)
        self.assertIn("--help", entry)
        self.assertIn("unverified checkout", entry)
        self.assertIn("stop without opening or migrating secrets", entry)
        self.assertNotIn("`git pull`", entry)
        self.assertIn("never open the secret", entry)
        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8").lower()
        self.assertIn("keep the migration script current", agents)
        self.assertIn("must not read `.env` files", agents)

    def test_source_version_matches_cli_and_indexes(self) -> None:
        frontmatter = (SKILL / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[1]
        version, = re.findall(r'^  version: "(0\.\d+\.\d+)"$', frontmatter, re.MULTILINE)
        helper = (SKILL / "scripts/migrate_context.py").read_text(encoding="utf-8")
        self.assertIn(f'SCHEMA_VERSION = "{version}"\n', helper)
        self.assertIn(f"Source version: {version}.", (ROOT / "llms.txt").read_text(encoding="utf-8"))
        self.assertIn(f"**Source version**: {version} ", (ROOT / "llms-full.txt").read_text(encoding="utf-8"))
        self.assertIn(f"## [{version}]", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
        for doc_rel in (
            "docs/validation-status.md",
            "docs/release-checklist.md",
            "README.md",
            "README.zh-CN.md",
            "README.ja-JP.md",
            "README.es.md",
        ):
            self.assertIn(
                version,
                (ROOT / doc_rel).read_text(encoding="utf-8"),
                f"{doc_rel} does not reference current candidate version {version}",
            )

    def test_pinned_install_release_tag_and_sha_match_across_readmes_and_llms(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        tag_matches = re.findall(r"--branch (v0\.\d+\.\d+)\b", readme)
        sha_matches = re.findall(r'rev-parse HEAD\)" = "([0-9a-f]{40})"', readme)
        self.assertEqual(len(tag_matches), 1, f"Expected one pinned release tag in README.md: {tag_matches}")
        self.assertEqual(len(sha_matches), 1, f"Expected one pinned release SHA in README.md: {sha_matches}")
        pinned_tag, pinned_sha = tag_matches[0], sha_matches[0]

        for doc_rel in ("README.zh-CN.md", "README.ja-JP.md", "README.es.md", "llms-full.txt"):
            text = (ROOT / doc_rel).read_text(encoding="utf-8")
            self.assertEqual(
                re.findall(r"--branch (v0\.\d+\.\d+)\b", text), [pinned_tag],
                f"{doc_rel} pinned tag drifts from README.md ({pinned_tag})",
            )
            self.assertEqual(
                re.findall(r'rev-parse HEAD\)" = "([0-9a-f]{40})"', text), [pinned_sha],
                f"{doc_rel} pinned SHA drifts from README.md ({pinned_sha})",
            )

        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn(pinned_tag, llms)
        self.assertIn(pinned_sha, llms)

        promo_dir = ROOT / "docs" / "promotion" / pinned_tag
        if promo_dir.is_dir():
            placeholders = ("<RELEASE_SHA>", "<SKILL_ZIP_SHA256>", "<BUNDLE_ZIP_SHA256>", "<ARCHIVE_SHA256>", "<RELEASE_URL>", "<PLACEHOLDER>")
            for promo_file in sorted(promo_dir.glob("*.md")):
                text = promo_file.read_text(encoding="utf-8")
                if "DRAFT — DO NOT PUBLISH" in text:
                    continue
                for token in placeholders:
                    self.assertNotIn(token, text, f"Unfilled placeholder {token} in {promo_file.relative_to(ROOT)}")

    def test_publication_excludes_development_and_preserves_script_exec_bit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "skill.zip"
            digest = package.build(out)
            self.assertEqual(len(digest), 64)
            expected = {"agent-skills-setup/" + p.relative_to(SKILL).as_posix() for p in package.package_files()}
            with zipfile.ZipFile(out) as z:
                self.assertEqual(set(z.namelist()), expected)
                self.assertFalse(any("dev/" in p or "evals/" in p or "/docs/" in p or "__pycache__" in p or p.endswith(".pyc") for p in z.namelist()))
                self.assertTrue(all(member.create_system == 3 for member in z.infolist()))
                script_info = z.getinfo("agent-skills-setup/scripts/migrate_context.py")
                doc_info = z.getinfo("agent-skills-setup/SKILL.md")
                self.assertEqual((script_info.external_attr >> 16) & 0o777, 0o755)
                self.assertEqual((doc_info.external_attr >> 16) & 0o777, 0o644)

    def test_package_cli_rejects_source_changes_during_build(self) -> None:
        for change in ("edited", "added"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp:
                fixture = Path(tmp) / "skill"
                _copy_clean_skill(fixture)
                out = Path(tmp) / "skill.zip"
                target = fixture / "LICENSE"
                default_build = package.build
                copy = shutil.copyfileobj
                changed = False

                def mutate_after_copy(source, entry):
                    nonlocal changed
                    copy(source, entry)
                    if Path(source.name) == target and not changed:
                        changed = True
                        if change == "edited":
                            target.write_bytes(target.read_bytes() + b"\n")
                        else:
                            (fixture / "references" / "new-note.md").write_text("Note", encoding="utf-8")

                def build_fixture(output):
                    return default_build(output, fixture)

                with mock.patch.object(package, "build", side_effect=build_fixture), \
                        mock.patch.object(package.shutil, "copyfileobj", side_effect=mutate_after_copy), \
                        mock.patch.object(sys, "argv", ["package_skill.py", "--output", str(out)]):
                    with self.assertRaises(SystemExit) as stopped:
                        package.main()
                self.assertTrue(changed)
                self.assertEqual(stopped.exception.code, 1)
                self.assertFalse(out.exists())

    def test_opened_source_stamp_handles_windows_crt_fstat_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "sample.md"
            sample.write_bytes(b"hello world\n")
            real_stat = sample.stat()
            expected_stamp = package._source_stamp(real_stat)

            # Simulate Windows CRT _fstat64: st_ino=0, drive-index st_dev, truncated timestamps.
            fake_crt_ok = os.stat_result((
                real_stat.st_mode, 0, 2, 1, 0, 0, real_stat.st_size, 0, 0, 0,
            ))
            fake_crt_mutated_size = os.stat_result((
                real_stat.st_mode, 0, 2, 1, 0, 0, real_stat.st_size + 5, 0, 0, 0,
            ))

            with mock.patch.object(package.os, "name", "nt"):
                with mock.patch.object(package.os, "fstat", return_value=fake_crt_ok):
                    self.assertEqual(package._opened_source_stamp(sample, 0), expected_stamp)
                with mock.patch.object(package.os, "fstat", return_value=fake_crt_mutated_size):
                    self.assertNotEqual(package._opened_source_stamp(sample, 0), expected_stamp)
                sample.write_bytes(b"hello world!\n")
                os.utime(sample, ns=(real_stat.st_atime_ns, real_stat.st_mtime_ns + 2_000_000_000))
                with mock.patch.object(package.os, "fstat", return_value=fake_crt_ok):
                    self.assertNotEqual(package._opened_source_stamp(sample, 0), expected_stamp)

    def test_package_paths_reject_aliases_even_on_case_sensitive_hosts(self) -> None:
        for paths in (
            ["references/Setup Notes.md", "references/setup notes.md"],
            ["references/café.md", "references/CAFE\u0301.md"],
            ["references/Client/setup.md", "references/client/guide.md"],
        ):
            with self.subTest(paths=paths), self.assertRaisesRegex(
                ValueError, "portable package path collision:"
            ):
                package._verify_portable_paths(paths)
        package._verify_portable_paths([
            "references/Client/setup.md", "references/Client/guide.md",
            "assets/setup.md", "references/café.md", "references/cafè.md",
        ])

    def test_packaging_cli_stops_before_writing_a_colliding_reference_archive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "fixture"
            skill = fixture / "skills/agent-skills-setup"
            _copy_clean_skill(skill)
            entry = fixture / "scripts/package_skill.py"
            entry.parent.mkdir()
            shutil.copyfile(ROOT / "scripts/package_skill.py", entry)
            first = skill / "references/Setup Notes.md"
            second = skill / "references/setup notes.md"
            first.write_text("first reference\n", encoding="utf-8")
            try:
                with second.open("x", encoding="utf-8") as handle:
                    handle.write("different reference\n")
            except FileExistsError:
                self.skipTest("fixture filesystem already prevents case aliases")
            output = Path(tmp) / "skill.zip"
            result = subprocess.run(
                [sys.executable, "-B", str(entry), "--output", str(output)],
                cwd=fixture, capture_output=True, text=True, encoding="utf-8", timeout=15,
            )
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("portable package path collision:", result.stderr)
            self.assertFalse(output.exists())
            self.assertEqual(first.read_bytes(), b"first reference\n")
            self.assertEqual(second.read_bytes(), b"different reference\n")

    def test_packaging_cli_rejects_nonportable_directory_suffixes(self) -> None:
        for suffix in (" ", "."):
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as tmp:
                fixture = Path(tmp) / "fixture"
                skill = fixture / "skills/agent-skills-setup"
                _copy_clean_skill(skill)
                entry = fixture / "scripts/package_skill.py"
                entry.parent.mkdir()
                shutil.copyfile(ROOT / "scripts/package_skill.py", entry)
                parent = skill / "references" / ("Client notes" + suffix)
                try:
                    parent.mkdir()
                except OSError:
                    self.skipTest("fixture filesystem rejects trailing dots or spaces")
                if parent.name not in {path.name for path in parent.parent.iterdir()}:
                    self.skipTest("fixture filesystem normalizes trailing dots or spaces")
                reference = parent / "guide.md"
                reference.write_bytes(b"original reference\n")
                output = Path(tmp) / "skill.zip"
                result = subprocess.run(
                    [sys.executable, "-B", str(entry), "--output", str(output)],
                    cwd=fixture, capture_output=True, text=True, encoding="utf-8", timeout=15,
                )
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("trailing dot or space", result.stderr)
                self.assertFalse(output.exists())
                self.assertEqual(reference.read_bytes(), b"original reference\n")

    def test_packaging_cli_rejects_reserved_windows_device_components(self) -> None:
        for relative in ("references/aux.md", "assets/Com1.notes/readme.md",
                         "references/Clients/LPT².md"):
            with self.subTest(relative=relative), tempfile.TemporaryDirectory() as tmp:
                fixture = Path(tmp) / "fixture"
                skill = fixture / "skills/agent-skills-setup"
                _copy_clean_skill(skill)
                entry = fixture / "scripts/package_skill.py"
                entry.parent.mkdir()
                shutil.copyfile(ROOT / "scripts/package_skill.py", entry)
                reference = skill / relative
                if os.name == "nt":
                    self.skipTest("Windows reserves these names on the fixture filesystem")
                reference.parent.mkdir(parents=True, exist_ok=True)
                reference.write_bytes(b"notes\n")
                output = Path(tmp) / "skill.zip"
                result = subprocess.run(
                    [sys.executable, "-B", str(entry), "--output", str(output)],
                    cwd=fixture, capture_output=True, text=True, encoding="utf-8", timeout=15,
                )
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("reserved Windows device name", result.stderr)
                self.assertFalse(output.exists())
                self.assertEqual(reference.read_bytes(), b"notes\n")

    @unittest.skipIf(os.name == "nt", "fixture filesystem prohibits these characters")
    def test_packaging_cli_rejects_windows_forbidden_characters(self) -> None:
        for relative in ("references/Which client?.md", "assets/Client: Notes/setup.md",
                         r"references/Greeting\Notes.md", "references/Line\nBreak.md"):
            with self.subTest(relative=relative), tempfile.TemporaryDirectory() as tmp:
                fixture = Path(tmp) / "fixture"
                skill = fixture / "skills/agent-skills-setup"
                _copy_clean_skill(skill)
                entry = fixture / "scripts/package_skill.py"
                entry.parent.mkdir()
                shutil.copyfile(ROOT / "scripts/package_skill.py", entry)
                reference = skill / relative
                reference.parent.mkdir(parents=True, exist_ok=True)
                reference.write_bytes(b"original reference\n")
                output = Path(tmp) / "skill.zip"
                result = subprocess.run(
                    [sys.executable, "-B", str(entry), "--output", str(output)],
                    cwd=fixture, capture_output=True, text=True, encoding="utf-8", timeout=15,
                )
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("forbidden Windows character", result.stderr)
                self.assertFalse(output.exists())
                self.assertEqual(reference.read_bytes(), b"original reference\n")

    def test_package_cli_does_not_publish_an_incomplete_archive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "fixture"
            skill = fixture / "skills/agent-skills-setup"
            _copy_clean_skill(skill)
            entry = fixture / "scripts/package_skill.py"
            entry.parent.mkdir()
            shutil.copyfile(ROOT / "scripts/package_skill.py", entry)
            hidden = skill / "references" / "unreadable"
            hidden.mkdir()
            (hidden / "guide.md").write_text("Still part of the skill", encoding="utf-8")
            output = Path(tmp) / "candidate.zip"
            try:
                hidden.chmod(0)
                try:
                    list(hidden.iterdir())
                except PermissionError:
                    pass
                else:
                    self.skipTest("current account/filesystem can still read chmod 000 directories")
                result = subprocess.run(
                    [sys.executable, "-B", str(entry), "--output", str(output)],
                    cwd=fixture, capture_output=True, text=True, encoding="utf-8", timeout=15,
                )
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(str(hidden), result.stderr)
                self.assertFalse(output.exists())
            finally:
                hidden.chmod(0o700)

    def test_packaging_refuses_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "existing.zip"
            out.write_bytes(b"preserve me")
            with self.assertRaises(ValueError):
                package.build(out)
            self.assertEqual(out.read_bytes(), b"preserve me")

    def test_packaging_rejects_extra_runtime_and_pycache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "agent-skills-setup"
            _copy_clean_skill(root)
            (root / "engine.py").write_text("raise RuntimeError('not shipped')", encoding="utf-8")
            with self.assertRaises(ValueError):
                package.package_files(root)
            (root / "engine.py").unlink()
            pycache = root / "scripts" / "__pycache__"
            pycache.mkdir()
            (pycache / "migrate_context.cpython-311.pyc").write_bytes(b"pyc")
            with self.assertRaises(ValueError):
                package.package_files(root)

    def test_packaging_rejects_missing_reference(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "agent-skills-setup"
            _copy_clean_skill(root)
            (root / "references/mcp.md").unlink()
            with self.assertRaises(ValueError):
                package.package_files(root)

    def test_archive_is_reproducible(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(
                hashlib.sha256((Path(tmp) / "a.zip").read_bytes()).hexdigest()
                if not package.build(Path(tmp) / "a.zip")
                else package.build(Path(tmp) / "b.zip"),
                hashlib.sha256((Path(tmp) / "a.zip").read_bytes()).hexdigest(),
            )


class Examples(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.document = json.loads((ROOT / "evals/cases.json").read_text(encoding="utf-8"))
        cls.cases = {c["id"]: c for c in cls.document["cases"]}

    def test_rubrics_are_not_reported_as_completed_runs(self) -> None:
        self.assertEqual(self.document["status"], "behavior-not-run")
        self.assertEqual(len(self.cases), len(self.document["cases"]))
        self.assertGreaterEqual(len(self.cases), 15)
        for c in self.cases.values():
            self.assertTrue(c["must"])
            self.assertTrue(c["must_not"])
            for group in ("input_files", "expected_files"):
                for p in c.get(group, {}):
                    self.assertFalse(Path(p).is_absolute())
                    self.assertNotIn("..", Path(p).parts)

    def test_json_and_toml_examples_parse(self) -> None:
        for c in self.cases.values():
            for group in ("input_files", "expected_files"):
                for p, content in c.get(group, {}).items():
                    if p.endswith(".json"):
                        json.loads(content)
                    if p.endswith(".toml"):
                        tomllib.loads(content)

    def test_scoped_rule_expected_preserves_body_and_target_neighbor(self) -> None:
        c = self.cases["scoped-rule"]
        source = c["input_files"][".cursor/rules/python-tests.mdc"]
        target = c["expected_files"][".claude/rules/python-tests.md"]
        self.assertEqual(source.split("---", 2)[2].strip(), target.split("---", 2)[2].strip())
        self.assertIn('"tests/**/*.py"', target)
        self.assertIn("paths:", target)
        self.assertNotIn("alwaysApply", target)
        self.assertEqual(c["input_files"]["CLAUDE.md"], c["expected_files"]["CLAUDE.md"])

    def test_mcp_expected_preserves_target_and_uses_env_forwarding(self) -> None:
        c = self.cases["mcp-toml"]
        source = json.loads(c["input_files"]["selected-mcp.json"])["mcpServers"]["project-tools"]
        target = tomllib.loads(c["expected_files"][".codex/config.toml"])
        self.assertEqual(target["approval_policy"], "on-request")
        server = target["mcp_servers"]["project-tools"]
        self.assertEqual(server["command"], source["command"])
        self.assertEqual(server["args"], source["args"])
        self.assertEqual(server["env_vars"], ["PROJECT_TOKEN"])
        self.assertNotIn("env", server)

    def test_shared_settings_expected_excludes_siblings(self) -> None:
        c = self.cases["shared-settings"]
        expected = json.loads(c["expected_files"]["selected-mcp.json"])
        source = json.loads(c["input_files"][".gemini/settings.json"])
        self.assertEqual(expected, {"mcpServers": source["mcpServers"]})
        self.assertNotIn("trust", expected)
        self.assertNotIn("theme", expected)


class RepoConsistency(unittest.TestCase):
    ALLOWED_FRONTMATTER_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
    SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

    @staticmethod
    def _parse_simple_frontmatter(text: str) -> dict[str, str]:
        assert text.startswith("---\n")
        block = text.split("---", 2)[1]
        data: dict[str, str] = {}
        current_key: str | None = None
        for raw_line in block.splitlines():
            if not raw_line.strip():
                continue
            if not raw_line.startswith((" ", "\t")) and ":" in raw_line:
                key, _, val = raw_line.partition(":")
                current_key = key.strip()
                data[current_key] = val.strip().strip('"').strip("'")
            elif current_key is not None:
                data[current_key] = (data[current_key] + " " + raw_line.strip()).strip()
        return data

    def test_offline_agentskills_frontmatter_and_non_utf8_locale_safety(self) -> None:
        for directory in (SKILL, DEV):
            text = (directory / "SKILL.md").read_text(encoding="utf-8")
            fm = self._parse_simple_frontmatter(text)
            self.assertTrue(set(fm).issubset(self.ALLOWED_FRONTMATTER_KEYS), fm.keys())
            self.assertEqual(fm.get("name"), directory.name)
            self.assertLessEqual(len(fm["name"]), 64)
            self.assertRegex(fm["name"], self.SKILL_NAME_RE)
            self.assertGreaterEqual(len(fm.get("description", "")), 1)
            self.assertLessEqual(len(fm["description"]), 1024)

        pub_desc = self._parse_simple_frontmatter((SKILL / "SKILL.md").read_text(encoding="utf-8"))["description"]
        self.assertIn("\u2014", pub_desc)
        pub_text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertFalse(any("\u4e00" <= ch <= "\u9fff" for ch in pub_text), "Published SKILL.md must be pure English")

        # Simulate Windows / C-locale default read_text() without explicit encoding when PYTHONUTF8=1 is active.
        env = {**os.environ, "LC_ALL": "C", "LANG": "C", "PYTHONUTF8": "1"}
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "from pathlib import Path; t = Path('skills/agent-skills-setup/SKILL.md').read_text(); assert '\\u2014' in t",
            ],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_issue_templates_and_repo_docs_have_no_retired_ghosts_or_broken_links(self) -> None:
        ghost_tokens = (
            "scan-skill-secrets.py",
            "bundle-verify",
            "sync-root-mirror.sh",
            "0.10.2",
            "220,000",
        )
        checked_files = [
            *sorted((ROOT / ".github/ISSUE_TEMPLATE").glob("*.yml")),
            *sorted(ROOT.glob("README*.md")),
            ROOT / "AGENTS.md",
            ROOT / "CLAUDE.md",
            ROOT / "CONTRIBUTING.md",
            ROOT / "SUPPORT.md",
            ROOT / "SECURITY.md",
            ROOT / "SKILL.md",
            ROOT / "llms.txt",
            ROOT / "llms-full.txt",
            ROOT / ".gitattributes",
            *sorted((DEV / "references").glob("*.md")),
        ]
        for path in checked_files:
            text = path.read_text(encoding="utf-8")
            for ghost in ghost_tokens:
                self.assertNotIn(ghost, text, f"stale reference {ghost!r} in {path.relative_to(ROOT)}")

        doc_files = [
            *sorted(ROOT.glob("README*.md")),
            ROOT / "AGENTS.md",
            ROOT / "CLAUDE.md",
            ROOT / "CONTRIBUTING.md",
            ROOT / "SUPPORT.md",
            ROOT / "SECURITY.md",
            ROOT / "SKILL.md",
            ROOT / "evals/README.md",
            *sorted((ROOT / "docs").glob("*.md")),
            *sorted((ROOT / "docs/agent-skills-setup").glob("*.md")),
            *sorted((ROOT / "docs/research").glob("*.md")),
            *sorted((ROOT / "docs/promotion").rglob("*.md")),
        ]
        for path in doc_files:
            in_fence = False
            for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if line.startswith("```"):
                    in_fence = not in_fence
                    continue
                if in_fence:
                    continue
                for raw_link in LINK_RE.findall(line):
                    link = raw_link.split()[0]
                    if "://" in link or link.startswith(("mailto:", "#")):
                        continue
                    rel_part, _, _ = link.partition("#")
                    target = (path.parent / unquote(rel_part)).resolve()
                    self.assertTrue(target.is_relative_to(ROOT.resolve()), (path, lineno, link))
                    self.assertTrue(target.exists(), (path, lineno, link))

    def test_catalog_baseline_commit_resolves_and_cli_help_deduplicated(self) -> None:
        helper_src = (SKILL / "scripts/migrate_context.py").read_text(encoding="utf-8")
        self.assertIn('getattr(os, "O_BINARY", 0)', helper_src)

        is_shallow = True
        if (ROOT / ".git").exists():
            sh_proc = subprocess.run(
                ["git", "rev-parse", "--is-shallow-repository"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            is_shallow = sh_proc.returncode != 0 or sh_proc.stdout.strip() != "false"

        for ledger_file in sorted((ROOT / "docs/research").glob("catalog-*.json")):
            ledger = json.loads(ledger_file.read_text(encoding="utf-8"))
            sha = ledger["baseline_commit"]
            self.assertRegex(sha, r"^[0-9a-f]{40}$")
            if not is_shallow:
                res = subprocess.run(
                    ["git", "cat-file", "-e", f"{sha}^{{commit}}"],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(res.returncode, 0, f"unreachable baseline_commit {sha} in {ledger_file.name}")

        help_proc = subprocess.run(
            [sys.executable, "-B", str(SKILL / "scripts/migrate_context.py"), "--help"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(help_proc.returncode, 0, help_proc.stderr)
        self.assertEqual(help_proc.stdout.count("Exit codes:"), 1)

    def test_repo_hygiene_no_backup_artifacts_broken_symlinks_or_lost_exec_bit(self) -> None:
        helper_rel = "skills/agent-skills-setup/scripts/migrate_context.py"
        helper_path = ROOT / helper_rel
        if os.name != "nt":
            self.assertTrue(bool(os.stat(helper_path).st_mode & 0o111), f"{helper_rel} must be executable")

        forbidden_roots = (".agent-context-migration", ".agent-skills-setup-backups", ".migration-review")
        for dirname in forbidden_roots:
            self.assertFalse((ROOT / dirname).exists(), f"stray backup/migration directory present: {dirname}")

        if (ROOT / ".git").exists():
            stage = subprocess.run(
                ["git", "ls-files", "--stage", "--", helper_rel],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(stage.returncode, 0, stage.stderr)
            self.assertTrue(
                stage.stdout.startswith("100755 "),
                f"Expected git mode 100755 for {helper_rel}, got: {stage.stdout!r}",
            )
            tracked = subprocess.run(
                ["git", "ls-files"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(tracked.returncode, 0, tracked.stderr)
            for rel in tracked.stdout.splitlines():
                top = rel.split("/", 1)[0]
                self.assertNotIn(top, forbidden_roots, f"tracked stray migration artifact: {rel}")

        skip_dirs = {".git", ".venv", "__pycache__", ".pytest_cache"}
        broken_links: list[str] = []
        for dirpath, dirnames, filenames in os.walk(ROOT, followlinks=False):
            dirnames[:] = [d for d in dirnames if d not in skip_dirs]
            base = Path(dirpath)
            for name in (*dirnames, *filenames):
                entry = base / name
                if entry.is_symlink() and not entry.exists():
                    broken_links.append(entry.relative_to(ROOT).as_posix())
        self.assertEqual(broken_links, [], f"broken symlinks in repository: {broken_links}")


if __name__ == "__main__":
    unittest.main()
