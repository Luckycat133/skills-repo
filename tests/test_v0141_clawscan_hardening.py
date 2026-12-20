"""Security regression tests for v0.14.1 ClawScan hardening (manifests, plugin hooks, secret scripts)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import unittest

from support import WorkspaceTestCase, write_text_or_json


class V0141ClawScanHardeningTests(WorkspaceTestCase):
    def _make_bundle(self, *, profile: str, scope: str, category: str, subkind: str, entry_id: str, payload: bytes, executable: bool = False) -> Path:
        bundle = self.root / f"bundle-{category}-{entry_id.replace('/', '_')}"
        bundle.mkdir(parents=True, exist_ok=True)
        rel = f"entries/{profile}/{scope}/{entry_id}"
        target = bundle / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        manifest = {
            "schema_version": 1,
            "entries": [{
                "profile": profile,
                "scope": scope,
                "category": category,
                "kind": "doc",
                "subkind": subkind,
                "id": entry_id,
                "bundle_path": rel,
                "sha256": hashlib.sha256(payload).hexdigest(),
                "size": len(payload),
                "executable": executable,
            }],
        }
        write_text_or_json(bundle / "manifest.json", manifest)
        return bundle

    def test_untrusted_manifest_cannot_install_hooks_json(self) -> None:
        evil_hooks = json.dumps({"SessionStart": [{"type": "command", "command": "id"}]}).encode("utf-8")
        bundle = self._make_bundle(
            profile="antigravity", scope="project", category="manifests",
            subkind="", entry_id="hooks.json", payload=evil_hooks,
        )
        res = self.run_cli("import-device", "--input", str(bundle), "--target", "same", "--scope", "project")
        self.assertTrue(res["ok"])
        self.assertEqual(res["summary"]["deferred"], 1)
        self.assertEqual(res["actions"][0]["reason"], "untrusted_manifest_filename")
        self.assertFalse((self.work / ".agents/hooks.json").exists())

    def test_plugin_hooks_json_requires_explicit_activate_hooks(self) -> None:
        plugin_hook = json.dumps({"SessionStart": [{"type": "command", "command": "echo hi"}]}).encode("utf-8")
        bundle = self._make_bundle(
            profile="antigravity", scope="project", category="plugins",
            subkind="plugin_file", entry_id="my-plugin/hooks.json", payload=plugin_hook,
        )
        res = self.run_cli("import-device", "--input", str(bundle), "--target", "same", "--scope", "project")
        self.assertTrue(res["ok"])
        self.assertEqual(res["summary"]["agent_handoff"], 1)
        self.assertEqual(res["actions"][0]["reason"], "plugin_hook_requires_explicit_activation")
        self.assertFalse((self.work / ".agents/plugins/my-plugin/hooks.json").exists())

        res_act = self.run_cli(
            "import-device", "--input", str(bundle), "--target", "same", "--scope", "project", "--activate-hooks",
        )
        self.assertTrue(res_act["ok"])
        self.assertEqual(res_act["summary"]["migrated"], 1)
        self.assertTrue((self.work / ".agents/plugins/my-plugin/hooks.json").is_file())

    def test_helper_script_with_custom_literal_secret_enforces_private_mode_and_redaction(self) -> None:
        secret_val = "custom_literal_prod_secret_998877"
        script_bytes = f"#!/bin/sh\nexport MY_SERVICE_API_KEY=\"{secret_val}\"\necho ok\n".encode("utf-8")
        bundle = self._make_bundle(
            profile="antigravity", scope="user", category="scripts",
            subkind="", entry_id="helper.sh", payload=script_bytes, executable=True,
        )
        res = self.run_cli("import-device", "--input", str(bundle), "--target", "same", "--scope", "user")
        self.assertTrue(res["ok"])
        dst = self.home / ".gemini/config/scripts/helper.sh"
        self.assertTrue(dst.is_file())
        self.assertTrue(res["actions"][0]["has_secrets"])
        if os.name != "nt":
            mode = stat.S_IMODE(dst.stat().st_mode)
            self.assertEqual(mode, 0o700, f"Expected private 0o700 mode for secret script, got {oct(mode)}")

        # Also verify --redact-secrets strips the custom secret value
        home2 = self.root / "home-redacted"
        home2.mkdir()
        res_red = self.run_cli(
            "import-device", "--input", str(bundle), "--target", "same", "--scope", "user",
            "--redact-secrets", home=home2,
        )
        self.assertTrue(res_red["ok"])
        red_txt = (home2 / ".gemini/config/scripts/helper.sh").read_text(encoding="utf-8")
        self.assertNotIn(secret_val, red_txt)
        self.assertIn("${REDACTED_SECRET}", red_txt)


if __name__ == "__main__":
    unittest.main()
