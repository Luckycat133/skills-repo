"""Unit tests for scripts/check_doc_links.py (offline, malformed URLs, mocked live)."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/check_doc_links.py"


def _load_checker():
    spec = importlib.util.spec_from_file_location("check_doc_links_test_mod", SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["check_doc_links_test_mod"] = mod
    spec.loader.exec_module(mod)
    return mod


class DocLinksCheckerTests(unittest.TestCase):
    def test_offline_repo_audit_has_zero_malformed_urls(self) -> None:
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
        res = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "--offline", "--json", "--fail-on-broken"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertGreaterEqual(data["docs_scanned"], 91)
        self.assertEqual(data["counts"]["malformed"], 0)
        self.assertEqual(data["counts"]["broken"], 0)

    def test_detects_doubled_and_nested_malformed_urls_under_fail_on_broken(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            (tdir / "bad.md").write_text(
                "# bad\n\nOfficial sources: [1](https://a.example/https://a.example/docs) · "
                "[[b](https://b.example/docs)](https://b.example/docs)\n",
                encoding="utf-8",
            )
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
            res = subprocess.run(
                [
                    sys.executable, "-B", str(SCRIPT),
                    "--products-dir", str(tdir),
                    "--offline", "--json", "--fail-on-broken",
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(res.returncode, 1)
            data = json.loads(res.stdout)
            self.assertGreaterEqual(data["counts"]["malformed"], 1)

    def test_live_classification_and_markdown_summary_with_mocked_http(self) -> None:
        mod = _load_checker()
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            pdir = tdir / "products"
            pdir.mkdir()
            (pdir / "sample.md").write_text(
                "Official sources: [1](https://ok.example/a) · "
                "[2](https://shield.example/b) · [3](https://gone.example/c)\n",
                encoding="utf-8",
            )

            def fake_req(url: str, method: str, timeout: float):
                if "ok.example" in url:
                    return 200, "OK"
                if "shield.example" in url:
                    return 403, "Forbidden"
                return 404, "Not Found"

            summary_path = tdir / "summary.md"
            with mock.patch.object(mod, "_http_request", side_effect=fake_req):
                rc = mod.main([
                    "--products-dir", str(pdir),
                    "--live", "--fail-on-broken",
                    "--markdown-summary", str(summary_path),
                ])
            self.assertEqual(rc, 1)
            md = summary_path.read_text(encoding="utf-8")
            self.assertIn("blocked_bot_shield", md)
            self.assertIn("gone.example", md)
            self.assertIn("Broken (404/410/5xx): **1**", md)

    def test_skips_fenced_code_blocks_placeholders_and_classifies_waf_567(self) -> None:
        mod = _load_checker()
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            pdir = tdir / "products"
            pdir.mkdir()
            (pdir / "sample.md").write_text(
                "```json\n{\"url\": \"https://mcp.example.com/mcp\", \"alt\": \"https://ignored.test/x\"}\n```\n"
                "Inline placeholder: https://api.example.com/v1 and https://mcp.mycompany.com/mcp\n"
                "Official sources: [1](https://waf.example/doc)\n",
                encoding="utf-8",
            )

            def fake_req(url: str, method: str, timeout: float):
                return 567, "WAF Challenge"

            with mock.patch.object(mod, "_http_request", side_effect=fake_req):
                report = mod.check_links(tdir, pdir, live=True)
            self.assertEqual(report["total_links"], 1)
            self.assertEqual(report["counts"]["blocked_bot_shield"], 1)
            self.assertEqual(report["counts"]["broken"], 0)


if __name__ == "__main__":
    unittest.main()
