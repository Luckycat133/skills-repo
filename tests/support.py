"""Shared test helpers and temporary workspace/home fixtures for offline test suites."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "agent-skills-setup"
SCRIPT = SKILL / "scripts" / "migrate_context.py"

_PRODUCT_ENV_OVERRIDES = (
    "CLAUDE_CONFIG_DIR",
    "CODEX_HOME",
    "KIMI_CODE_HOME",
    "ANTIGRAVITY_SKILLS_DIR",
    "CODEBUDDY_CONFIG_DIR",
    "CLINE_MCP_SETTINGS_PATH",
)


def run_raw(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    merged_env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    if env:
        merged_env.update(env)
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=merged_env,
        check=False,
    )


def run_cli(*args: str, env: dict[str, str] | None = None) -> tuple[int, dict[str, Any], str]:
    proc = run_raw(*args, env=env)
    data = json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else {}
    return proc.returncode, data, proc.stderr


def load_script_module(module_name: str = "migrate_context_test") -> Any:
    spec = importlib.util.spec_from_file_location(module_name, SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = mod
    spec.loader.exec_module(mod)
    return mod


def write_text_or_json(path: Path, content: str | dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = content if isinstance(content, str) else json.dumps(content, indent=2, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


class WorkspaceTestCase(unittest.TestCase):
    """Isolated temporary root with clean home/workspace directories and env overrides cleared."""

    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.home = self.root / "home"
        self.work = self.root / "work"
        self.ws = self.work
        self.workspace = self.work
        self.home.mkdir()
        self.work.mkdir()
        self.env = dict(
            os.environ,
            HOME=str(self.home),
            USERPROFILE=str(self.home),
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONUTF8="1",
        )
        for var in _PRODUCT_ENV_OVERRIDES:
            self.env.pop(var, None)

    def write(self, path_or_rel: Path | str, content: str | dict[str, Any]) -> Path:
        target = path_or_rel if isinstance(path_or_rel, Path) else (self.work / path_or_rel)
        return write_text_or_json(target, content)

    def run_cli(
        self, command: str, *args: str, workspace: Path | None = None, home: Path | None = None, code: int = 0,
    ) -> dict[str, Any]:
        actual, payload, stderr = run_cli(
            command,
            "--home", str(home or self.home),
            "--workspace", str(workspace or self.work),
            *args,
            env=self.env,
        )
        self.assertEqual(actual, code, (payload, stderr))
        return payload
