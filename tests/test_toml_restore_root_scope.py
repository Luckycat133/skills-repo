"""Offline restore must insert new top-level settings in the TOML root."""
import tomllib

from support import WorkspaceTestCase


class TomlRestoreRootScopeTests(WorkspaceTestCase):
    def test_existing_toml_remains_intact_when_root_setting_added(self):
        self.env["CODEX_HOME"] = ""  # Force both phases to use their fixture --home.
        self.write(self.home / ".codex/config.toml", 'model = "demo"\n')
        bundle = self.root / "bundle"
        self.run_cli("export-device", "--profiles", "codex", "--scope", "user",
                     "--categories", "settings", "--output", str(bundle))
        destination = self.root / "destination"
        target = destination / ".codex/config.toml"

        # Both are valid TOML. Neither a quotation mark in a comment nor
        # an array element that begins with '[' starts a new table.
        examples = (
            '# A docstring begins with """\n[display]\ntheme = "old"\n',
            'pairs = [\n  [1, 2],\n  [3, 4],\n]\n[display]\ntheme = "old"\n',
        )
        for source in examples:
            with self.subTest(source=source):
                self.write(target, source)
                args = ("import-device", "--input", str(bundle), "--target", "same",
                        "--strict-conflicts")
                self.run_cli(*args, "--dry-run", home=destination)
                self.assertEqual(target.read_text(), source)
                self.assertEqual(self.run_cli(*args, home=destination)["summary"]["migrated"], 1)
                text = target.read_text()
                self.assertEqual(tomllib.loads(text), {**tomllib.loads(source), "model": "demo"})
                self.assertIn(source, text)
                self.assertEqual(self.run_cli(*args, home=destination)["summary"]["noop"], 1)
                self.assertEqual(target.read_text(), text)

    def test_transfer_preserves_native_toml_temporal_values(self):
        self.env["CODEX_HOME"] = ""
        source = (
            "starts_on = 2026-12-19\n"
            "quiet_after = 22:30:12.500\n"
            'date_text = "2026-12-19"\n'
            "opening = 2026-12-19T08:00:00\n"
            "days = [2026-12-18, 2026-12-19]\n"
            "[[milestones]]\nat = 2026-12-19T09:03:04+08:00\n"
        )
        self.write(self.home / ".codex/config.toml", source)
        bundle = self.root / "bundle"
        self.run_cli("export-device", "--profiles", "codex", "--scope", "user",
                     "--categories", "settings", "--output", str(bundle))
        destination = self.root / "destination"
        target = destination / ".codex/config.toml"
        self.write(target, '[display]\ntheme = "keep"\n')
        args = ("import-device", "--input", str(bundle), "--target", "same",
                "--strict-conflicts")
        self.assertEqual(self.run_cli(*args, home=destination)["summary"]["migrated"], 1)
        expected = {**tomllib.loads(source), "display": {"theme": "keep"}}
        self.assertEqual(tomllib.loads(target.read_text()), expected)
        self.assertEqual(self.run_cli(*args, home=destination)["summary"]["noop"], 1)

        # A string that merely looks like the original date is not identical.
        target.write_text(target.read_text().replace(
            "starts_on = 2026-12-19", 'starts_on = "2026-12-19"'))
        before = target.read_bytes()
        self.assertEqual(self.run_cli(*args, home=destination, code=3)["summary"]["conflict"], 1)
        self.assertEqual(target.read_bytes(), before)
