"""Codex overrides are local to one directory. All fixtures are inert."""
from __future__ import annotations

import json

from support import WorkspaceTestCase, load_script_module


class CodexPrecedenceTests(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        self.codex = self.home / "other-codex"
        self.env["CODEX_HOME"] = str(self.codex)
        self.args = ("--categories", "instructions", "--scope", "all")
        self.migrate = ("migrate", "--source", "codex", "--target", "claude-code", *self.args)

    def test_override_is_selected_per_directory_without_widening_child_rules(self):
        self.write("AGENTS.md", "Root fallback.\n")
        self.write("app/AGENTS.md", "Child fallback.\n")
        self.write("app/AGENTS.override.md", "Child override.\n")
        self.write("lib/AGENTS.md", "Sibling.\n")
        self.write(self.codex / "AGENTS.md", "User fallback.\n")
        self.write(self.codex / "AGENTS.override.md", "User override.\n")
        inv = self.run_cli("inspect", "--profiles", "codex", *self.args)["profiles"][0]
        self.assertEqual({r["source"] for r in inv["instructions"] if r["kind"] == "codex_shadowed"},
                         {"$WORKSPACE/app/AGENTS.md", "$HOME/other-codex/AGENTS.md"})
        self.assertEqual({r["source"] for r in inv["instructions"] if r["kind"] == "always_on"}, {
            "$WORKSPACE/AGENTS.md", "$WORKSPACE/app/AGENTS.override.md",
            "$WORKSPACE/lib/AGENTS.md", "$HOME/other-codex/AGENTS.override.md",
        })
        report = self.run_cli(*self.migrate, "--strict-conflicts", code=3)
        self.assertEqual(report["summary"]["migrated"], 2)
        self.assertEqual({r["reason"] for r in report["parked_or_deferred"]},
                         {"directory_scope_requires_manual_mapping"})
        root = (self.work / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("Root fallback.", root)
        self.assertNotIn("Child", root)
        self.assertNotIn("Sibling.", root)
        user = (self.home / ".claude/CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("User override.", user)
        self.assertNotIn("User fallback.", user)

    def test_blank_or_missing_override_keeps_fallback(self):
        for i, override in enumerate((None, "", " \t\n")):
            with self.subTest(override=override):
                ws = self.root / f"case-{i}"
                self.write(ws / "AGENTS.md", "Fallback.\n")
                if override is not None:
                    self.write(ws / "AGENTS.override.md", override)
                self.run_cli(*self.migrate, "--strict-conflicts", workspace=ws)
                self.assertIn("Fallback.", (ws / "CLAUDE.md").read_text(encoding="utf-8"))

    def test_codex_pair_does_not_change_other_clients_or_read_directories_as_documents(self):
        self.write("AGENTS.md", "Regular.\n")
        self.write("AGENTS.override.md", "Override.\n")
        self.write(self.codex / "AGENTS.override.md/other.md", "Not a document.\n")
        self.write(self.codex / "AGENTS.md", "User base.\n")
        args = ("migrate", "--source", "cursor", "--target", "claude-code", *self.args)
        self.run_cli(*args, "--strict-conflicts")
        project = (self.work / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("Regular.", project)
        self.assertNotIn("Override.", project)
        self.run_cli("migrate", "--source", "codex", "--target", "claude-code",
                     "--scope", "user", "--categories", "instructions", "--strict-conflicts")
        user = (self.home / ".claude/CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("User base.", user)
        self.assertNotIn("Not a document.", user)

    def test_same_section_id_keeps_active_and_dormant_content_separate(self):
        helper = load_script_module("codex_precedence")
        expected = {}
        for name, text in (("AGENTS.md", "Dormant."), ("AGENTS.override.md", "Current.")):
            section = helper.merge_markdown_section("", "shared", text)[0]
            expected[name] = self.write(name, section).read_bytes()
        self.run_cli(*self.migrate, "--dry-run", "--strict-conflicts")
        self.assertFalse((self.work / "CLAUDE.md").exists())
        self.run_cli(*self.migrate, "--strict-conflicts")
        self.assertEqual(self.run_cli(*self.migrate, "--strict-conflicts")["summary"]["migrated"], 0)
        doc = (self.work / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("Current.", doc)
        self.assertNotIn("Dormant.", doc)
        for name, data in expected.items():
            self.assertEqual((self.work / name).read_bytes(), data)

        bundle = self.root / "transfer"
        self.run_cli("export-device", "--profiles", "codex", *self.args, "--output", str(bundle))
        dest = self.root / "restore"
        dest.mkdir()
        restore = ("import-device", "--input", str(bundle), "--target", "same", "--strict-conflicts")
        self.run_cli(*restore, workspace=dest)
        for name, data in expected.items():
            self.assertEqual((dest / name).read_text(encoding="utf-8"), data.decode().replace("\r\n", "\n"))
        self.assertEqual(self.run_cli(*restore, workspace=dest)["summary"]["noop"], 2)

    def test_import_legacy_base_first_bundle_never_activates_dormant_instructions(self):
        self.write("AGENTS.md", "Dormant.\n")
        self.write("AGENTS.override.md", "Current.\n")
        bundle = self.root / "transfer"
        self.run_cli("export-device", "--profiles", "codex", *self.args, "--output", str(bundle))
        manifest = bundle / "manifest.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        for item in data["entries"]:
            item["rule_kind"] = "always_on"
        data["entries"].sort(key=lambda item: bool(item.get("is_override")))
        self.write(manifest, data)
        dest = self.root / "restore"
        dest.mkdir()
        restore = ("import-device", "--input", str(bundle), "--strict-conflicts", "--target")
        self.run_cli(*restore, "claude-code", workspace=dest)
        output = (dest / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("Current.", output)
        self.assertNotIn("Dormant.", output)
        (dest / "AGENTS.override.md").mkdir()
        self.run_cli(*restore, "same", workspace=dest, code=3)
        self.assertFalse((dest / "AGENTS.md").exists())

    def test_shared_target_does_not_overwrite_codex_fallback(self):
        source = self.write("AGENTS.md", "Dormant.\n")
        self.write("AGENTS.override.md", "Current.\n")
        report = self.run_cli("migrate", "--source", "codex", "--target", "cursor", *self.args,
                              "--strict-conflicts", code=3)
        self.assertEqual(report["conflicts"][0]["reason"], "shared_codex_fallback")
        self.assertEqual(source.read_text(encoding="utf-8"), "Dormant.\n")
