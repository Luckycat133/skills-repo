"""Multi-source instruction migration must not pick a winner by source order."""
from __future__ import annotations

from support import WorkspaceTestCase


class RuleConflictTests(WorkspaceTestCase):
    project = ("--scope", "project", "--categories", "instructions")
    orders = ("cursor,windsurf", "windsurf,cursor")

    def pair(self, name, cursor, windsurf):
        self.write(f".cursor/rules/{name}.mdc", cursor)
        self.write(f".windsurf/rules/{name}.md", windsurf)

    def assert_conflicts(self, report, *names):
        self.assertCountEqual([a["id"] for a in report["conflicts"]], names)
        self.assertEqual({a["reason"] for a in report["conflicts"]},
                         {"conflicting_rules_across_sources"})

    def test_conflicts_do_not_touch_existing_targets_or_create_backups(self):
        self.pair("mode", "---\nalwaysApply: true\n---\nUse A.\n",
                  "---\ntrigger: always_on\n---\nUse B.\n")
        self.pair("area", "---\nglobs: src/**\n---\nCheck changes.\n",
                  "---\ntrigger: glob\nglobs: docs/**\n---\nCheck changes.\n")
        target = self.write("CLAUDE.md", "Keep mine.\n")
        before = target.read_bytes()
        backup = self.root / "backups"
        for order in self.orders:
            for mode in (("--dry-run",), ()):
                with self.subTest(order=order, mode=mode):
                    out = self.run_cli("migrate", "--source", order, "--target", "claude-code",
                                       *self.project, "--backup-dir", str(backup), *mode)
                    self.assert_conflicts(out, "mode", "area")
                    self.assertEqual(len(out["actions"]), 2)
                    self.assertEqual(target.read_bytes(), before)
                    self.assertFalse((self.work / ".claude").exists())
                    self.assertFalse(backup.exists())

    def test_description_is_part_of_model_activation(self):
        self.pair("review", "---\ndescription: Review Python\n---\nCheck style.\n",
                  "---\ntrigger: model_decision\ndescription: Review Swift\n---\nCheck style.\n")
        for order in self.orders:
            out = self.run_cli("migrate", "--source", order, "--target", "claude-code",
                               *self.project, "--strict-conflicts", code=3)
            self.assert_conflicts(out, "review")
            self.assertFalse((self.work / ".claude").exists())

    def test_identical_and_independent_siblings_survive_a_conflict(self):
        self.pair("mode", "---\nalwaysApply: true\n---\nUse A.\n",
                  "---\ntrigger: always_on\n---\nUse B.\n")
        self.pair("common", "---\nalwaysApply: true\n---\nShared.\n",
                  "---\ntrigger: always_on\n---\nShared.\n\n")
        self.write(".windsurf/rules/extra.md", "Independent.\n")
        for order, expected in zip(self.orders, ("migrated", "noop")):
            out = self.run_cli("migrate", "--source", order, "--target", "claude-code",
                               *self.project, "--strict-conflicts", code=3)
            self.assert_conflicts(out, "mode")
            self.assertEqual(out["summary"][expected], 2)
            self.assertEqual(len(out["actions"]), 3)
            text = (self.work / "CLAUDE.md").read_text(encoding="utf-8")
            self.assertNotIn("Use ", text)
            self.assertEqual(text.count("Shared."), 1)
            self.assertEqual(text.count("Independent."), 1)

    def test_bundle_redirect_groups_across_exported_profiles(self):
        self.pair("mode", "---\nalwaysApply: true\n---\nUse A.\n",
                  "---\ntrigger: always_on\n---\nUse B.\n")
        bundle = self.root / "bundle"
        self.run_cli("export-device", "--profiles", self.orders[0], *self.project, "--output", str(bundle))
        dest = self.root / "dest"
        dest.mkdir()
        args = ("import-device", "--input", str(bundle), "--strict-conflicts", "--target")
        out = self.run_cli(*args, "claude-code", workspace=dest, code=3)
        self.assert_conflicts(out, "mode")
        self.assertFalse((dest / "CLAUDE.md").exists())

    def test_same_body_with_different_import_semantics_does_not_bypass_deferral(self):
        body = "See @docs/policy.md for project conventions.\n"
        self.write(".cursor/rules/check.mdc", "---\nalwaysApply: true\n---\n" + body)
        self.write(".claude/rules/check.md", body)
        for order in ("cursor,claude-code", "claude-code,cursor"):
            out = self.run_cli("migrate", "--source", order, "--target", "codex",
                               *self.project, "--strict-conflicts", code=3)
            self.assert_conflicts(out, "check")
            self.assertFalse((self.work / "AGENTS.md").exists())
