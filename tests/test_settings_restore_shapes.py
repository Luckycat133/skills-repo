"""Device restore must not discard an existing non-mapping settings document."""
import json

from support import WorkspaceTestCase


class SettingsRestoreShapeTests(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        self.source = self.home / ".gemini/config/config.json"
        self.write(self.source, {"userSettings": {"themeMode": "dark"}})
        self.bundle = self.root / "transfer"
        self.run_cli("export-device", "--profiles", "antigravity", "--scope", "user",
                     "--categories", "settings", "--output", str(self.bundle))
        self.dest_home = self.root / "destination"
        self.dest_home.mkdir()
        self.dest = self.dest_home / ".gemini/config/config.json"

    def restore(self, *, code=0, preview=False):
        return self.run_cli("import-device", "--input", str(self.bundle), "--target", "same",
                            "--strict-conflicts", *(["--dry-run"] if preview else []),
                            home=self.dest_home, code=code)

    def test_non_object_document_or_existing_container_is_not_replaced(self):
        for contents in (["old-setting"], None, {"userSettings": None}, {"userSettings": []}, {"userSettings": False},
                         {"userSettings": [["custom", "choice"]]}, {"userSettings": "custom"}):
            with self.subTest(contents=contents):
                original = json.dumps(contents, indent=2).encode() + b"\n"
                self.dest.parent.mkdir(parents=True, exist_ok=True)
                self.dest.write_bytes(original)
                for preview in (True, False):
                    result = self.restore(code=3, preview=preview)
                    self.assertEqual(result["summary"]["conflict"], 1)
                    self.assertEqual(self.dest.read_bytes(), original)

    def test_missing_container_and_object_merge_are_supported(self):
        for contents in ({}, {"unrelated": ["keep"]}, {"userSettings": {"locale": "zh"}}):
            with self.subTest(contents=contents):
                self.write(self.dest, contents)
                self.restore(preview=True)
                self.assertEqual(json.loads(self.dest.read_text()), contents)
                self.restore()
                expected = {**contents, "userSettings": {**contents.get("userSettings", {}), "themeMode": "dark"}}
                self.assertEqual(json.loads(self.dest.read_text()), expected)
                self.assertEqual(self.restore()["summary"]["noop"], 1)
