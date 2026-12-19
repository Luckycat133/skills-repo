"""Device restore preserves incompatible settings and reports remaining conflicts."""
import json
import tomllib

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

    def test_mixed_json_keys_report_conflict_while_restoring_missing_settings(self):
        source = {"userSettings": {"editor": {"fontSize": 14, "wrap": True}, "locale": "zh"}}
        self.write(self.source, source)
        self.check_mixed_settings(
            "antigravity",
            self.dest,
            '{"userSettings":{"editor":{"fontSize":18}}}\n',
            '{"userSettings":{"editor":{"fontSize":18,"wrap":true},"locale":"zh"}}',
            "editor.fontSize",
            json.loads,
        )

    def test_mixed_toml_keys_report_conflict_while_restoring_missing_settings(self):
        self.env["CODEX_HOME"] = ""
        self.write(self.home / ".codex/config.toml", 'model = "incoming"\nmodel_reasoning_effort = "high"\n')
        self.check_mixed_settings(
            "codex",
            self.dest_home / ".codex/config.toml",
            'model = "local"\n',
            'model = "local"\nmodel_reasoning_effort = "high"\n',
            "model",
            tomllib.loads,
        )

    def check_mixed_settings(self, profile, destination, before, expected, key, parse):
        bundle = self.root / "mixed"
        self.run_cli(
            "export-device", "--profiles", profile, "--scope", "user",
            "--categories", "settings", "--output", str(bundle),
        )
        args = ("--input", str(bundle), "--target", "same")
        for flags, code in ((("--strict-conflicts", "--dry-run"), 3), ((), 0), (("--strict-conflicts",), 3)):
            with self.subTest(flags=flags):
                self.write(destination, before)
                report = self.run_cli("import-device", *args, *flags, home=self.dest_home, code=code)
                self.assertEqual(report["summary"]["conflict"], 1)
                self.assertIn(key, report["conflicts"][0]["reason"])
                if "--dry-run" in flags:
                    self.assertIn("Would add", report["conflicts"][0]["note"])
                    self.assertEqual(destination.read_bytes(), before.encode("utf-8"))
                else:
                    self.assertIn("Added", report["conflicts"][0]["note"])
                    self.assertEqual(parse(destination.read_text(encoding="utf-8")), parse(expected))
                    settled = destination.read_bytes()
                    repeated = self.run_cli("import-device", *args, "--strict-conflicts", home=self.dest_home, code=3)
                    self.assertEqual(repeated["summary"]["conflict"], 1)
                    self.assertEqual(destination.read_bytes(), settled)
