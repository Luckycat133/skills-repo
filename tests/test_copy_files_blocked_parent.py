import json
import os
import stat
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "skills/agent-skills-setup/scripts/migrate_context.py"


class CopyFilesBlockedParent(unittest.TestCase):
    def test_parent_file_is_isolated_conflict_in_preview_and_real_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            home, workspace = root / "home", root / "workspace"
            home.mkdir()
            src = workspace / "source"
            source = {
                "00-first.md": b"first synthetic asset\n",
                "blocked/inner/nested.md": b"cannot publish beneath old file\n",
                "healthy/tail.md": b"last synthetic asset\n",
            }
            for rel, data in source.items():
                path = src / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            for strict in (False, True):
                with self.subTest(strict=strict):
                    dst = workspace / ("strict-output" if strict else "output")
                    dst.mkdir()
                    old = dst / "blocked"
                    old.write_bytes(b"preserved original target\n")
                    manual = dst / "manual.md"
                    manual.write_bytes(b"unrelated existing file\n")
                    cmd = [sys.executable, "-I", "-S", "-B", str(SCRIPT), "copy-files",
                           "--src", str(src), "--dst", str(dst), "--workspace", str(workspace), "--home", str(home)]
                    if strict:
                        cmd.append("--strict-conflicts")

                    def run(preview=False):
                        result = subprocess.run(cmd + (["--dry-run"] if preview else []), capture_output=True)
                        self.assertEqual(result.returncode, 3 if strict else 0, result.stderr)
                        payload = json.loads(result.stdout)
                        conflicts = payload["conflicts"]
                        self.assertEqual([(a["id"], a["reason"]) for a in conflicts],
                                         [("blocked/inner/nested.md", "destination_parent_is_file")])
                        return payload["actions"]

                    preview = run(preview=True)
                    self.assertEqual(set(dst.iterdir()), {old, manual})
                    actual = run()
                    self.assertEqual(preview, actual)
                    self.assertEqual((dst / "00-first.md").read_bytes(), source["00-first.md"])
                    self.assertEqual((dst / "healthy/tail.md").read_bytes(), source["healthy/tail.md"])
                    self.assertEqual(old.read_bytes(), b"preserved original target\n")
                    self.assertEqual(manual.read_bytes(), b"unrelated existing file\n")
                    again = run()
                    self.assertEqual([a["outcome"] for a in again], ["noop", "conflict", "noop"])
            self.assertEqual({p.relative_to(src).as_posix(): p.read_bytes() for p in src.rglob("*") if p.is_file()}, source)
            self.assertEqual(list(home.iterdir()), [])


    def test_nested_copy_refuses_before_writes_and_preserves_valid_copy_modes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            home, workspace = root / "home", root / "workspace"
            home.mkdir()
            src = workspace / "source"
            src.mkdir(parents=True)
            asset = src / "asset.md"
            asset.write_bytes(b"synthetic asset\n")
            nested = src / "backup"

            def invoke(dst, *options):
                return subprocess.run(
                    [sys.executable, "-I", "-S", "-B", str(SCRIPT), "copy-files",
                     "--src", str(src), "--dst", str(dst), "--workspace", str(workspace),
                     "--home", str(home), *options], capture_output=True,
                )

            for opts in (("--dry-run",), ()):
                refused = invoke(nested, *opts)
                self.assertEqual(refused.returncode, 2, refused.stderr)
                self.assertEqual(json.loads(refused.stdout)["error"], "copy_destination_under_source")
                self.assertFalse(nested.exists())
                self.assertEqual(list(src.iterdir()), [asset])

            nested.mkdir()
            existing = nested / "manual.md"
            existing.write_bytes(b"keep existing content\n")
            self.assertEqual(invoke(nested).returncode, 2)
            self.assertEqual(list(nested.iterdir()), [existing])
            self.assertEqual(existing.read_bytes(), b"keep existing content\n")

            same = invoke(src)
            self.assertEqual(same.returncode, 0, same.stderr)
            self.assertTrue(all(row["outcome"] == "noop" for row in json.loads(same.stdout)["actions"]))
            sibling = workspace / "source-backup"
            self.assertEqual(invoke(sibling).returncode, 0)
            self.assertEqual((sibling / asset.name).read_bytes(), asset.read_bytes())
            again = invoke(sibling)
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertTrue(all(row["outcome"] == "noop" for row in json.loads(again.stdout)["actions"]))
            self.assertEqual(list(home.iterdir()), [])

    @unittest.skipIf(os.name == "nt", "POSIX executable modes")
    def test_copy_files_does_not_claim_identical_mode_when_executability_differs(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp)
            home = workspace / "home"
            home.mkdir()
            src, dst = workspace / "source", workspace / "target"
            src.mkdir()
            dst.mkdir()
            content = b"synthetic content\n"
            for name, source_mode, dest_mode in (("launch.sh", 0o755, 0o644),
                                                ("notes.md", 0o644, 0o755),
                                                ("same.sh", 0o755, 0o755)):
                for folder, mode in ((src, source_mode), (dst, dest_mode)):
                    path = folder / name
                    path.write_bytes(content)
                    path.chmod(mode)
            original = {p.name: stat.S_IMODE(p.stat().st_mode) for p in dst.iterdir()}
            command = [sys.executable, "-I", "-S", "-B", str(SCRIPT), "copy-files",
                       "--src", str(src), "--dst", str(dst), "--workspace", str(workspace),
                       "--home", str(home)]
            for flags, code in ((["--strict-conflicts", "--dry-run"], 3),
                                (["--strict-conflicts"], 3), ([], 0)):
                result = subprocess.run(command + flags, capture_output=True)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual({x["id"]: x["outcome"] for x in json.loads(result.stdout)["actions"]},
                                 {"launch.sh": "conflict", "notes.md": "conflict", "same.sh": "noop"})
                self.assertEqual(original, {p.name: stat.S_IMODE(p.stat().st_mode) for p in dst.iterdir()})
                self.assertTrue(all(p.read_bytes() == content for p in dst.iterdir()))
