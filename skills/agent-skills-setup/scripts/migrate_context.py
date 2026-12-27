#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Migrate AI coding context and secrets without exposing values in reports or logs."""
from __future__ import annotations

import argparse  # noqa: F401
import contextlib  # noqa: F401
from dataclasses import dataclass, field  # noqa: F401
from datetime import date, datetime, time, timezone  # noqa: F401
from functools import cache, partial  # noqa: F401
gzip = __import__("gzip")  # noqa: F401
hashlib = __import__("hashlib")  # noqa: F401
hmac = __import__("hmac")  # noqa: F401
io = __import__("io")  # noqa: F401
import json  # noqa: E402, F401
import os  # noqa: E402, F401
from pathlib import Path, PurePosixPath, PureWindowsPath  # noqa: E402, F401
import re  # noqa: E402, F401
import shutil  # noqa: E402, F401
import stat  # noqa: E402, F401
import subprocess  # noqa: E402, F401
import sys  # noqa: E402, F401
import tarfile  # noqa: E402, F401
import tempfile  # noqa: E402, F401
import time as _time  # noqa: E402, F401
from typing import Any, Callable, Iterable  # noqa: E402, F401


def _ensure_python_311() -> None:
    if sys.version_info >= (3, 11) or os.environ.get("_MIGRATE_CONTEXT_REEXEC") == "1":
        return
    import shutil as _shutil

    py_names = ("python3.14", "python3.13", "python3.12", "python3.11")
    candidates = [found for name in (*py_names, "python3") if (found := _shutil.which(name))]
    for prefix in ("/opt/homebrew/bin", "/usr/local/bin", os.path.expanduser("~/.local/bin")):
        candidates.extend(
            p for name in py_names if os.path.isfile(p := os.path.join(prefix, name)) and os.access(p, os.X_OK)
        )
    seen = {os.path.realpath(sys.executable)}
    for cand in candidates:
        real = os.path.realpath(cand)
        if real in seen:
            continue
        seen.add(real)
        try:
            chk = subprocess.run(
                [cand, "-c", "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"],
                capture_output=True, check=False, timeout=5,
            )
            if chk.returncode == 0:
                os.execve(cand, [cand, *sys.argv], {**os.environ, "_MIGRATE_CONTEXT_REEXEC": "1"})
        except OSError:
            continue
    uv_bin = _shutil.which("uv") or os.path.expanduser("~/.local/bin/uv")
    if uv_bin and os.path.isfile(uv_bin) and os.access(uv_bin, os.X_OK):
        os.execve(
            uv_bin,
            [uv_bin, "run", "--no-project", "--python", ">=3.11", "python", *sys.argv],
            {**os.environ, "_MIGRATE_CONTEXT_REEXEC": "1"},
        )
    sys.stderr.write("[migrate_context] ERROR [python_version_too_old]: Python 3.11+ or uv is required (tomllib).\n")
    sys.stdout.write(json.dumps({
        "ok": False, "error": "python_version_too_old",
        "message": "Python 3.11+ or uv is required to run migrate_context.py.",
    }, indent=2) + "\n")
    raise SystemExit(2)


_ensure_python_311()

import importlib as _importlib  # noqa: E402, F401
import types as _types  # noqa: E402, F401


def _rebind_callable(val, ns, owner_mod_name):
    wrapped = getattr(val, "__wrapped__", None)
    if wrapped is not None and getattr(wrapped, "__module__", None) == owner_mod_name:
        rebound_inner = _rebind_callable(wrapped, ns, owner_mod_name)
        if isinstance(rebound_inner, _types.FunctionType):
            rebound_inner.__module__ = owner_mod_name
        code_names = getattr(getattr(val, "__code__", None), "co_names", ())
        if getattr(val, "__module__", "") == "contextlib" or "_GeneratorContextManager" in code_names:
            import contextlib as _cl
            res = _cl.contextmanager(rebound_inner)
            res.__module__ = owner_mod_name
            if getattr(res, "__wrapped__", None) is not None:
                res.__wrapped__.__module__ = owner_mod_name
            return res
        if hasattr(val, "cache_clear") and hasattr(val, "cache_info"):
            from functools import lru_cache as _lru
            res = _lru(maxsize=val.cache_info().maxsize)(rebound_inner)
            res.__module__ = owner_mod_name
            if getattr(res, "__wrapped__", None) is not None:
                res.__wrapped__.__module__ = owner_mod_name
            return res
        return rebound_inner
    if isinstance(val, _types.FunctionType) and val.__module__ == owner_mod_name:
        fn = _types.FunctionType(val.__code__, ns, val.__name__, val.__defaults__, val.__closure__)
        fn.__module__ = owner_mod_name
        fn.__kwdefaults__ = val.__kwdefaults__
        fn.__annotations__ = dict(getattr(val, "__annotations__", {}))
        fn.__doc__ = val.__doc__
        return fn
    if isinstance(val, type) and val.__module__ == owner_mod_name:
        cls_dict = {}
        for attr_k, attr_v in vars(val).items():
            if attr_k in ("__dict__", "__weakref__"):
                continue
            if isinstance(attr_v, _types.FunctionType) or getattr(attr_v, "__wrapped__", None) is not None:
                cls_dict[attr_k] = _rebind_callable(attr_v, ns, owner_mod_name)
            else:
                cls_dict[attr_k] = attr_v
        cloned_cls = type(val.__name__, val.__bases__, cls_dict)
        cloned_cls.__module__ = owner_mod_name
        return cloned_cls
    return val


def _bind_rt_module(mod_name: str) -> None:
    mod = _importlib.import_module(mod_name)
    ns = globals()
    for name, val in list(vars(mod).items()):
        if name.startswith("__"):
            continue
        if isinstance(val, _types.FunctionType) or getattr(val, "__wrapped__", None) is not None:
            rebound = _rebind_callable(val, ns, mod.__name__)
            ns[name] = rebound
        elif isinstance(val, type):
            ns[name] = _rebind_callable(val, ns, mod.__name__)
        else:
            if name not in ns:
                ns[name] = val

_RT_MODULES = (
    'mc_rt_constants',
    'mc_rt_fs_locks',
    'mc_rt_redaction',
    'mc_rt_profiles',
    'mc_rt_rules_scan',
    'mc_rt_inventory',
    'mc_rt_rule_apply',
    'mc_rt_mcp_apply',
    'mc_rt_doc_apply',
    'mc_rt_bundle_crypto',
    'mc_rt_bundle_io',
    'mc_rt_doctor',
    'mc_rt_cli',
)

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from mc_fs_safety import (  # noqa: E402, F401
    SafetyRefusalError,
    _GIT_WORKTREE_ROOT_CACHE,
    _SECRET_FINGERPRINT_KEY,
    atomic_write_bytes,
    secret_fingerprint as _fs_secret_fingerprint,
    sha256_prefix as _fs_sha256_prefix,
)
from mc_parsers import (  # noqa: E402, F401
    normalize_mcp_entry,
)
from mc_discovery import (  # noqa: E402, F401
    ProfilePaths,
)



D = chr(36)  # "$" placeholder prefix to keep template syntax intact
SCHEMA_VERSION = "0.19.0"
_O_BINARY = getattr(os, "O_BINARY", 0)

PROFILE_ALIASES: dict[str, str] = {
    "claude": "claude-code", "claude-code": "claude-code", "cursor": "cursor",
    "codex": "codex", "vscode": "vscode", "copilot": "copilot-cli",
    "copilot-app": "copilot-cli", "copilot-cli": "copilot-cli",
    "gemini": "gemini-cli", "gemini-cli": "gemini-cli", "antigravity": "antigravity",
    "windsurf": "windsurf", "codeium": "windsurf", "cline": "cline",
    "kilocode": "kilocode", "kilo": "kilocode", "zed": "zed", "opencode": "opencode",
    "kimi-code": "kimi-code", "kimiai": "kimi-code", "qwen-code": "qwen-code",
    "qwen": "qwen-code", "pi": "pi", "trae-cn": "trae-cn", "trae": "trae",
    "kiro": "kiro", "kiro-cli": "kiro", "junie": "junie",
    "codebuddy": "codebuddy", "tencent-codebuddy": "codebuddy",
    "codebuddy-ide": "codebuddy-ide", "tencent-codebuddy-ide": "codebuddy-ide",
    "qoder": "qoder", "qoder-cn": "qoder-cn", "tongyi-lingma": "qoder-cn", "lingma": "qoder-cn",
    "roo-code": "roo-code", "roo": "roo-code",
    "augment-code": "augment-code", "augment": "augment-code", "auggie": "augment-code",
    "factory-droid": "factory-droid", "droid": "factory-droid", "factory": "factory-droid",
    "continue": "continue", "amp": "amp", "sourcegraph-amp": "amp",
    "goose": "goose", "goose-cli": "goose",
    "devin": "devin", "warp": "warp", "openhands": "openhands", "aider": "aider",
    "comate": "comate", "baidu-comate": "comate", "baidu-comate-ide": "comate",
    "minimax-code": "minimax-code", "mistral-vibe": "mistral-vibe",
    "crush": "crush", "forge": "forge", "codely": "codely", "zcode": "zcode",
    "gitlab-duo": "gitlab-duo", "rovodev": "rovodev", "rovo-dev": "rovodev",
    "blackbox": "blackbox", "replit": "replit", "zencoder": "zencoder",
    "openclaw": "openclaw",
    "hermes": "hermes",
    "trae-work": "trae-work",
    "jetbrains-ai": "jetbrains-ai", "jetbrains-air": "jetbrains-ai",
    "ona": "ona", "gitpod": "ona",
    "codebuff": "codebuff", "freebuff": "codebuff",
    "amazon-q": "amazon-q",
    "firebase-studio": "firebase-studio",
    "ibm-bob": "ibm-bob",
    "letta-code": "letta-code",
}
CANONICAL_PROFILES = tuple(dict.fromkeys(PROFILE_ALIASES.values()))
ALL_CATEGORIES = (
    "instructions", "skills", "mcp", "commands", "agents", "hooks", "workflows",
    "plugins", "settings", "scripts", "manifests", "sidecars", "env_secrets", "memory",
)

SENSITIVE_KEY_RE = re.compile(
    r"(?:api[_-]?key|secret|token|password|passwd|pwd|auth|bearer|credential|"
    r"private[_-]?key|access[_-]?key|client[_-]?secret|dsn|connection[_-]?string|"
    r"database[_-]?url|postgres[_-]?url|mysql[_-]?url|redis[_-]?url|mongo[_-]?url|"
    r"webhook|cookie|session|pat\b)",
    re.IGNORECASE,
)
SECRET_VALUE_RE = re.compile(
    r"(?:^sk-[A-Za-z0-9_-]{8,}|^gh[pousr]_[A-Za-z0-9_]{8,}|^github_pat_[A-Za-z0-9_]{10,}|"
    r"^xox[baprs]-[A-Za-z0-9-]{8,}|^AIza[0-9A-Za-z_-]{16,}|^AKIA[0-9A-Z]{12,}|"
    r"^Bearer\s+(?!\$\{|\{env:[A-Za-z_][A-Za-z0-9_]*\})\S+|[a-zA-Z][a-zA-Z0-9+.-]*://[^/\s:@]+:[^/\s@]+@)"
)
PY_ENV_LOOKUP_RE = re.compile(
    r"""os\.(?:environ\[(['"])[A-Za-z_][A-Za-z0-9_]*\1\]|(?:getenv|environ\.get)\((['"])[A-Za-z_][A-Za-z0-9_]*\2\))"""
)
ENV_PLACEHOLDER_RE = re.compile(r"^(?:\$\{(?:env:)?|\{env:)([A-Za-z_][A-Za-z0-9_]*)\}$")
INPUT_PLACEHOLDER_RE = re.compile(r"^\$\{input:([A-Za-z0-9_.-]+)\}$")
BEARER_ENV_RE = re.compile(r"^Bearer\s+(?:\$\{(?:env:)?|\{env:)([A-Za-z_][A-Za-z0-9_]*)\}$", re.IGNORECASE)
URL_USERINFO_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s:@]+):([^/\s@]+)@(.*)$")
URL_QUERY_SECRET_RE = re.compile(r"([?&](?:token|api_key|apikey|key|secret|password|access_token)=)([^&#\s]+)", re.IGNORECASE)
ARG_SECRET_FLAG_RE = re.compile(r"--?(?:api[-_]?key|token|secret|password|auth[-_]?token|authorization|auth|header|headers)", re.IGNORECASE)
ARG_SECRET_RE = re.compile(
    r"^(--?(?:api[-_]?key|token|secret|password|auth[-_]?token|authorization|auth|header|headers)=)(.+)$",
    re.IGNORECASE,
)
HEADER_LITERAL_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*)[ \t]*:[ \t]*(\S.*)$")
HEADER_SECRET_KEYS = frozenset({
    "authorization", "proxy-authorization", "x-api-key", "api-key", "api_key",
    "access-token", "access_token", "auth-token", "auth_token", "token", "secret",
    "password", "credential", "cookie",
})
INLINE_SECRET_RE = re.compile(
    r"(?<![A-Za-z0-9_-])(?:sk-[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9_]{8,}|"
    r"github_pat_[A-Za-z0-9_]{10,}|xox[baprs]-[A-Za-z0-9-]{8,}|"
    r"AIza[0-9A-Za-z_-]{16,}|AKIA[0-9A-Z]{12,})(?![A-Za-z0-9_-])"
)
BEARER_LITERAL_RE = re.compile(r"\bBearer\s+(?!" + re.escape(D + "{") + r"|\{env:[A-Za-z_][A-Za-z0-9_]*\})[^\s'\"\x60]+")
SECTION_RE = re.compile(
    r"<!-- agent-skills-setup:begin id=([A-Za-z0-9_.:-]+) sha256=([0-9a-f]+) -->\n"
    r"(.*?)<!-- agent-skills-setup:end id=\1 -->\n?",
    re.DOTALL,
)

EXCLUDED_DIR_NAMES = frozenset({
    ".git", "node_modules", "__pycache__", "cache", "caches", "logs", "sessions",
    "chats", "conversations", "tasks", "checkpoints", "worktrees", "embeddings",
    "vector_store", "indexes", "browser_profile", "cookies",
})
EXCLUDED_FILE_NAMES = frozenset({
    "history.json", "history.jsonl", "state.vscdb", "state.vscdb.backup", "cookies.sqlite", "LOCK",
    ".aider.chat.history.md", ".aider.input.history",
})
EXCLUDED_SUFFIXES = (".db", ".sqlite", ".sqlite3", ".sqlite-wal", ".sqlite-shm", ".ldb", ".jsonl", ".log")
GRANT_KEYS = frozenset({"alwaysAllow", "autoApprove", "trust", "trusted", "approvedTools", "approval_policy"})
COMMAND_ENFORCEABLE_KEYS = frozenset({"allowed-tools"})
_VSCODE_DOC_SUFFIXES: dict[str, str] = {"commands": ".prompt.md", "agents": ".agent.md"}

for _rt_name in _RT_MODULES:
    _bind_rt_module(_rt_name)


if __name__ == "__main__":
    raise SystemExit(globals()["main"]())
