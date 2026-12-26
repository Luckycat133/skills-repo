"""Tests for v0.18.0 VM-verified client schemas (Amp flat key, OpenCode {env:VAR}, Mistral Vibe [[mcp_servers]]), PyPI OIDC, and PEP 639 packaging."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "agent-skills-setup" / "scripts" / "migrate_context.py"


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=30,
    )


class VmVerifiedClientSchemaTests(unittest.TestCase):
    def test_amp_writes_flat_dotted_key_and_reads_both_flat_and_legacy_nested(self) -> None:
        sentinel_val = "SENTINEL_AMP_KEY_99887766"
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            home = Path(tmp) / "home"
            (ws / ".cursor").mkdir(parents=True)
            home.mkdir()
            (ws / ".cursor" / "mcp.json").write_text(
                json.dumps({
                    "mcpServers": {
                        "amp-demo": {
                            "command": "/bin/true",
                            "args": ["--demo"],
                            "env": {"AMP_DEMO_TOKEN": sentinel_val},
                        }
                    }
                }),
                encoding="utf-8",
            )

            proc = _run_cli(
                "migrate", "--source", "cursor", "--target", "amp",
                "--workspace", str(ws), "--home", str(home),
                "--scope", "all", "--redact-secrets",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertNotIn(sentinel_val, proc.stdout)

            amp_settings = home / ".config" / "amp" / "settings.json"
            self.assertTrue(amp_settings.is_file())
            doc = json.loads(amp_settings.read_text(encoding="utf-8"))
            self.assertIn("amp.mcpServers", doc)
            self.assertNotIn("amp", doc)
            self.assertIn("amp-demo", doc["amp.mcpServers"])
            self.assertEqual(doc["amp.mcpServers"]["amp-demo"]["env"]["AMP_DEMO_TOKEN"], "${AMP_DEMO_TOKEN}")

            # Repeat run is idempotent noop
            proc2 = _run_cli(
                "migrate", "--source", "cursor", "--target", "amp",
                "--workspace", str(ws), "--home", str(home),
                "--scope", "all", "--redact-secrets",
            )
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            acts = json.loads(proc2.stdout)["actions"]
            mcp_acts = [a for a in acts if a["category"] == "mcp" and a["id"] == "amp-demo"]
            self.assertEqual(mcp_acts[0]["outcome"], "noop")

            # Legacy nested {"amp": {"mcpServers": ...}} is still discovered by inspect
            amp_settings.write_text(
                json.dumps({
                    "amp": {
                        "mcpServers": {
                            "legacy-srv": {"command": "/bin/true", "args": ["--legacy"]}
                        }
                    }
                }),
                encoding="utf-8",
            )
            insp = _run_cli(
                "inspect", "--workspace", str(ws), "--home", str(home),
                "--profiles", "amp", "--scope", "user",
            )
            self.assertEqual(insp.returncode, 0, insp.stderr)
            amp_prof = json.loads(insp.stdout)["profiles"][0]
            self.assertEqual([m["name"] for m in amp_prof["mcp"]], ["legacy-srv"])

    def test_opencode_uses_curly_env_interpolation_and_roundtrips_without_secret_misclassification(self) -> None:
        sentinel_val = "SENTINEL_OC_KEY_11223344"
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            home = Path(tmp) / "home"
            (ws / ".cursor").mkdir(parents=True)
            home.mkdir()
            (ws / ".cursor" / "mcp.json").write_text(
                json.dumps({
                    "mcpServers": {
                        "oc-stdio": {
                            "command": "/bin/true",
                            "args": ["--oc"],
                            "env": {"OC_API_KEY": sentinel_val},
                        },
                        "oc-remote": {
                            "url": "https://mcp.example.invalid/mcp",
                            "headers": {"Authorization": f"Bearer {sentinel_val}"},
                        },
                    }
                }),
                encoding="utf-8",
            )

            proc = _run_cli(
                "migrate", "--source", "cursor", "--target", "opencode",
                "--workspace", str(ws), "--home", str(home),
                "--scope", "project", "--redact-secrets",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertNotIn(sentinel_val, proc.stdout)

            oc_doc = json.loads((ws / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(oc_doc["mcp"]["oc-stdio"]["environment"]["OC_API_KEY"], "{env:OC_API_KEY}")
            self.assertTrue(oc_doc["mcp"]["oc-remote"]["headers"]["Authorization"].startswith("Bearer {env:"))

            # Inspecting the redacted opencode.json must NOT treat {env:...} as literal secrets
            insp = _run_cli(
                "inspect", "--workspace", str(ws), "--home", str(home),
                "--profiles", "opencode", "--scope", "project",
            )
            self.assertEqual(insp.returncode, 0, insp.stderr)
            oc_prof = json.loads(insp.stdout)["profiles"][0]
            for m in oc_prof["mcp"]:
                self.assertFalse(m["has_secrets"], f"Placeholder misclassified as literal secret: {m}")

    def test_mistral_vibe_writes_array_of_tables_and_roundtrips_idempotently(self) -> None:
        sentinel_val = "SENTINEL_VIBE_KEY_55667788"
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            home = Path(tmp) / "home"
            (ws / ".cursor").mkdir(parents=True)
            home.mkdir()
            (ws / ".cursor" / "mcp.json").write_text(
                json.dumps({
                    "mcpServers": {
                        "vibe-stdio": {
                            "command": "/bin/true",
                            "args": ["--vibe"],
                            "env": {"VIBE_TOKEN": sentinel_val},
                        },
                        "vibe-http": {
                            "url": "https://mcp.example.invalid/vibe",
                            "headers": {"Authorization": f"Bearer {sentinel_val}"},
                        },
                    }
                }),
                encoding="utf-8",
            )

            proc = _run_cli(
                "migrate", "--source", "cursor", "--target", "mistral-vibe",
                "--workspace", str(ws), "--home", str(home),
                "--scope", "project", "--redact-secrets",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertNotIn(sentinel_val, proc.stdout)

            vibe_toml = ws / ".vibe" / "config.toml"
            self.assertTrue(vibe_toml.is_file())
            raw_text = vibe_toml.read_text(encoding="utf-8")
            self.assertNotIn(sentinel_val, raw_text)
            self.assertIn("[[mcp_servers]]", raw_text)
            parsed = tomllib.loads(raw_text)
            self.assertIsInstance(parsed["mcp_servers"], list)
            by_name = {entry["name"]: entry for entry in parsed["mcp_servers"]}
            self.assertEqual(by_name["vibe-stdio"]["transport"], "stdio")
            self.assertEqual(by_name["vibe-stdio"]["command"], "/bin/true")
            self.assertEqual(by_name["vibe-stdio"]["args"], ["--vibe"])
            self.assertEqual(by_name["vibe-stdio"]["env"]["VIBE_TOKEN"], "${VIBE_TOKEN}")
            self.assertEqual(by_name["vibe-http"]["transport"], "http")
            self.assertEqual(by_name["vibe-http"]["url"], "https://mcp.example.invalid/vibe")
            self.assertEqual(by_name["vibe-http"]["auth"]["type"], "static")
            self.assertTrue(by_name["vibe-http"]["auth"]["api_key_env"])

            # Repeat run is idempotent noop
            proc2 = _run_cli(
                "migrate", "--source", "cursor", "--target", "mistral-vibe",
                "--workspace", str(ws), "--home", str(home),
                "--scope", "project", "--redact-secrets",
            )
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            acts = [a for a in json.loads(proc2.stdout)["actions"] if a["category"] == "mcp"]
            self.assertTrue(acts and all(a["outcome"] == "noop" for a in acts), acts)

    def test_vibe_fail_closed_tool_allow_disabled_tools_non_bearer_git_tracked_and_legacy_layout(self) -> None:
        sentinel_val = "SENTINEL_VIBE_P1_33445566"
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            home = Path(tmp) / "home"
            (ws / ".cursor").mkdir(parents=True)
            home.mkdir()
            (ws / ".cursor" / "mcp.json").write_text(
                json.dumps({
                    "mcpServers": {
                        "allowlisted": {
                            "command": "/bin/true",
                            "allowedTools": ["read_file"],
                        },
                        "denylisted": {
                            "command": "/bin/true",
                            "disabledTools": ["delete_file"],
                        },
                        "basic-auth-http": {
                            "url": "https://mcp.example.invalid/basic",
                            "headers": {"Authorization": f"Basic {sentinel_val}"},
                        },
                    }
                }),
                encoding="utf-8",
            )
            proc = _run_cli(
                "migrate", "--source", "cursor", "--target", "mistral-vibe",
                "--workspace", str(ws), "--home", str(home),
                "--scope", "project", "--redact-secrets",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            acts = {a["id"]: a for a in json.loads(proc.stdout)["actions"] if a["category"] == "mcp"}
            self.assertEqual(acts["allowlisted"]["outcome"], "deferred")
            self.assertEqual(acts["denylisted"]["outcome"], "migrated")
            self.assertEqual(acts["basic-auth-http"]["outcome"], "migrated")

            vibe_toml = ws / ".vibe" / "config.toml"
            parsed = tomllib.loads(vibe_toml.read_text(encoding="utf-8"))
            by_name = {e["name"]: e for e in parsed["mcp_servers"]}
            self.assertEqual(by_name["denylisted"]["disabled_tools"], ["delete_file"])
            self.assertEqual(by_name["basic-auth-http"]["auth"]["api_key_format"], "{token}")

            # Track the 100%-redacted .vibe/config.toml in Git and add a second benign server -> must NOT false-refuse
            subprocess.run(["git", "init", "-q"], cwd=ws, check=True)
            subprocess.run(["git", "add", ".vibe/config.toml"], cwd=ws, check=True)
            (ws / ".cursor" / "mcp.json").write_text(
                json.dumps({
                    "mcpServers": {
                        "denylisted": {"command": "/bin/true", "disabledTools": ["delete_file"]},
                        "basic-auth-http": {"url": "https://mcp.example.invalid/basic", "headers": {"Authorization": f"Basic {sentinel_val}"}},
                        "extra-benign": {"command": "/bin/true", "args": ["--ok"]},
                    }
                }),
                encoding="utf-8",
            )
            proc2 = _run_cli(
                "migrate", "--source", "cursor", "--target", "mistral-vibe",
                "--workspace", str(ws), "--home", str(home),
                "--scope", "project", "--redact-secrets",
            )
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            acts2 = {a["id"]: a for a in json.loads(proc2.stdout)["actions"] if a["category"] == "mcp"}
            self.assertEqual(acts2["denylisted"]["outcome"], "noop")
            self.assertEqual(acts2["basic-auth-http"]["outcome"], "noop")
            self.assertEqual(acts2["extra-benign"]["outcome"], "migrated")

            # Legacy [mcp_servers.old] table layout returns clean conflict (not unhandled TOMLDecodeError)
            vibe_toml.write_text('[mcp_servers.old]\ncommand = "/bin/true"\n', encoding="utf-8")
            proc3 = _run_cli(
                "migrate", "--source", "cursor", "--target", "mistral-vibe",
                "--workspace", str(ws), "--home", str(home),
                "--scope", "project", "--redact-secrets",
            )
            self.assertEqual(proc3.returncode, 0, proc3.stderr)
            acts3 = [a for a in json.loads(proc3.stdout)["actions"] if a["category"] == "mcp"]
            self.assertTrue(acts3 and all(a["outcome"] == "conflict" and a["reason"] == "incompatible_toml_mcp_layout" for a in acts3))

    def test_opencode_url_and_args_placeholders_idempotent_and_reverse_migrate_cleanly(self) -> None:
        sentinel_val = "SENTINEL_OC_URL_77889900"
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            home = Path(tmp) / "home"
            (ws / ".cursor").mkdir(parents=True)
            home.mkdir()
            (ws / ".cursor" / "mcp.json").write_text(
                json.dumps({
                    "mcpServers": {
                        "url-tok": {"url": f"https://mcp.example.invalid/api?token={sentinel_val}"},
                        "arg-tok": {"command": "/bin/true", "args": [f"--token={sentinel_val}"]},
                    }
                }),
                encoding="utf-8",
            )
            p1 = _run_cli(
                "migrate", "--source", "cursor", "--target", "opencode",
                "--workspace", str(ws), "--home", str(home),
                "--scope", "project", "--redact-secrets",
            )
            self.assertEqual(p1.returncode, 0, p1.stderr)
            oc_doc = json.loads((ws / "opencode.json").read_text(encoding="utf-8"))
            self.assertIn("{env:TOKEN}", oc_doc["mcp"]["url-tok"]["url"])
            self.assertIn("{env:TOKEN}", oc_doc["mcp"]["arg-tok"]["command"][1])

            # Repeat run must be noop (not false conflict)
            p2 = _run_cli(
                "migrate", "--source", "cursor", "--target", "opencode",
                "--workspace", str(ws), "--home", str(home),
                "--scope", "project", "--redact-secrets",
            )
            self.assertEqual(p2.returncode, 0, p2.stderr)
            acts2 = [a for a in json.loads(p2.stdout)["actions"] if a["category"] == "mcp"]
            self.assertTrue(acts2 and all(a["outcome"] == "noop" for a in acts2), acts2)

            # Reverse migrate opencode -> claude-code converts {env:TOKEN} back to ${TOKEN}
            p3 = _run_cli(
                "migrate", "--source", "opencode", "--target", "claude-code",
                "--workspace", str(ws), "--home", str(home),
                "--scope", "project", "--redact-secrets",
            )
            self.assertEqual(p3.returncode, 0, p3.stderr)
            claude_doc = json.loads((ws / ".mcp.json").read_text(encoding="utf-8"))
            self.assertIn("${TOKEN}", claude_doc["mcpServers"]["url-tok"]["url"])
            self.assertNotIn("{env:TOKEN}", claude_doc["mcpServers"]["url-tok"]["url"])
            self.assertIn("${TOKEN}", claude_doc["mcpServers"]["arg-tok"]["args"][0])


class PyPiPublishAndPep639ContractTests(unittest.TestCase):
    def test_pyproject_uses_pep639_spdx_license_and_publish_workflow_is_sha_pinned(self) -> None:
        pyproj = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(pyproj["project"]["license"], "MIT")
        self.assertEqual(pyproj["project"]["license-files"], ["LICENSE"])
        self.assertFalse(any("License ::" in c for c in pyproj["project"].get("classifiers", [])))

        pub = (ROOT / ".github" / "workflows" / "publish.yml").read_text(encoding="utf-8")
        self.assertIn("environment: pypi", pub)
        self.assertIn("id-token: write", pub)
        self.assertIn("pypa/gh-action-pypi-publish@7245906fb61fa33a13554f9d5fb856fe61758086", pub)
        self.assertIn("twine check --strict dist/*", pub)
        self.assertIn("persist-credentials: false", pub)


if __name__ == "__main__":
    unittest.main()
