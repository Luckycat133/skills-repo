from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from support import load_script_module

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "skills/agent-skills-setup/scripts"


def _load(name: str):
    if name == "migrate_context":
        return load_script_module()
    path = SCRIPTS_DIR / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"decomp_{name}", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class MigrateContextDecompositionTests(unittest.TestCase):
    def test_sibling_modules_exist_and_import(self) -> None:
        fs_mod = _load("mc_fs_safety")
        parsers_mod = _load("mc_parsers")
        disc_mod = _load("mc_discovery")
        self.assertTrue(hasattr(fs_mod, "SafetyRefusalError"))
        self.assertTrue(hasattr(parsers_mod, "normalize_mcp_entry"))
        self.assertTrue(hasattr(disc_mod, "ProfilePaths"))

    def test_migrate_context_reexports_sibling_symbols(self) -> None:
        mc = _load("migrate_context")
        for sym in (
            "SafetyRefusalError",
            "BackupManager",
            "validate_contained",
            "atomic_write_bytes",
            "NormalizedMcp",
            "normalize_mcp_entry",
            "parse_frontmatter",
            "load_jsonc",
            "ProfilePaths",
            "DiscoveredRule",
            "DiscoveredSkill",
            "DiscoveredDocItem",
            "DiscoveredEnvFile",
            "ProfileInventory",
        ):
            self.assertTrue(hasattr(mc, sym), f"missing re-export: {sym}")

    def test_package_skill_declares_siblings(self) -> None:
        spec = importlib.util.spec_from_file_location("pkg_skill", ROOT / "scripts/package_skill.py")
        assert spec is not None and spec.loader is not None
        pkg = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pkg)
        self.assertEqual(
            pkg.SIBLING_SCRIPT_REL_PATHS,
            frozenset({
                'scripts/mc_discovery.py',
                'scripts/mc_fs_safety.py',
                'scripts/mc_mcp_serialize.py',
                'scripts/mc_parsers.py',
                'scripts/mc_rt_bundle_crypto.py',
                'scripts/mc_rt_bundle_io.py',
                'scripts/mc_rt_cli.py',
                'scripts/mc_rt_constants.py',
                'scripts/mc_rt_doc_apply.py',
                'scripts/mc_rt_doctor.py',
                'scripts/mc_rt_fs_locks.py',
                'scripts/mc_rt_inventory.py',
                'scripts/mc_rt_mcp_apply.py',
                'scripts/mc_rt_profiles.py',
                'scripts/mc_rt_redaction.py',
                'scripts/mc_rt_rule_apply.py',
                'scripts/mc_rt_rules_scan.py',
                'scripts/mc_workflows.py',
                'scripts/mc_workflows_bundle.py',
                'scripts/mc_workflows_ops.py',
                'scripts/mc_writers.py',
                'scripts/mc_writers_sync.py',
                'scripts/mc_writers_targets.py',
            }),
        )

    def test_monkeypatch_propagation_and_reexports(self) -> None:
        mc = _load("migrate_context")
        fs_mod = sys.modules.get("mc_fs_safety") or _load("mc_fs_safety")
        parsers_mod = sys.modules.get("mc_parsers") or _load("mc_parsers")
        disc_mod = sys.modules.get("mc_discovery") or _load("mc_discovery")

        self.assertIs(mc.SafetyRefusalError, fs_mod.SafetyRefusalError)
        self.assertIs(mc.normalize_mcp_entry, parsers_mod.normalize_mcp_entry)
        self.assertIs(mc.ProfilePaths, disc_mod.ProfilePaths)

        original_validate = mc.validate_contained
        calls = []

        def wrapped_validate(*args, **kwargs):
            calls.append((args, kwargs))
            return original_validate(*args, **kwargs)

        mc.validate_contained = wrapped_validate
        try:
            self.assertIs(mc.validate_contained, wrapped_validate)
            with self.assertRaises(mc.SafetyRefusalError):
                mc.validate_contained(Path("/tmp/outside"), Path("/tmp/inside"))
            self.assertEqual(len(calls), 1)
        finally:
            mc.validate_contained = original_validate

        writers_path = SCRIPTS_DIR / "mc_writers.py"
        if writers_path.is_file():
            writers_mod = _load("mc_writers")
            self.assertTrue(hasattr(writers_mod, "write_managed_file"))

    def test_monkeypatch_overrides_write_managed_file_and_apply_rule_to_target(self) -> None:
        mc = _load("migrate_context")
        writers_mod = sys.modules.get("mc_writers") or _load("mc_writers")

        orig_mc_write = mc.write_managed_file
        orig_writers_write = writers_mod.write_managed_file
        orig_mc_apply = mc.apply_rule_to_target
        orig_writers_apply = writers_mod.apply_rule_to_target

        write_calls: list[Path] = []
        apply_calls: list[str] = []

        def fake_write_managed_file(dst, data, **kwargs):
            write_calls.append(Path(dst))
            return None

        def fake_apply_rule_to_target(rule, tpp, **kwargs):
            apply_calls.append(getattr(rule, "slug", str(rule)))
            return {"category": "instructions", "item": getattr(rule, "slug", "rule"), "outcome": "migrated"}

        mc.write_managed_file = fake_write_managed_file
        writers_mod.write_managed_file = fake_write_managed_file
        mc.apply_rule_to_target = fake_apply_rule_to_target
        writers_mod.apply_rule_to_target = fake_apply_rule_to_target
        try:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                backups = mc.BackupManager(None, root, root, dry_run=False)
                warnings: list[dict] = []
                dst_env = root / ".env"
                mc.write_managed_file(
                    dst_env,
                    b"FOO=bar\n",
                    has_secrets=False,
                    allow_git_tracked_secrets=False,
                    auth_root=root,
                    backups=backups,
                    warnings=warnings,
                    dry_run=False,
                )
                self.assertEqual(write_calls, [dst_env])

                rule = mc.DiscoveredRule(
                    slug="sample",
                    scope="project",
                    kind="rule",
                    body="body",
                    globs=[],
                    description="desc",
                    source_path=root / "sample.mdc",
                    source_profile="cursor",
                )
                tpp = mc._make_profile_paths("claude-code", root, root)
                res = mc.apply_rule_to_target(
                    rule,
                    tpp,
                    workspace=root,
                    home=root,
                    allow_broaden_scope=False,
                    backups=backups,
                    warnings=warnings,
                    dry_run=False,
                )
                self.assertEqual(apply_calls, ["sample"])
                self.assertEqual(res["outcome"], "migrated")
        finally:
            mc.write_managed_file = orig_mc_write
            writers_mod.write_managed_file = orig_writers_write
            mc.apply_rule_to_target = orig_mc_apply
            writers_mod.apply_rule_to_target = orig_writers_apply

    def test_git_state_fingerprint_invalidates_subdir_gitignore_and_exclude(self) -> None:
        fs_mod = _load("mc_fs_safety")
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo"
            sub = repo / "pkg"
            sub.mkdir(parents=True)
            target = sub / "gen.txt"
            target.write_text("data\n", encoding="utf-8")

            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            self.assertEqual(fs_mod.git_path_status(target), "untracked-unignored")

            sub_gi = sub / ".gitignore"
            sub_gi.write_text("gen.txt\n", encoding="utf-8")
            os.utime(sub_gi, ns=(2_000_000_000_000_000_000, 2_000_000_000_000_000_000))
            self.assertEqual(fs_mod.git_path_status(target), "ignored")

            sub_gi.unlink()
            exclude_file = repo / ".git" / "info" / "exclude"
            exclude_file.parent.mkdir(parents=True, exist_ok=True)
            exclude_file.write_text("pkg/gen.txt\n", encoding="utf-8")
            os.utime(exclude_file, ns=(3_000_000_000_000_000_000, 3_000_000_000_000_000_000))
            self.assertEqual(fs_mod.git_path_status(target), "ignored")

    def test_package_files_includes_sibling_scripts(self) -> None:
        spec = importlib.util.spec_from_file_location("pkg_skill_files", ROOT / "scripts/package_skill.py")
        assert spec is not None and spec.loader is not None
        pkg = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pkg)
        existing_siblings = {
            rel for rel in pkg.SIBLING_SCRIPT_REL_PATHS
            if (pkg.SKILL / rel).is_file()
        }
        self.assertIn("scripts/mc_fs_safety.py", existing_siblings)
        self.assertIn("scripts/mc_writers.py", existing_siblings)

    def test_sibling_script_rel_paths_matches_mc_modules(self) -> None:
        spec = importlib.util.spec_from_file_location("pkg_skill_drift", ROOT / "scripts/package_skill.py")
        assert spec is not None and spec.loader is not None
        pkg = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pkg)
        actual_mc_modules = {
            f"scripts/{p.name}"
            for p in (pkg.SKILL / "scripts").glob("mc_*.py")
            if p.is_file()
        }
        self.assertEqual(pkg.SIBLING_SCRIPT_REL_PATHS, actual_mc_modules)

    def test_pending_transfer_exdev_fallback_and_collision_safety(self) -> None:
        wf = _load("mc_workflows")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out_dir = root / "transfer-out"
            with wf._pending_transfer(out_dir, dry_run=False) as pending:
                (pending / "manifest.json").write_text("{}", encoding="utf-8")
            self.assertTrue((out_dir / "manifest.json").is_file())

            # Destination collision raises SafetyRefusalError
            with self.assertRaises(wf.SafetyRefusalError) as ctx:
                with wf._pending_transfer(out_dir, dry_run=False) as pending:
                    (pending / "manifest.json").write_text("{}", encoding="utf-8")
            self.assertEqual(ctx.exception.code, "output_already_exists")

            # EXDEV fallback copies and moves safely
            import errno
            exdev_out = root / "transfer-exdev"
            orig_rename = os.rename
            calls = {"n": 0}

            def fake_rename(src, dst):
                calls["n"] += 1
                if calls["n"] == 1:
                    raise OSError(errno.EXDEV, "Invalid cross-device link")
                return orig_rename(src, dst)

            os.rename = fake_rename
            try:
                with wf._pending_transfer(exdev_out, dry_run=False) as pending:
                    (pending / "manifest.json").write_text("{\"ok\":true}", encoding="utf-8")
            finally:
                os.rename = orig_rename
            self.assertTrue((exdev_out / "manifest.json").is_file())

    def test_load_and_verify_bundle_size_and_schema_checks(self) -> None:
        wf = _load("mc_workflows")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bundle = root / "bundle"
            bundle.mkdir()
            (bundle / "manifest.json").write_text('{"schema_version": 2, "entries": []}', encoding="utf-8")
            with self.assertRaises(wf.SafetyRefusalError) as ctx:
                wf._load_and_verify_bundle(str(bundle))
            self.assertEqual(ctx.exception.code, "unsupported_manifest_schema")

            orig_max = wf._MAX_MANIFEST_JSON_BYTES
            wf._MAX_MANIFEST_JSON_BYTES = 10
            try:
                with self.assertRaises(wf.SafetyRefusalError) as ctx2:
                    wf._load_and_verify_bundle(str(bundle))
                self.assertEqual(ctx2.exception.code, "manifest_too_large")
            finally:
                wf._MAX_MANIFEST_JSON_BYTES = orig_max

    def test_load_and_verify_bundle_rejects_symlink_escape_and_accepts_contained_bundle(self) -> None:
        wf = _load("mc_workflows")
        fs_mod = _load("mc_fs_safety")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            outside = root / "outside.txt"
            outside.write_text("secret\n", encoding="utf-8")

            bundle = root / "bundle"
            (bundle / "files/cursor/project/instructions").mkdir(parents=True)
            payload = b"rule body\n"
            import hashlib
            digest = hashlib.sha256(payload).hexdigest()
            rel = "files/cursor/project/instructions/00-r-r.md"
            manifest = {
                "schema_version": 1,
                "entries": [{
                    "bundle_path": rel,
                    "profile": "cursor",
                    "category": "instructions",
                    "scope": "project",
                    "id": "r",
                    "sha256": digest,
                }],
            }
            import json
            (bundle / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

            # Symlinked payload escaping bundle is rejected.
            (bundle / rel).symlink_to(outside)
            with self.assertRaises(wf.SafetyRefusalError) as ctx:
                wf._load_and_verify_bundle(str(bundle))
            self.assertEqual(ctx.exception.code, "symlink_escape")

            # Replacing with an ordinary contained file succeeds.
            (bundle / rel).unlink()
            (bundle / rel).write_bytes(payload)
            _, _, entries, verified = wf._load_and_verify_bundle(str(bundle))
            self.assertEqual(len(entries), 1)
            self.assertEqual(verified[rel], payload)

            # Real containment check on fs_safety.
            inside_file = bundle / "manifest.json"
            fs_mod.validate_contained(inside_file, bundle, "manifest")
            with self.assertRaises(fs_mod.SafetyRefusalError):
                fs_mod.validate_contained(outside, bundle, "outside")

    def test_mc_prefers_most_recently_loaded_migrate_context(self) -> None:
        writers_mod = _load("mc_writers")
        workflows_mod = _load("mc_workflows")
        mc_path = SCRIPTS_DIR / "migrate_context.py"
        mod_name = "mc_dynamic_latest_test"
        spec = importlib.util.spec_from_file_location(mod_name, mc_path)
        assert spec is not None and spec.loader is not None
        fresh_mc = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = fresh_mc
        try:
            spec.loader.exec_module(fresh_mc)
            self.assertIs(writers_mod._mc(), fresh_mc)
            self.assertIs(workflows_mod._mc(), fresh_mc)
        finally:
            sys.modules.pop(mod_name, None)


if __name__ == "__main__":
    unittest.main()
