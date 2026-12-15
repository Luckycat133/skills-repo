"""Native rule identities survive filename normalization during discovery and transfer."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from support import WorkspaceTestCase, load_script_module


class NativeRuleCollisionsTests(WorkspaceTestCase):
    OPTIONS = ("--profiles", "claude-code", "--scope", "project", "--categories", "instructions")

    def rules(self, workspace: Path | None = None) -> list[dict]:
        return self.run_cli("inspect", *self.OPTIONS, workspace=workspace)["profiles"][0]["instructions"]

    def ids(self, workspace: Path | None = None) -> list[str]:
        return [rule["id"] for rule in self.rules(workspace)]

    @staticmethod
    def suffix(name: str) -> str:
        return hashlib.sha256(f".claude/rules/{name}.md".encode()).hexdigest()[:12]

    def test_distinct_chinese_files_round_trip_and_reimport(self):
        originals = {
            self.write(".claude/rules/甲册.md", "春日笔记。\n"): "春日笔记。\n",
            self.write(".claude/rules/乙册.md", "秋日笔记。\n"): "秋日笔记。\n",
        }
        bundle = self.root / "transfer"
        exported = self.run_cli("export-device", *self.OPTIONS, "--output", str(bundle))
        self.assertEqual(exported["exported_count"], 2)
        target = self.root / "target"
        target.mkdir()
        options = ("--input", str(bundle), "--target", "same", "--scope", "project", "--strict-conflicts")
        first = self.run_cli("import-device", *options, workspace=target)
        self.assertEqual(first["summary"]["migrated"], 2)
        restored = (target / "CLAUDE.md").read_bytes()
        for src, body in originals.items():
            self.assertEqual(src.read_bytes(), body.encode())
            self.assertEqual(restored.count(body.strip().encode()), 1)
        again = self.run_cli("import-device", *options, workspace=target)
        self.assertEqual(again["summary"]["noop"], 2)
        self.assertEqual((target / "CLAUDE.md").read_bytes(), restored)

    def test_utf8_names_fit_bundle_and_atomic_temporary_files(self):
        # 264 and 246 bytes before aliasing. The latter fits, but its write temp does not.
        names = ["乙", "甲" * 80, "秋" * 74]
        for i, name in enumerate(names):
            self.write(f".claude/rules/{name}.md", f"Note {i}.\n")
        bundle = self.root / "device" / "transfer"
        opts = (*self.OPTIONS, "--output", str(bundle))
        preview = self.run_cli("export-device", *opts, "--dry-run")
        self.assertFalse(bundle.parent.exists())
        exported = self.run_cli("export-device", *opts)
        self.assertEqual(preview["entries"], exported["entries"])
        entries = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))["entries"]
        self.assertEqual([e["id"] for e in entries], ["item", *(f"item-{self.suffix(n)}" for n in names[1:])])
        self.assertEqual(Path(entries[0]["bundle_path"]).name, "00-item-乙.md")
        for i, entry in enumerate(entries):
            path = bundle / entry["bundle_path"]
            self.assertLessEqual(len(path.name.encode()), 224)
            self.assertEqual(entry["logical_source"], f"$WORKSPACE/.claude/rules/{names[i]}.md")
            self.assertEqual(path.read_bytes(), f"Note {i}.\n".encode())
        target = self.root / "target"
        target.mkdir()
        options = ("--input", str(bundle), "--target", "same", "--scope", "project", "--strict-conflicts")
        self.assertEqual(self.run_cli("import-device", *options, workspace=target)["summary"]["migrated"], 3)
        restored = (target / "CLAUDE.md").read_bytes()
        for i in range(3):
            self.assertEqual(restored.count(f"Note {i}.".encode()), 1)
        self.assertEqual(self.run_cli("import-device", *options, workspace=target)["summary"]["noop"], 3)
        self.assertEqual((target / "CLAUDE.md").read_bytes(), restored)

    @unittest.skipIf(os.name == "nt", "These are legal source names only on POSIX.")
    def test_nonportable_source_names_keep_logical_paths_and_round_trip(self):
        names = ["乙", "标题:附录", "标题\\索引"]
        for i, name in enumerate(names):
            self.write(f".claude/rules/{name}.md", f"Heading {i}.\n")
        bundle = self.root / "export"
        self.run_cli("export-device", *self.OPTIONS, "--output", str(bundle))
        entries = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))["entries"]
        self.assertEqual([e["id"] for e in entries], ["item", *(f"item-{self.suffix(n)}" for n in names[1:])])
        self.assertEqual([e["logical_source"] for e in entries],
                         [f"$WORKSPACE/.claude/rules/{name}.md" for name in names])
        for entry in entries:
            self.assertNotRegex(entry["bundle_path"], r"[:\\]")
        target = self.root / "target"
        target.mkdir()
        options = ("--input", str(bundle), "--target", "same", "--scope", "project", "--strict-conflicts")
        self.assertEqual(self.run_cli("import-device", *options, workspace=target)["summary"]["migrated"], 3)
        restored = (target / "CLAUDE.md").read_bytes()
        for i in range(3):
            self.assertEqual(restored.count(f"Heading {i}.".encode()), 1)
        self.assertEqual(self.run_cli("import-device", *options, workspace=target)["summary"]["noop"], 3)

    def test_failed_export_leaves_no_partial_bundle_and_can_retry(self):
        helper = load_script_module("native_rules_export_failure")
        self.write(".claude/rules/乙.md", "First.\n")
        self.write(".claude/rules/甲.md", "Second.\n")
        write = helper.atomic_write_bytes
        for failure in ("01-", "MIGRATION.md", "manifest.json"):
            folder = self.root / ("failed-" + failure)
            folder.mkdir()
            bundle = folder / "bundle"
            args = helper.build_parser().parse_args([
                "export-device", "--workspace", str(self.work), "--home", str(self.home),
                *self.OPTIONS, "--output", str(bundle),
            ])

            def stop(path, data, **kwargs):
                if path.name.startswith(failure):
                    raise OSError("fixture write failed")
                return write(path, data, **kwargs)

            with self.subTest(failure=failure):
                with patch.object(helper, "atomic_write_bytes", side_effect=stop):
                    with self.assertRaisesRegex(OSError, "fixture write failed"):
                        helper.cmd_export_device(args)
                self.assertEqual(list(folder.iterdir()), [])
                report, code = helper.cmd_export_device(args)
                self.assertEqual((code, report["exported_count"]), (0, 2))
                original = (bundle / "manifest.json").read_bytes()
                refusal = self.run_cli("export-device", *self.OPTIONS, "--output", str(bundle), code=2)
                self.assertEqual(refusal["error"], "output_already_exists")
                self.assertEqual((bundle / "manifest.json").read_bytes(), original)

    def test_long_generated_slug_preserves_hash_and_collision_number(self):
        stem = "a" * 222
        hash_part = "-" + self.suffix(stem + "+")
        claimed = stem[:208 - len(hash_part)] + hash_part
        claimed_two = stem[:208 - len(hash_part) - 2] + hash_part + "-2"
        expected = stem[:208 - len(hash_part) - 2] + hash_part + "-3"
        for i, name in enumerate((stem + "!", stem + "+", claimed, claimed_two)):
            self.write(f".claude/rules/{name}.md", f"---\npaths: [src/**]\n---\nProject note {i}.\n")
        self.assertEqual(set(self.ids()), {stem, expected, claimed, claimed_two})
        options = ("--source", "claude-code", "--target", "cursor", "--scope", "project",
                   "--categories", "instructions", "--strict-conflicts")
        self.assertEqual(self.run_cli("migrate", *options)["summary"]["migrated"], 4)
        out = self.work / ".cursor/rules"
        before = {p.stem: p.read_bytes() for p in out.glob("*.mdc")}
        self.assertEqual(set(before), {stem, expected, claimed, claimed_two})
        for i, name in enumerate((stem, expected, claimed, claimed_two)):
            self.assertIn(f"Project note {i}.".encode(), before[name])
            self.assertIn(b"src/**", before[name])
        self.assertEqual(self.run_cli("migrate", *options)["summary"]["noop"], 4)
        self.assertEqual({p.stem: p.read_bytes() for p in out.glob("*.mdc")}, before)

    def test_identity_ignores_creation_order_and_absolute_workspace(self):
        names = ["甲册", "乙册"]
        for idx, order in enumerate((names, names[::-1])):
            folder = self.root / str(idx)
            for name in order:
                self.write(folder / ".claude/rules" / f"{name}.md", f"{name}。\n")
            self.assertEqual(self.ids(folder), ["item", f"item-{self.suffix('甲册')}"])

    def test_matching_variants_still_coalesce(self):
        for name in ("甲册", "乙册", "丙册"):
            self.write(f".claude/rules/{name}.md", "Same.\n")
        self.assertEqual(self.ids(), ["item"])

    def test_duplicate_of_later_variant_does_not_create_an_extra_rule(self):
        for stem, text in zip(("a!b", "a+b", "a,b"), ("First.", "Second.", "Second.")):
            self.write(f".claude/rules/{stem}.md", text)
        self.assertEqual(self.ids(), ["a-b", f"a-b-{self.suffix('a+b')}"])

    def test_later_literal_names_take_precedence_over_generated_suffixes(self):
        stem = f"x-one-{self.suffix('x,one')}"
        for name in ("x+one", "x,one", stem, f"{stem}-2"):
            self.write(f".claude/rules/{name}.md", f"{name}.\n")
        self.assertEqual(self.ids(), ["x-one", f"{stem}-3", f"{stem}-2", stem])

    def test_same_body_with_distinct_paths_keeps_both_scopes(self):
        for stem, pattern in (("api-notes", "src/**"), ("api.notes", "tests/**")):
            self.write(f".claude/rules/{stem}.md", f"---\npaths: [{pattern}]\n---\nSame.\n")
        self.assertEqual([(r["kind"], r["globs"]) for r in self.rules()],
                         [("glob_scoped", ["src/**"]), ("glob_scoped", ["tests/**"])])

    def test_distinct_cursor_descriptions_stay_model_selected(self):
        for name, text in (("a+b", "Spring"), ("a,b", "Autumn")):
            self.write(f".cursor/rules/{name}.mdc", f"---\ndescription: {text}\n---\nSame.\n")
        report = self.run_cli("inspect", "--profiles", "cursor", "--scope", "project", "--categories", "instructions")
        rules = report["profiles"][0]["instructions"]
        self.assertEqual([r["kind"] for r in rules], ["model_selected", "model_selected"])
        self.assertEqual(len({r["id"] for r in rules}), 2)

    def test_existing_document_identity_is_not_reassigned(self):
        digest = hashlib.sha256(b"Same.\n").hexdigest()[:12]
        self.write("CLAUDE.md", f"<!-- agent-skills-setup:begin id=item sha256={digest} -->\n"
                   "Same.\n<!-- agent-skills-setup:end id=item -->\n")
        self.write(".claude/rules/甲册.md", "Same.\n")
        self.assertEqual(self.ids(), ["item"])

    def test_unrelated_names_keep_ids(self):
        self.write(".claude/rules/foo.md", "Same.\n")
        self.write(".claude/rules/bar.md", "Same.\n")
        self.assertEqual(self.ids(), ["bar", "foo"])


if __name__ == "__main__":
    unittest.main()
