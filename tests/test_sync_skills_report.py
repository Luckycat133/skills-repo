"""Exercise the sync-skills selection report via the actual CLI."""
from support import WorkspaceTestCase


class SyncSkillsReportTests(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        self.source = self.work / "source"
        self.destination = self.work / "destination"
        for name in ("alpha", "beta", "unselected"):
            self.write(self.source / name / "SKILL.md", f"---\nname: {name}\ndescription: Test\n---\n# {name}\n")

    def sync(self, names, *extra, code=0):
        return self.run_cli(
            "sync-skills", "--src-dir", str(self.source), "--dst-dir", str(self.destination),
            "--skills", names, *extra, code=code,
        )

    def test_preview_counts_each_explicit_skill_once(self):
        out = self.sync("beta, alpha, beta, , alpha", "--dry-run")
        self.assertEqual([(a["id"], a["outcome"]) for a in out["actions"]],
                         [("beta", "migrated"), ("alpha", "migrated")])
        self.assertEqual(out["totals"]["total_actions"], 2)
        self.assertEqual(out["totals"]["by_outcome"]["migrated"], 2)
        self.assertFalse(self.destination.exists())

    def test_apply_missing_and_repeat_are_logical_object_counts(self):
        names = "beta,missing,alpha,beta,missing,alpha"
        preview = self.sync(names, "--dry-run", "--strict-conflicts", code=3)
        self.assertFalse(self.destination.exists())

        apply = self.sync(names, "--strict-conflicts", code=3)
        expected = [("missing", "deferred"), ("beta", "migrated"), ("alpha", "migrated")]
        for report in (preview, apply):
            self.assertEqual([(a["id"], a["outcome"]) for a in report["actions"]], expected)
            self.assertEqual(report["totals"]["total_actions"], 3)
            self.assertEqual([a["id"] for a in report["deferred"]], ["missing"])

        self.assertEqual(sorted(p.name for p in self.destination.iterdir()), ["alpha", "beta"])
        for name in ("alpha", "beta"):
            rel = f"{name}/SKILL.md"
            self.assertEqual((self.source / rel).read_bytes(), (self.destination / rel).read_bytes())

        repeat = self.sync(names, "--strict-conflicts", code=3)
        self.assertEqual([(a["id"], a["outcome"]) for a in repeat["actions"]],
                         [("missing", "deferred"), ("beta", "noop"), ("alpha", "noop")])
        self.assertEqual(repeat["totals"]["total_actions"], 3)

    def test_distinct_selection_and_empty_tokens_preserve_behavior(self):
        out = self.sync(" , beta, ,alpha, ", "--dry-run")
        self.assertEqual([(a["id"], a["outcome"]) for a in out["actions"]],
                         [("beta", "migrated"), ("alpha", "migrated")])
        self.assertFalse(self.destination.exists())
