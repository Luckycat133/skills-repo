"""Exercise read-only Antigravity workflow enumeration with synthetic Markdown."""
from __future__ import annotations

import unittest

from support import WorkspaceTestCase


class LegacyWorkflowDiscoveryTests(WorkspaceTestCase):
    def add_project_doc(self, path: str) -> None:
        self.write(path, "# Review notes\n\nReview the documentation.\n")

    def inspect_workflows(self, scope: str) -> list[tuple[str, str]]:
        payload = self.run_cli("inspect", "--profiles", "antigravity", "--scope", scope, "--categories", "workflows")
        return [(item["scope"], item["name"]) for item in payload["profiles"][0]["other_items"]]

    def test_legacy_nested_workflow_is_discovered(self):
        self.add_project_doc(".agent/workflows/review/team.md")
        self.assertEqual(self.inspect_workflows("project"), [("project", "review/team.md")])

    def test_current_and_legacy_distinct_workflows_are_discovered(self):
        self.add_project_doc(".agent/workflows/legacy.md")
        self.add_project_doc(".agents/workflows/current.md")
        self.assertEqual(self.inspect_workflows("all"), [("project", "current.md"), ("project", "legacy.md")])

    def test_user_scope_does_not_include_project_workflows(self):
        self.add_project_doc(".agent/workflows/legacy.md")
        self.add_project_doc(".agents/workflows/current.md")
        self.assertEqual(self.inspect_workflows("user"), [])


if __name__ == "__main__":
    unittest.main()
