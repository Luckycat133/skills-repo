import json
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
            self.assertEqual({str(p.relative_to(src)): p.read_bytes() for p in src.rglob("*") if p.is_file()}, source)
            self.assertEqual(list(home.iterdir()), [])
