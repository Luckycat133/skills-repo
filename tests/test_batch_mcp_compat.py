"""Offline regression coverage for MCP configuration migration and transfer."""
from __future__ import annotations

import json
import tomllib
import unittest

from support import WorkspaceTestCase, write_text_or_json


class BatchMcpCompat(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        self.source = self.work
        self.dest = self.root / "dest"
        self.dest.mkdir()

    def write(self, relative, value):
        return write_text_or_json(self.source / relative, value)

    def cli(self, command, *arguments, workspace=None, code=0):
        return self.run_cli(command, *arguments, workspace=workspace or self.source, code=code)

    def transfer(self, profile, strict=True, code=0):
        bundle = self.root / "transfer"
        self.cli("export-device", "--profiles", profile, "--scope", "project", "--categories", "mcp", "--output", str(bundle))
        return self.cli("import-device", "--input", str(bundle), "--target", "same",
                        *(("--strict-conflicts",) if strict else ()), workspace=self.dest, code=code)

    def test_explicit_sse_round_trip_does_not_guess_from_the_url(self):
        self.write(".mcp.json", {"mcpServers": {
            "events": {"type": "sse", "url": "https://example.invalid/events"},
            "stream": {"type": "http", "url": "https://example.invalid/sse"},
        }})
        self.transfer("claude-code")
        decoded = json.loads((self.dest / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
        self.assertEqual(decoded["events"]["type"], "sse")
        self.assertEqual(decoded["stream"]["type"], "http")

    def test_codex_retains_independent_timeouts(self):
        self.write(".codex/config.toml", '[mcp_servers.demo]\ncommand = "fixture"\n'
                   'startup_timeout_sec = 120\ntool_timeout_sec = 300.5\n')
        self.transfer("codex")
        server = tomllib.loads((self.dest / ".codex/config.toml").read_text(encoding="utf-8"))["mcp_servers"]["demo"]
        self.assertEqual(server["startup_timeout_sec"], 120)
        self.assertEqual(server["tool_timeout_sec"], 300.5)

    def test_vscode_argument_and_url_interpolation_and_header_idempotence(self):
        self.write(".cursor/mcp.json", {"mcpServers": {
            "web": {"url": "https://${MCP_HOST}/mcp", "headers": {"Authorization": "Bearer synthetic-fixture"}},
            "local": {"command": "fixture", "args": ["--token", "fixture-only", "--path=${TEST_PATH}"]},
        }})
        args = ("--source", "cursor", "--target", "vscode", "--scope", "project",
                "--categories", "mcp", "--redact-secrets", "--strict-conflicts")
        self.cli("migrate", *args)
        file = self.source / ".vscode/mcp.json"
        before = file.read_bytes()
        servers = json.loads(before)["servers"]
        self.assertEqual(servers["web"]["url"], "https://${env:MCP_HOST}/mcp")
        self.assertEqual(servers["web"]["headers"]["Authorization"], "Bearer ${env:WEB_AUTHORIZATION}")
        self.assertEqual(servers["local"]["args"], ["--token", "${env:TOKEN}", "--path=${env:TEST_PATH}"])
        self.assertEqual(self.cli("migrate", *args)["summary"]["noop"], 2)
        self.assertEqual(file.read_bytes(), before)

    def test_transfer_defers_vscode_inputs_instead_of_installing_dangling_references(self):
        self.write(".vscode/mcp.json", {"inputs": [{"id": "fixture", "type": "promptString", "password": True}],
                   "servers": {"tool": {"type": "stdio", "command": "fixture", "args": ["${input:fixture}"]}}})
        report = self.transfer("vscode", code=3)
        self.assertEqual(report["summary"]["deferred"], 1)
        self.assertFalse((self.dest / ".vscode/mcp.json").exists())

    def test_transfer_defers_absolute_cwd_without_changing_destination(self):
        self.write(".cursor/mcp.json", {"mcpServers": {"local": {
            "command": "fixture", "cwd": str(self.source / "sub"),
        }}})
        report = self.transfer("cursor", code=3)
        self.assertEqual(report["summary"]["deferred"], 1)
        self.assertFalse((self.dest / ".cursor/mcp.json").exists())

    def test_opencode_keeps_local_mcp_working_directories(self):
        self.write(".cursor/mcp.json", {"mcpServers": {
            "absolute": {"command": "fixture", "cwd": str(self.source / "backend")},
            "relative": {"command": "fixture", "cwd": "backend/tools"},
            "dynamic": {"command": "fixture", "cwd": "${workspaceFolder}/backend"},
        }})
        args = ("--source", "cursor", "--target", "opencode", "--scope", "project",
                "--categories", "mcp", "--strict-conflicts")
        for nested in (False, True):
            with self.subTest(nested=nested):
                config = self.write("opencode.json", {"mcp": {"servers": {}} if nested else {}})
                self.assertEqual(self.cli("migrate", *args, code=3)["summary"]["migrated"], 1)
                servers = json.loads(config.read_text(encoding="utf-8"))["mcp"]
                if nested:
                    servers = servers["servers"]
                self.assertEqual(servers["absolute"]["cwd"], str(self.source / "backend"))
                self.assertEqual(list(servers), ["absolute"])
                self.assertEqual(self.cli("migrate", *args, code=3)["summary"]["noop"], 1)

    def test_opencode_transfer_preserves_native_workspace_relative_cwd(self):
        self.write("opencode.json", {"mcp": {"servers": {
            "relative": {"type": "local", "command": ["fixture"], "cwd": "backend/tools"},
        }}})
        self.transfer("opencode")
        server = json.loads((self.dest / "opencode.json").read_text(encoding="utf-8"))["mcp"]["relative"]
        self.assertEqual(server["cwd"], "backend/tools")

    def test_zed_defers_explicit_mcp_working_directory_without_writing(self):
        source = self.write(".cursor/mcp.json", {"mcpServers": {
            "dependent": {"command": "fixture", "cwd": "backend/tools"},
        }})
        target = self.write(".zed/settings.json", '// existing\n{"theme":"fixture"}\n')
        before = target.read_bytes()
        args = ("--source", "cursor", "--target", "zed", "--scope", "project",
                "--categories", "mcp", "--strict-conflicts")
        result = self.cli("migrate", *args, code=3)
        self.assertEqual(result["summary"]["deferred"], 1)
        self.assertIn("working directory", result["actions"][0]["reason"])
        self.assertEqual(target.read_bytes(), before)
        self.assertEqual(result["backups"], [])
        doc = json.loads(source.read_text(encoding="utf-8"))
        doc["mcpServers"]["ordinary"] = {"command": "fixture"}
        source.write_text(json.dumps(doc), encoding="utf-8")
        result = self.cli("migrate", *args, code=3)
        self.assertEqual(result["summary"]["migrated"], 1)
        self.assertEqual(result["summary"]["deferred"], 1)
        config = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(list(config["context_servers"]), ["ordinary"])
        self.assertEqual(config["theme"], "fixture")

    def test_patch_mcp_uses_requested_nested_toml_table_and_is_idempotent(self):
        src = self.write("mcp.json", {"mcpServers": {"demo": {"command": "fixture", "env": {"MODE": "offline"}}}})
        dst = self.write("config.toml", "[settings]\nkeep = true\n")
        args = ("--src-file", str(src), "--dst-file", str(dst), "--dst-key-path", "/clients/local.set")
        self.cli("patch-mcp", *args)
        before = dst.read_bytes()
        result = tomllib.loads(before.decode("utf-8"))
        self.assertEqual(result["clients"]["local.set"]["demo"]["env"], {"MODE": "offline"})
        self.assertTrue(result["settings"]["keep"])
        self.assertEqual(self.cli("patch-mcp", *args)["actions"][0]["outcome"], "noop")
        self.assertEqual(dst.read_bytes(), before)

    def test_patch_mcp_refuses_existing_nonobject_json_root_or_key_path(self):
        src = self.write("mcp.json", {"mcpServers": {"demo": {"command": "fixture"}}})
        src_before = src.read_bytes()
        cases = (
            ('[{"theme":"dark"}]\n', None, "target_json_root_not_object"),
            ("null\n", None, "target_json_root_not_object"),
            ('// keep this\n{"theme":"dark","mcpServers":[{"name":"older"}]}\n',
             None, "target_mcp_key_path_not_object"),
            ('{"clients":{"local/x":["keep"],"other":{"theme":"dark"}}}\n',
             "/clients/local~1x/mcpServers", "target_mcp_key_path_not_object"),
        )
        for index, (text, key_path, reason) in enumerate(cases):
            for flags, code in (((), 0), (("--strict-conflicts",), 3),
                                (("--strict-conflicts", "--dry-run"), 3)):
                with self.subTest(index=index, flags=flags):
                    dst = self.write("target.jsonc", text)
                    backup = self.root / "no-backup"
                    key_args = ("--dst-key-path", key_path) if key_path else ()
                    report = self.cli("patch-mcp", "--src-file", str(src), "--dst-file", str(dst),
                                      "--backup-dir", str(backup), *key_args, *flags, code=code)
                    self.assertEqual(report["totals"]["by_category"]["mcp"], {"conflict": 1})
                    self.assertEqual(report["conflicts"][0]["reason"], reason)
                    self.assertEqual(report["backups"], [])
                    self.assertFalse(backup.exists())
                    self.assertEqual(dst.read_bytes(), text.encode("utf-8"))
        self.assertEqual(src.read_bytes(), src_before)

    def test_patch_mcp_keeps_conflicting_values_while_merging_other_servers(self):
        src = self.write("mcp.json", {"mcpServers": {
            "disabled": {"command": "fixture"}, "owned": {"command": "different-fixture"},
            "new": {"command": "new-fixture"},
        }})
        original = {"theme": "ink", "mcpServers": {
            "disabled": False, "owned": {"command": "original-fixture"}, "other": {"command": "keep-fixture"},
        }}
        for index, (flags, code) in enumerate((((), 0), (("--strict-conflicts",), 3),
                                               (("--strict-conflicts", "--dry-run"), 3))):
            with self.subTest(flags=flags):
                dst = self.write(f"target-{index}.json", original)
                before = dst.read_bytes()
                backup = self.root / f"backup-{index}"
                options = ("--src-file", str(src), "--dst-file", str(dst), "--backup-dir", str(backup))
                report = self.cli("patch-mcp", *options, *flags, code=code)
                self.assertEqual(report["totals"]["by_category"]["mcp"], {"conflict": 2, "migrated": 1})
                reasons = {result["id"]: result["reason"] for result in report["conflicts"]}
                self.assertEqual(reasons, {"disabled": "existing_target_server_not_object",
                                           "owned": "existing_target_server_differs"})
                if "--dry-run" in flags:
                    self.assertEqual(dst.read_bytes(), before)
                    self.assertFalse(backup.exists())
                else:
                    result = json.loads(dst.read_bytes())
                    self.assertEqual(result["theme"], original["theme"])
                    expected = dict(original["mcpServers"], new={"command": "new-fixture"})
                    self.assertEqual(result["mcpServers"], expected)
                    self.assertEqual(report["backups"], [str(backup / "workspace" / dst.name)])
                    self.assertEqual((backup / "workspace" / dst.name).read_bytes(), before)
                    changed = dst.read_bytes()
                    again = self.cli("patch-mcp", *options, *flags, code=code)
                    self.assertEqual(again["totals"]["by_category"]["mcp"], {"conflict": 2, "noop": 1})
                    self.assertEqual(again["backups"], [])
                    self.assertEqual(dst.read_bytes(), changed)

    def test_patch_mcp_creates_missing_object_and_reuses_its_existing_servers(self):
        src = self.write("mcp.json", {"mcpServers": {"demo": {"command": "fixture"}}})
        dst = self.write("target.json", {"clients": {"local.set": {"theme": "ink"}, "other": False}})
        options = ("--src-file", str(src), "--dst-file", str(dst), "--dst-key-path", "/clients/local.set/mcpServers")
        self.assertEqual(self.cli("patch-mcp", *options)["totals"]["by_category"]["mcp"], {"migrated": 1})
        after = dst.read_bytes()
        clients = json.loads(after)["clients"]
        self.assertEqual(clients, {"local.set": {"theme": "ink", "mcpServers": {"demo": {"command": "fixture"}}},
                                   "other": False})
        self.assertEqual(self.cli("patch-mcp", *options)["totals"]["by_category"]["mcp"], {"noop": 1})
        self.assertEqual(dst.read_bytes(), after)


if __name__ == "__main__":
    unittest.main()
