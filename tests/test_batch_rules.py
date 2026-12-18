"""Synthetic tests for instruction activation, identity, and deferral."""
from __future__ import annotations

import unittest

from support import WorkspaceTestCase, load_script_module


class BatchRulesTests(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        self.env["CODEX_HOME"] = str(self.home / ".codex")

    def cli_proj(self, operation: str, *options: str, code: int = 0) -> dict:
        return self.run_cli(operation, "--scope", "project", *options, code=code)

    def rules(self, profile: str) -> list[dict]:
        return self.cli_proj("inspect", "--profiles", profile, "--categories", "instructions")["profiles"][0]["instructions"]

    def test_claude_only_uses_paths_for_rule_activation(self):
        self.write(".claude/rules/default.md", "---\ndescription: Required\ntrigger: manual\n---\nAlways use fixtures.\n")
        self.write(".claude/rules/scoped.md", "---\npaths: [tests/**]\nalwaysApply: true\n---\nOnly scoped.\n")
        by_kind = {rule["kind"]: rule for rule in self.rules("claude-code")}
        self.assertEqual(set(by_kind), {"always_on", "glob_scoped"})
        self.assertEqual(by_kind["glob_scoped"]["globs"], ["tests/**"])
        self.cli_proj("migrate", "--source", "claude-code", "--target", "cursor", "--categories", "instructions", "--strict-conflicts")
        self.assertIn("Always use fixtures.", (self.workspace / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertIn("alwaysApply: false", (self.workspace / ".cursor/rules/scoped.mdc").read_text(encoding="utf-8"))

    def test_indentless_paths_list_remains_scoped_after_migration(self):
        # YAML writers commonly align block-sequence dashes with the key.
        rule = self.write(".claude/rules/fixtures.md",
                          "---\npaths:\n- 'tests/**'\n- 'fixtures/**'  # generated path\n"
                          "description: Fixture rules\n---\nUse fixtures only here.\n")
        original = rule.read_bytes()
        expected = ("glob_scoped", ["tests/**", "fixtures/**"])
        observed, = self.rules("claude-code")
        self.assertEqual((observed["kind"], observed["globs"]), expected)
        options = ("--source", "claude-code", "--target", "cursor", "--categories",
                   "instructions", "--strict-conflicts")
        self.assertEqual(self.cli_proj("migrate", *options)["summary"]["migrated"], 1)
        target, = self.rules("cursor")
        self.assertEqual((target["kind"], target["globs"]), expected)
        self.assertFalse((self.workspace / "AGENTS.md").exists())
        self.assertEqual(self.cli_proj("migrate", *options)["summary"]["noop"], 1)
        self.assertEqual(rule.read_bytes(), original)

    def test_windows_utf8_bom_does_not_widen_a_scoped_rule(self):
        # A Windows editor may emit both a UTF-8 signature and CRLF. They
        # aren't Markdown content and must not hide the paths frontmatter.
        rule = self.write(".claude/rules/fixture.md", "")
        source = "\ufeff---\r\npaths: [tests/**]\r\n---\r\nOnly use fixture data.\r\n".encode()
        rule.write_bytes(source)
        observed, = self.rules("claude-code")
        self.assertEqual((observed["kind"], observed["globs"]), ("glob_scoped", ["tests/**"]))
        options = ("--source", "claude-code", "--target", "cursor", "--categories", "instructions",
                   "--strict-conflicts")
        self.assertEqual(self.cli_proj("migrate", *options)["summary"]["migrated"], 1)
        target, = self.rules("cursor")
        self.assertEqual((target["kind"], target["globs"]), ("glob_scoped", ["tests/**"]))
        self.assertFalse((self.workspace / "AGENTS.md").exists())
        self.assertEqual(self.cli_proj("migrate", *options)["summary"]["noop"], 1)
        self.assertEqual(rule.read_bytes(), source)

    def test_bom_only_changes_recognition_of_a_complete_header(self):
        parse = load_script_module().parse_frontmatter
        for text in ("\ufeffPlain Markdown.\n", "\ufeff---\nNo closing delimiter.\n"):
            self.assertEqual(parse(text), ({}, text))
        meta, body = parse("\ufeff---\ntrigger: manual\n---\nbody\ufefftext\n")
        self.assertEqual(meta, {"trigger": "manual"})
        self.assertEqual(body, "body\ufefftext\n")

    def test_nested_basename_rules_remain_distinct_and_idempotent(self):
        self.write(".cursor/rules/a/check.mdc", "---\nalwaysApply: true\n---\nFirst fixture.\n")
        self.write(".cursor/rules/b/check.mdc", "---\nalwaysApply: true\n---\nSecond fixture.\n")
        self.assertEqual(len({rule["id"] for rule in self.rules("cursor")}), 2)
        options = ("--source", "cursor", "--target", "codex", "--categories", "instructions", "--strict-conflicts")
        self.assertEqual(self.cli_proj("migrate", *options)["summary"]["migrated"], 2)
        self.assertEqual(self.cli_proj("migrate", *options)["summary"]["noop"], 2)
        migrated = (self.workspace / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("First fixture.", migrated)
        self.assertIn("Second fixture.", migrated)

    def test_directory_rules_are_reported_without_scope_widening(self):
        self.write("AGENTS.md", "Root fixture.\n")
        self.write("src/AGENTS.md", "Nested fixture.\n")
        self.write("node_modules/package/AGENTS.md", "Dependency fixture.\n")
        self.assertEqual(len(self.rules("codex")), 2)
        report = self.cli_proj("migrate", "--source", "codex", "--target", "claude-code", "--categories", "instructions", "--strict-conflicts", code=3)
        self.assertEqual(report["parked_or_deferred"][0]["reason"], "directory_scope_requires_manual_mapping")
        migrated = (self.workspace / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("Root fixture.", migrated)
        self.assertNotIn("Nested fixture.", migrated)
        bundle = self.root / "transfer"
        exported = self.cli_proj("export-device", "--profiles", "codex", "--categories", "instructions", "--output", str(bundle))
        self.assertEqual(exported["exported_count"], 1)
        self.assertTrue(any(x["path"].endswith("src/AGENTS.md") and x["reason"] == "directory_scope_requires_manual_mapping" for x in exported["excluded"]))

    def test_claude_imports_are_deferred_without_reading_dependencies(self):
        self.write("CLAUDE.md", "See @docs/policy.md for project conventions.\n")
        self.write("docs/policy.md", "").write_bytes(b"\xfffixture")
        bundle = self.root / "transfer"
        report = self.cli_proj("export-device", "--profiles", "claude-code", "--categories", "instructions", "--output", str(bundle))
        self.assertEqual(report["exported_count"], 0)
        reason = "claude_import_dependencies_require_manual_mapping"
        self.assertTrue(any(x["reason"] == reason for x in report["excluded"]))
        self.assertIn(reason, (bundle / "MIGRATION.md").read_text(encoding="utf-8"))
        direct = self.cli_proj("migrate", "--source", "claude-code", "--target", "cursor", "--categories", "instructions", "--strict-conflicts", code=3)
        self.assertEqual(direct["parked_or_deferred"][0]["reason"], reason)
        self.assertFalse((self.workspace / "AGENTS.md").exists())


if __name__ == "__main__":
    unittest.main()
