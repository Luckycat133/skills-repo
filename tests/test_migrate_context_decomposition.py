from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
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
            frozenset({"scripts/mc_fs_safety.py", "scripts/mc_parsers.py", "scripts/mc_discovery.py"}),
        )


if __name__ == "__main__":
    unittest.main()
