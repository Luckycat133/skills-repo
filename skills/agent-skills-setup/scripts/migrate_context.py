#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Migrate AI coding context and secrets without exposing values in reports or logs."""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import cache, partial
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import subprocess
import sys
from typing import Any, Iterable


def _ensure_python_311() -> None:
    if sys.version_info >= (3, 11) or os.environ.get("_MIGRATE_CONTEXT_REEXEC") == "1":
        return
    import shutil as _shutil
    candidates: list[str] = []
    for name in ("python3.13", "python3.12", "python3.11", "python3"):
        found = _shutil.which(name)
        if found:
            candidates.append(found)
    for prefix in ("/opt/homebrew/bin", "/usr/local/bin", os.path.expanduser("~/.local/bin")):
        for name in ("python3.13", "python3.12", "python3.11"):
            cand_path = os.path.join(prefix, name)
            if os.path.isfile(cand_path) and os.access(cand_path, os.X_OK):
                candidates.append(cand_path)
    seen: set[str] = set()
    for cand in candidates:
        real = os.path.realpath(cand)
        if real in seen or real == os.path.realpath(sys.executable):
            continue
        seen.add(real)
        try:
            chk = subprocess.run(
                [cand, "-c", "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"],
                capture_output=True, check=False, timeout=5,
            )
            if chk.returncode == 0:
                env = dict(os.environ)
                env["_MIGRATE_CONTEXT_REEXEC"] = "1"
                os.execve(cand, [cand, *sys.argv], env)
        except OSError:
            continue
    uv_bin = _shutil.which("uv") or os.path.expanduser("~/.local/bin/uv")
    if uv_bin and os.path.isfile(uv_bin) and os.access(uv_bin, os.X_OK):
        env = dict(os.environ)
        env["_MIGRATE_CONTEXT_REEXEC"] = "1"
        os.execve(uv_bin, [uv_bin, "run", "--no-project", "--python", ">=3.11", "python", *sys.argv], env)
    sys.stderr.write("[migrate_context] ERROR [python_version_too_old]: Python 3.11+ or uv is required (tomllib).\n")
    sys.stdout.write(json.dumps({
        "ok": False,
        "error": "python_version_too_old",
        "message": "Python 3.11+ or uv is required to run migrate_context.py.",
    }, indent=2) + "\n")
    raise SystemExit(2)


_ensure_python_311()
import tomllib

D = chr(36)  # "$" placeholder prefix to keep template syntax intact
SCHEMA_VERSION = "0.11.3"

PROFILE_ALIASES: dict[str, str] = {
    "claude": "claude-code", "claude-code": "claude-code", "cursor": "cursor",
    "codex": "codex", "vscode": "vscode", "copilot": "copilot-cli",
    "copilot-app": "copilot-cli", "copilot-cli": "copilot-cli",
    "gemini": "gemini-cli", "gemini-cli": "gemini-cli",
    "antigravity": "antigravity",
    "windsurf": "windsurf", "codeium": "windsurf", "cline": "cline",
    "kilocode": "kilocode", "kilo": "kilocode", "zed": "zed", "opencode": "opencode",
    "kimi-code": "kimi-code", "kimiai": "kimi-code", "qwen-code": "qwen-code",
    "qwen": "qwen-code", "pi": "pi",
    "trae-cn": "trae-cn", "trae": "trae",
    "kiro": "kiro", "kiro-cli": "kiro",
    "junie": "junie",
    "codebuddy": "codebuddy", "tencent-codebuddy": "codebuddy",
    "codebuddy-ide": "codebuddy-ide", "tencent-codebuddy-ide": "codebuddy-ide",
    "qoder": "qoder",
    "qoder-cn": "qoder-cn", "tongyi-lingma": "qoder-cn", "lingma": "qoder-cn",
    "roo-code": "roo-code", "roo": "roo-code",
    "augment-code": "augment-code", "augment": "augment-code", "auggie": "augment-code",
    "factory-droid": "factory-droid", "droid": "factory-droid", "factory": "factory-droid",
    "continue": "continue", "amp": "amp", "sourcegraph-amp": "amp",
    "goose": "goose", "goose-cli": "goose",
    "devin": "devin", "warp": "warp", "openhands": "openhands", "aider": "aider",
    "comate": "comate", "baidu-comate": "comate", "baidu-comate-ide": "comate",
    "minimax-code": "minimax-code", "mistral-vibe": "mistral-vibe",
    "crush": "crush", "forge": "forge", "codely": "codely", "zcode": "zcode",
}
CANONICAL_PROFILES = tuple(dict.fromkeys(PROFILE_ALIASES.values()))
ALL_CATEGORIES = (
    "instructions", "skills", "mcp", "commands", "agents",
    "hooks", "workflows", "plugins", "settings", "scripts",
    "manifests", "sidecars", "env_secrets", "memory",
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
    r"^Bearer\s+(?!\$\{)\S+|[a-zA-Z][a-zA-Z0-9+.-]*://[^/\s:@]+:[^/\s@]+@)"
)
PY_ENV_LOOKUP_RE = re.compile(
    r"""os\.(?:environ\[(['"])[A-Za-z_][A-Za-z0-9_]*\1\]|(?:getenv|environ\.get)\((['"])[A-Za-z_][A-Za-z0-9_]*\2\))"""
)
ENV_PLACEHOLDER_RE = re.compile(r"^\$\{(?:env:)?([A-Za-z_][A-Za-z0-9_]*)\}$")
INPUT_PLACEHOLDER_RE = re.compile(r"^\$\{input:([A-Za-z0-9_.-]+)\}$")
BEARER_ENV_RE = re.compile(r"^Bearer\s+\$\{(?:env:)?([A-Za-z_][A-Za-z0-9_]*)\}$", re.IGNORECASE)
URL_USERINFO_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s:@]+):([^/\s@]+)@(.*)$")
URL_QUERY_SECRET_RE = re.compile(
    r"([?&](?:token|api_key|apikey|key|secret|password|access_token)=)([^&#\s]+)",
    re.IGNORECASE,
)
ARG_SECRET_RE = re.compile(
    r"^(--?(?:api[-_]?key|token|secret|password|auth[-_]?token|authorization|auth|header|headers)=)(.+)$", re.IGNORECASE
)
HEADER_LITERAL_RE = re.compile(
    r"^([A-Za-z][A-Za-z0-9_-]*)[ \t]*:[ \t]*(\S.*)$"
)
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
BEARER_LITERAL_RE = re.compile(r"\bBearer\s+(?!" + re.escape(D + "{") + r")[^\s'\"\x60]+")
SECTION_RE = re.compile(
    r"<!-- agent-skills-setup:begin id=([A-Za-z0-9_.:-]+) sha256=([0-9a-f]+) -->\n"
    r"(.*?)"
    r"<!-- agent-skills-setup:end id=\1 -->\n?",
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
# Command frontmatter keys the destination Skill surface can enforce. Any other
# source restriction (e.g. isolation/context) cannot be represented and must block
# conversion instead of silently installing a less-restricted Skill.
COMMAND_ENFORCEABLE_KEYS = frozenset({"allowed-tools"})


def is_excluded_asset(p: Path, root: Path) -> bool:
    try:
        rel = p.relative_to(root)
    except ValueError:
        rel = p
    if any(part in EXCLUDED_DIR_NAMES for part in rel.parts[:-1]):
        return True
    return p.name in EXCLUDED_FILE_NAMES or p.name.endswith(EXCLUDED_SUFFIXES)
AUTOLOAD_PARTS = (
    (".cursor", "rules"), (".cursor", "skills"),
    (".cursor", "commands"), (".cursor", "agents"),
    (".claude", "rules"), (".claude", "skills"),
    (".claude", "commands"), (".claude", "agents"),
    (".codex", "prompts"), (".codex", "agents"), (".codex", "rules"), (".codex", "skills"),
    (".agents", "skills"), (".agents", "rules"), (".agents", "workflows"),
    (".agents", "agents"), (".agents", "plugins"),
    (".github", "instructions"), (".github", "skills"),
    (".github", "prompts"), (".github", "agents"), (".github", "hooks"),
    (".windsurf", "rules"), (".windsurf", "skills"), (".windsurf", "workflows"),
    (".copilot", "agents"),
    (".gemini", "skills"), (".gemini", "commands"), (".gemini", "agents"),
    (".gemini", "config", "rules"), (".gemini", "config", "skills"),
    (".gemini", "config", "agents"), (".gemini", "config", "workflows"),
    (".gemini", "config", "plugins"), (".gemini", "config", "sidecars"),
    (".gemini", "antigravity", "skills"),
    (".qwen", "skills"), (".qwen", "commands"), (".qwen", "agents"),
    (".kilo", "skills"), (".kilo", "agents"), (".kilo", "workflows"),
    (".opencode", "commands"), (".opencode", "agents"),
    (".cline", "workflows"),
    (".pi", "prompts"),
    (".trae", "rules"), (".trae", "skills"), (".trae", "commands"), (".trae", "agents"),
    (".trae-cn", "rules"), (".trae-cn", "skills"), (".trae-cn", "commands"), (".trae-cn", "agents"),
    (".kiro", "steering"), (".kiro", "skills"), (".kiro", "agents"), (".kiro", "hooks"),
    (".junie", "rules"), (".junie", "skills"), (".junie", "agents"),
    (".codebuddy", "rules"), (".codebuddy", "skills"), (".codebuddy", "commands"), (".codebuddy", "agents"),
    (".qoder", "rules"), (".qoder", "skills"), (".qoder", "commands"), (".qoder", "agents"),
    (".lingma", "rules"), (".lingma", "skills"),
    (".roo", "rules"), (".roo", "skills"),
    (".augment", "rules"), (".augment", "skills"), (".augment", "commands"), (".augment", "agents"),
    (".factory", "skills"), (".factory", "commands"), (".factory", "droids"),
    (".continue", "rules"), (".continue", "prompts"),
    (".goose", "skills"), (".devin", "rules"), (".devin", "skills"),
    (".openhands", "skills"), (".comate", "rules"), (".comate", "skills"), (".comate", "agents"),
    (".minimax", "skills"), (".vibe", "skills"), (".vibe", "agents"),
    (".crush", "skills"), (".forge", "skills"), (".codely-cli", "skills"),
    (".zcode", "rules"), (".zcode", "skills"),
)


class SafetyRefusalError(Exception):
    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.details = details or {}


def warn_err(msg: str) -> None:
    print(f"[migrate_context] {msg}", file=sys.stderr)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_prefix(val: str) -> str:
    return hashlib.sha256(val.encode("utf-8")).hexdigest()[:8]


def slugify(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", name.strip()).strip("-").lower() or "item"


def act(cat: str, item_id: str, outcome: str, dst: Path | str | None = None, **extra: Any) -> dict[str, Any]:
    d: dict[str, Any] = {"category": cat, "id": item_id, "outcome": outcome}
    if dst is not None:
        d["destination"] = str(dst)
    d.update({k: v for k, v in extra.items() if v is not None})
    return d


def _handoff(
    cat: str, item_id: str, *, src_profile: str, dst_profile: str,
    src_path: Path | str | None, intended_target: Path | str | None,
    reason: str, guidance: str, has_secrets: bool = False,
) -> dict[str, Any]:
    d: dict[str, Any] = {
        "category": cat, "id": item_id, "outcome": "agent_handoff",
        "source_profile": src_profile, "target_profile": dst_profile,
        "reason": reason, "guidance": guidance,
    }
    if src_path is not None:
        d["source_path"] = str(src_path)
    if intended_target is not None:
        d["intended_target"] = str(intended_target)
    if has_secrets:
        d["has_secrets"] = True
    return d


def resolve_profile(name: str) -> str:
    key = name.strip().lower()
    if key not in PROFILE_ALIASES:
        raise SafetyRefusalError("unknown_profile", f"Unknown profile '{name}'. Supported: {', '.join(sorted(PROFILE_ALIASES))}")
    return PROFILE_ALIASES[key]


def parse_categories(raw: str) -> set[str]:
    if not raw or raw.strip().lower() == "all":
        return set(ALL_CATEGORIES)
    alias_map = {
        "rules": "instructions",
        "env": "env_secrets",
        "secrets": "env_secrets",
        "config": "settings",
    }
    out: set[str] = set()
    for part in raw.split(","):
        p = alias_map.get(part.strip().lower(), part.strip().lower())
        if p not in ALL_CATEGORIES:
            raise SafetyRefusalError("unknown_category", f"Unknown category '{part}'. Valid: {', '.join(ALL_CATEGORIES)}")
        out.add(p)
    return out


# --- Containment, 0700/0600 Atomic Writes, Private Backups, Git Guard ---


def validate_contained(path: Path, root: Path, label: str = "path") -> None:
    root_res = root.resolve()
    try:
        rel = path.relative_to(root)
    except ValueError:
        # Unresolved paths may differ across intermediate symlinks (e.g. macOS /var -> /private/var);
        # re-check containment after resolving both paths.
        try:
            rel = path.resolve(strict=False).relative_to(root_res)
        except ValueError as exc:
            raise SafetyRefusalError("path_outside_root", f"{label} escapes authorized root: {path}") from exc
    if ".." in rel.parts:
        raise SafetyRefusalError("path_traversal", f"Rejected '..' traversal in {label}")
    cur = root
    for part in rel.parts:
        cur = cur / part
        if cur.is_symlink() and not cur.resolve().is_relative_to(root_res):
            raise SafetyRefusalError("symlink_escape", f"Symlink escapes authorized root in {label}: {cur.name}", {"entry": str(rel)})
    if (path.exists() or path.is_symlink()) and not path.resolve(strict=False).is_relative_to(root_res):
        raise SafetyRefusalError("symlink_escape", f"Resolved {label} escapes authorized root: {rel}", {"entry": str(rel)})


def is_inside_autoload_dir(candidate: Path, workspace: Path, home: Path, product_roots: tuple[Path, ...] = ()) -> bool:
    cand = candidate.resolve(strict=False)
    if any(cand.is_relative_to(root.resolve(strict=False)) for root in product_roots):
        return True
    for base in (workspace.resolve(strict=False), home.resolve(strict=False)):
        for parts in AUTOLOAD_PARTS:
            auto_dir = base.joinpath(*parts)
            if cand == auto_dir or cand.is_relative_to(auto_dir):
                return True
    return False


@cache
def _windows_user_sid() -> str:
    whoami = Path(os.environ["SystemRoot"]) / "System32" / "whoami.exe"
    result = subprocess.check_output([str(whoami), "/user", "/fo", "csv", "/nh"], timeout=10)
    match = re.search(rb'"(S-1-[0-9-]+)"\s*$', result)
    if not match:
        raise ValueError("Windows account SID unavailable")
    return match.group(1).decode("ascii")


def _require_private_windows_path(path: Path) -> None:
    """Accept only an owner, SYSTEM and administrators DACL. Never rewrite shared ACLs."""
    import ctypes

    descriptor = ctypes.c_void_p()
    sddl = ctypes.c_wchar_p()
    security = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    # SE_FILE_OBJECT, OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION
    info = 0x1 | 0x4
    try:
        error = security.GetNamedSecurityInfoW(
            str(path), 1, info, None, None, None, None, ctypes.byref(descriptor),
        )
        if error:
            raise ctypes.WinError(error)
        if not security.ConvertSecurityDescriptorToStringSecurityDescriptorW(
            descriptor, 1, info, ctypes.byref(sddl), None,
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        user = _windows_user_sid()
        text = sddl.value or ""
        # Unknown ACE forms, null DACLs and unfamiliar trustees all fail closed.
        owner, separator, dacl = text.removeprefix("O:").partition("D:")
        approved = {user, "SY", "BA"}
        entries = re.fullmatch(r"[A-Z]*((?:\([^()]+\))+)", dacl)
        if separator and owner in approved and entries:
            for ace in re.findall(r"\(([^()]+)\)", entries[1]):
                kind, *fields = ace.split(";")
                if len(fields) != 5 or kind not in {"A", "D"}:
                    break
                if kind == "A" and fields[-1] not in approved | {"OW"}:
                    break
            else:
                return
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise SafetyRefusalError("unsafe_windows_acl", f"Cannot verify private access to {path.name}") from error
    finally:
        if sddl:
            kernel.LocalFree(ctypes.cast(sddl, ctypes.c_void_p))
        if descriptor:
            kernel.LocalFree(descriptor)
    raise SafetyRefusalError("unsafe_windows_acl", f"Private Windows ACL required for {path.name}")


def apply_private_mode(path: Path, mode: int) -> None:
    if os.name == "nt":
        _require_private_windows_path(path)
    else:
        os.chmod(path, mode)


def ensure_dir(path: Path, private: bool = False, dry_run: bool = False) -> None:
    if dry_run:
        return
    if not private:
        path.mkdir(parents=True, exist_ok=True)
        return
    missing: list[Path] = []
    cur = path
    while not cur.exists():
        missing.append(cur)
        if cur.parent == cur:
            break
        cur = cur.parent
    for d in reversed(missing):
        d.mkdir(mode=0o700, exist_ok=True)
        apply_private_mode(d, 0o700)
    if path.is_dir():
        apply_private_mode(path, 0o700)


def atomic_write_bytes(dst: Path, data: bytes, *, mode: int = 0o644, private_parent: bool = False, dry_run: bool = False) -> None:
    if dry_run:
        return
    ensure_dir(dst.parent, private=private_parent, dry_run=False)
    tmp = dst.parent / f".{dst.name}.tmp-{os.getpid()}-{os.urandom(4).hex()}"
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
    fd = os.open(str(tmp), flags, mode)
    try:
        try:
            if os.name == "nt" and mode & 0o077 == 0:
                _require_private_windows_path(tmp)
            remaining = memoryview(data)
            while remaining:
                written = os.write(fd, remaining)
                if written <= 0:
                    raise OSError("atomic write made no progress")
                remaining = remaining[written:]
            os.fsync(fd)
        finally:
            os.close(fd)
        os.chmod(tmp, mode)
        os.replace(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)


def git_path_status(target: Path) -> str:
    resolved_target = target.resolve(strict=False)
    probe = resolved_target.parent
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    try:
        res = subprocess.run(["git", "-C", str(probe), "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True, check=False, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return "not-git"
    if res.returncode != 0 or res.stdout.strip() != "true":
        return "not-git"
    rel = resolved_target.relative_to(probe).as_posix()
    tr = subprocess.run(["git", "-C", str(probe), "ls-files", "--error-unmatch", "--", rel], capture_output=True, text=True, check=False, timeout=5)
    if tr.returncode == 0:
        return "tracked"
    ig = subprocess.run(["git", "-C", str(probe), "check-ignore", "-q", "--", rel], capture_output=True, text=True, check=False, timeout=5)
    return "ignored" if ig.returncode == 0 else "untracked-unignored"


class BackupManager:
    def __init__(self, backup_dir: Path | None, home: Path, workspace: Path, dry_run: bool, product_roots: tuple[Path, ...] = ()) -> None:
        self.home = home.resolve(strict=False)
        self.workspace = workspace.resolve(strict=False)
        self.dry_run = dry_run
        self.backed_up: dict[Path, Path] = {}
        if backup_dir is None:
            self.root: Path | None = None
            return
        self.root = backup_dir.expanduser().resolve(strict=False)
        if is_inside_autoload_dir(self.root, workspace, home, product_roots):
            raise SafetyRefusalError("unsafe_backup_dir", f"Backup dir sits inside an auto-loaded context path: {self.root}")
        if git_path_status(self.root) == "tracked":
            raise SafetyRefusalError("unsafe_backup_dir", f"Backup dir must not be Git-tracked: {self.root}")

    def backup_if_exists(self, target: Path) -> str | None:
        if self.root is None:
            return None
        resolved = target.resolve(strict=False)
        if not target.exists() or target.is_dir():
            return None
        if resolved in self.backed_up:
            return str(self.backed_up[resolved])
        if resolved.is_relative_to(self.workspace):
            rel = Path("workspace") / resolved.relative_to(self.workspace)
        elif resolved.is_relative_to(self.home):
            rel = Path("home") / resolved.relative_to(self.home)
        else:
            rel = Path("external") / f"{sha256_prefix(str(resolved))}-{resolved.name}"
        bpath = self.root / rel
        validate_contained(bpath, self.root, "backup_file")
        for part in (*bpath.parents, bpath):
            if part.is_relative_to(self.root) and part.is_symlink():
                raise SafetyRefusalError("unsafe_backup_path", "Backup paths cannot contain symlinks")
        if not self.dry_run:
            ensure_dir(self.root, private=True, dry_run=False)
            atomic_write_bytes(bpath, target.read_bytes(), mode=0o600, private_parent=True, dry_run=False)
        self.backed_up[resolved] = bpath
        return str(bpath)


# --- JSONC, Frontmatter, Markdown Section Merge, Secret Inspection ---


def strip_jsonc(text: str) -> str:
    out: list[str] = []
    i, n, in_str, esc = 0, len(text), False, False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
        elif ch == '"':
            in_str = True
            out.append(ch)
            i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            i += 2
            while i < n and text[i] not in "\r\n":
                i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                if text[i] in "\r\n":
                    out.append(text[i])
                i += 1
            i += 2
        else:
            out.append(ch)
            i += 1
    cleaned = "".join(out)
    res: list[str] = []
    i, m, in_str, esc = 0, len(cleaned), False, False
    while i < m:
        ch = cleaned[i]
        if in_str:
            res.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
            res.append(ch)
        elif ch == ",":
            j = i + 1
            while j < m and cleaned[j] in " \t\r\n":
                j += 1
            if j >= m or cleaned[j] not in "]}":
                res.append(ch)
        else:
            res.append(ch)
        i += 1
    return "".join(res)


def load_jsonc(text: str) -> Any:
    s = strip_jsonc(text).strip()
    return json.loads(s) if s else {}


def split_globs(raw: Any) -> list[str]:
    if raw is None or raw is False:
        return []
    if isinstance(raw, list):
        return [g for item in raw for g in split_globs(item)]
    s = str(raw).strip()
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        s = s[1:-1].strip()
    if not s:
        return []
    parts, buf, depth, q = [], [], 0, None
    for ch in s:
        if q:
            if ch == q:
                q = None
            else:
                buf.append(ch)
        elif ch in ('"', "'"):
            q = ch
        elif ch == "{":
            depth += 1
            buf.append(ch)
        elif ch == "}":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "," and depth == 0:
            tok = "".join(buf).strip()
            if tok:
                parts.append(tok)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def strip_yaml_comment(value: str) -> str:
    quote = None
    escaped = False
    for i, ch in enumerate(value):
        prev = value[i - 1] if i else ""
        if quote:
            if escaped:
                escaped = False
            elif quote == '"' and ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
        elif ch == "#" and (not i or prev.isspace()):
            return value[:i].rstrip()
        elif ch in ("'", '"') and (not i or prev.isspace() or prev in "[,{:"):
            quote = ch
    return value.rstrip()


def parse_scalar_yaml(val: str) -> Any:
    v = strip_yaml_comment(val).strip()
    if not v:
        return ""
    if v in ("true", "True"):
        return True
    if v in ("false", "False"):
        return False
    if v in ("null", "None", "~"):
        return None
    if v.startswith("[") and v.endswith("]"):
        return split_globs(v[1:-1]) if v[1:-1].strip() else []
    if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
        return v[1:-1]
    return int(v) if re.fullmatch(r"-?\d+", v) else v


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, text
    end_idx = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end_idx is None:
        return {}, text
    body = "".join(lines[end_idx + 1 :]).lstrip("\r\n")
    meta: dict[str, Any] = {}
    cur_key: str | None = None
    cur_list: list[Any] | None = None
    cur_folded: list[str] | None = None
    for raw_line in lines[1:end_idx]:
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if cur_folded is not None and cur_key is not None:
            if indent > 0:
                cur_folded.append(stripped)
                continue
            meta[cur_key] = " ".join(cur_folded)
            cur_folded = None
        if indent > 0 and stripped.startswith("- ") and cur_key is not None:
            if cur_list is None:
                cur_list = []
                meta[cur_key] = cur_list
            cur_list.append(parse_scalar_yaml(stripped[2:]))
            continue
        if ":" in raw_line and indent == 0:
            key, rest = raw_line.split(":", 1)
            cur_key, cur_list = key.strip(), None
            rs = strip_yaml_comment(rest).strip()
            if rs in (">", ">-", "|", "|-"):
                cur_folded, meta[cur_key] = [], ""
            elif rs == "":
                cur_list = []
                meta[cur_key] = cur_list
            else:
                meta[cur_key] = parse_scalar_yaml(rs)
    if cur_folded is not None and cur_key is not None:
        meta[cur_key] = " ".join(cur_folded)
    return meta, body


def yaml_quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_frontmatter(meta: dict[str, Any], body: str) -> str:
    lines = ["---"]
    for k, v in meta.items():
        if v is None:
            continue
        if isinstance(v, bool):
            lines.append(f"{k}: {'true' if v else 'false'}")
        elif isinstance(v, list):
            if v:
                lines.append(f"{k}:")
                lines.extend(f"  - {yaml_quote(str(x))}" for x in v)
        elif isinstance(v, (int, float)):
            lines.append(f"{k}: {v}")
        else:
            sv = str(v)
            q = any(c in sv for c in '*?[]{}:,#&!|>%@`"') or sv != sv.strip()
            lines.append(f"{k}: {yaml_quote(sv) if q else sv}")
    lines.append("---")
    return "\n".join(lines) + "\n" + (body if body.endswith("\n") else body + "\n")


def merge_markdown_section(existing: str, section_id: str, body: str) -> tuple[str, str]:
    stripped = body.strip()
    norm_body = stripped + "\n"
    digest = sha256_bytes(norm_body.encode("utf-8"))[:12]
    for match in SECTION_RE.finditer(existing):
        if match.group(1) != section_id:
            continue
        if match.group(2) != digest:
            return existing, "conflict"
        actual = sha256_bytes((match.group(3).strip() + "\n").encode("utf-8"))[:12]
        return existing, "noop" if actual == digest else "conflict"
    if stripped and stripped == existing.strip():
        return existing, "noop"
    block = f"<!-- agent-skills-setup:begin id={section_id} sha256={digest} -->\n{norm_body}<!-- agent-skills-setup:end id={section_id} -->\n"
    if not existing:
        return block, "added"
    sep = "" if existing.endswith("\n\n") else ("\n" if existing.endswith("\n") else "\n\n")
    return existing + sep + block, "added"


BENIGN_ENV_KEYS = frozenset({
    "NODE_ENV", "ENVIRONMENT", "ENV", "PATH", "PORT", "HOST", "HOSTNAME",
    "LOG_LEVEL", "DEBUG", "RUST_LOG", "PYTHONPATH", "PYTHONUNBUFFERED",
    "NODE_OPTIONS", "LANG", "LC_ALL", "TZ", "NO_COLOR", "FORCE_COLOR",
    "CI", "TMPDIR", "TMP", "TEMP",
})


def is_secret_kv(key: str, value: str) -> bool:
    if not value or ENV_PLACEHOLDER_RE.match(value) or INPUT_PLACEHOLDER_RE.match(value) or BEARER_ENV_RE.match(value):
        return False
    if SENSITIVE_KEY_RE.search(key) or SECRET_VALUE_RE.search(value):
        return True
    if key.upper() in BENIGN_ENV_KEYS:
        return False
    if value.lower() in ("true", "false") or re.fullmatch(r"-?\d+(?:\.\d+)?", value):
        return False
    return True


def inspect_url_secrets(url: str) -> tuple[str, list[dict[str, str]]]:
    found: list[dict[str, str]] = []
    redacted = url
    m = URL_USERINFO_RE.match(redacted)
    if m and not ENV_PLACEHOLDER_RE.match(m.group(3)):
        found.append({"name": "url_password", "sha256_prefix": sha256_prefix(m.group(3))})
        redacted = f"{m.group(1)}{m.group(2)}:${{URL_PASSWORD}}@{m.group(4)}"

    def _q_repl(match: re.Match[str]) -> str:
        prefix, val = match.group(1), match.group(2)
        if ENV_PLACEHOLDER_RE.match(val) or INPUT_PLACEHOLDER_RE.match(val):
            return match.group(0)
        pname = prefix[1:-1]
        found.append({"name": f"url_query:{pname}", "sha256_prefix": sha256_prefix(val)})
        return f"{prefix}${{{pname.upper()}}}"

    return URL_QUERY_SECRET_RE.sub(_q_repl, redacted), found


def inspect_args_secrets(args: list[str]) -> tuple[list[str], list[dict[str, str]]]:
    found: list[dict[str, str]] = []
    redacted_args: list[str] = []
    pending_flag: str | None = None
    for idx, arg in enumerate(args):
        if pending_flag is not None:
            fk = slugify(pending_flag).upper().replace("-", "_")
            if not (ENV_PLACEHOLDER_RE.match(arg) or INPUT_PLACEHOLDER_RE.match(arg)):
                found.append({"name": f"arg:{fk}", "sha256_prefix": sha256_prefix(arg)})
                redacted_args.append(f"${{{fk}}}")
            else:
                redacted_args.append(arg)
            pending_flag = None
            continue
        if re.fullmatch(
            r"--?(?:api[-_]?key|token|secret|password|auth[-_]?token|authorization|auth|header|headers)",
            arg, re.IGNORECASE,
        ):
            pending_flag = arg.lstrip("-")
            redacted_args.append(arg)
            continue
        header_like = HEADER_LITERAL_RE.match(arg)
        if header_like and header_like.group(1).lower() in HEADER_SECRET_KEYS:
            value = header_like.group(2)
            if not (ENV_PLACEHOLDER_RE.match(value) or INPUT_PLACEHOLDER_RE.match(value)):
                fk = slugify(header_like.group(1)).upper().replace("-", "_")
                found.append({"name": f"arg:{fk}", "sha256_prefix": sha256_prefix(value)})
                redacted_args.append(f"{header_like.group(1)}:{D}{{{fk}}}")
                continue
        m = ARG_SECRET_RE.match(arg)
        if m and not (ENV_PLACEHOLDER_RE.match(m.group(2)) or INPUT_PLACEHOLDER_RE.match(m.group(2))):
            fk = slugify(m.group(1).rstrip("=").lstrip("-")).upper().replace("-", "_")
            found.append({"name": f"arg:{fk}", "sha256_prefix": sha256_prefix(m.group(2))})
            redacted_args.append(f"{m.group(1)}${{{fk}}}")
            continue
        is_url = re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", arg) is not None
        if (SECRET_VALUE_RE.search(arg) or is_url) and not ENV_PLACEHOLDER_RE.match(arg):
            r_url, u_sec = inspect_url_secrets(arg)
            if u_sec:
                found.extend(u_sec)
                redacted_args.append(r_url)
            elif is_url:
                redacted_args.append(arg)
            else:
                found.append({"name": f"arg[{idx}]", "sha256_prefix": sha256_prefix(arg)})
                redacted_args.append(f"${{SECRET_ARG_{idx}}}")
            continue
        redacted_args.append(arg)
    return redacted_args, found


def is_project_dotenv(name: str) -> bool:
    return "/" not in name and (name == ".env" or (name.startswith(".env.") and name != ".env.example"))


def parse_dotenv_secrets(text: str, redact: bool = False) -> tuple[str, list[dict[str, str]]]:
    secrets: list[dict[str, str]] = []
    out_lines: list[str] = []
    pending_quote: str | None = None
    for raw in text.splitlines(keepends=True):
        s = raw.strip()
        if pending_quote is not None:
            if redact:
                out_lines.append("\n" if raw.endswith("\n") else "")
            else:
                out_lines.append(raw)
            if pending_quote in raw:
                pending_quote = None
            continue
        if not s or s.startswith("#") or "=" not in s:
            out_lines.append(raw)
            continue
        lhs, rhs = raw.split("=", 1)
        key = lhs.strip()
        key = re.sub(r"^export[ \t]+", "", key)
        # Publish dotenv identifiers, not arbitrary text.
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            out_lines.append(raw)
            continue
        val = rhs.strip()
        unq = val[1:-1] if ((val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'"))) else re.split(r"\s+#", val, maxsplit=1)[0].strip()
        is_dotenv_secret = (
            SENSITIVE_KEY_RE.search(key)
            or SECRET_VALUE_RE.search(unq)
            or key.upper().endswith(("_KEY", "_SECRET", "_TOKEN", "_PASSWORD", "_PWD"))
        )
        if unq and not (ENV_PLACEHOLDER_RE.match(unq) or PY_ENV_LOOKUP_RE.fullmatch(unq)) and is_dotenv_secret:
            secrets.append({"name": key, "sha256_prefix": sha256_prefix(unq)})
            if redact:
                out_lines.append(f"{lhs.rstrip()}=" + ("\n" if raw.endswith("\n") else ""))
                if (val.startswith('"') and not val.endswith('"')) or (val.startswith("'") and not val.endswith("'")):
                    pending_quote = val[0]
                continue
        out_lines.append(raw)
    return "".join(out_lines), secrets


# --- Normalized MCP & Surgical Readers/Writers ---


@dataclass
class NormalizedMcp:
    name: str
    transport: str
    command: str | None = None
    args: list[str] = field(default_factory=list)
    url: str | None = None
    cwd: str | None = None
    env: dict[str, str] = field(default_factory=dict)
    headers: dict[str, str] = field(default_factory=dict)
    disabled: bool = False
    timeout: int | float | None = None
    startup_timeout_sec: int | float | None = None
    tool_timeout_sec: int | float | None = None
    bundle_import: bool = False
    tool_allow: list[str] = field(default_factory=list)
    tool_deny: list[str] = field(default_factory=list)
    knob_only: bool = False
    stripped_grants: list[str] = field(default_factory=list)
    source_profile: str = ""

    def header_binding(self, key: str, value: str) -> str:
        name = self.name + "-" + key
        token = slugify(name).upper().replace("-", "_")
        return ("Bearer " if value.lower().startswith("bearer ") else "") + f"${{{token}}}"

    def deferred_reason(self) -> str | None:
        fields = [self.command or "", self.url or "", self.cwd or "", *self.args, *self.env.values(), *self.headers.values()]
        if any("${input:" in value for value in fields):
            return "VS Code input declarations need manual rebinding"
        if self.bundle_import and self.cwd and (Path(self.cwd).is_absolute() or PureWindowsPath(self.cwd).anchor):
            return "Absolute workspace path needs destination rebinding"
        return None

    def secret_summary(self) -> tuple[bool, list[dict[str, str]]]:
        items: list[dict[str, str]] = []
        if self.url:
            items.extend(inspect_url_secrets(self.url)[1])
        if self.args:
            items.extend(inspect_args_secrets(self.args)[1])
        for k, v in sorted(self.env.items()):
            if is_secret_kv(k, v):
                items.append({"name": k, "sha256_prefix": sha256_prefix(v)})
        for k, v in sorted(self.headers.items()):
            if v and not (ENV_PLACEHOLDER_RE.match(v) or BEARER_ENV_RE.match(v) or INPUT_PLACEHOLDER_RE.match(v)):
                items.append({"name": f"header:{k}", "sha256_prefix": sha256_prefix(v)})
        return bool(items), items

    def comparison_signature(self, redact_secrets: bool = False) -> dict[str, Any]:
        url_val = inspect_url_secrets(self.url)[0] if (redact_secrets and self.url) else self.url
        args_val = inspect_args_secrets(self.args)[0] if redact_secrets else list(self.args)
        norm_env = {
            k: (f"${{{ENV_PLACEHOLDER_RE.match(v).group(1)}}}" if ENV_PLACEHOLDER_RE.match(v) else (f"${{{k}}}" if (redact_secrets and is_secret_kv(k, v)) else f"val:{sha256_prefix(v)}"))  # type: ignore[union-attr]
            for k, v in sorted(self.env.items())
        }
        norm_hdr = {
            k: (
                f"Bearer ${{{BEARER_ENV_RE.match(v).group(1)}}}" if BEARER_ENV_RE.match(v)  # type: ignore[union-attr]
                else (f"${{{ENV_PLACEHOLDER_RE.match(v).group(1)}}}" if ENV_PLACEHOLDER_RE.match(v) else (self.header_binding(k, v) if redact_secrets else f"val:{sha256_prefix(v)}"))  # type: ignore[union-attr]
            )
            for k, v in sorted(self.headers.items())
        }
        return {
            "transport": self.transport, "command": self.command, "cwd": self.cwd,
            "args": [vscode_env(f"sec:{sha256_prefix(a)}" if SECRET_VALUE_RE.search(a) else a) for a in args_val],
            "url": (f"{inspect_url_secrets(url_val)[0]}#{sha256_prefix(url_val)}" if (url_val and inspect_url_secrets(url_val)[1]) else vscode_env(url_val) if url_val else None),
            "env": norm_env, "headers": norm_hdr, "disabled": self.disabled, "knob_only": self.knob_only,
            "tool_allow": sorted(self.tool_allow), "tool_deny": sorted(self.tool_deny),
            "startup_timeout_sec": self.startup_timeout_sec,
            "tool_timeout_sec": self.tool_timeout_sec if self.tool_timeout_sec is not None else self.timeout,
        }


def normalize_mcp_entry(name: str, raw: dict[str, Any], source_style: str = "mcpServers") -> NormalizedMcp:
    grants = [k for k in raw if k in GRANT_KEYS]
    disabled = bool(raw.get("disabled", False) or raw.get("enabled", True) is False)

    if source_style == "opencode" or isinstance(raw.get("command"), list):
        cl = raw.get("command") or []
        cmd, args = (str(cl[0]), [str(x) for x in cl[1:]]) if cl else (None, [])
        url = raw.get("url")
        env_raw = raw.get("environment") or raw.get("env") or {}
        return NormalizedMcp(
            name=name, transport="http" if (raw.get("type") == "remote" or url) else "stdio",
            command=cmd, args=args, url=str(url) if url else None, cwd=raw.get("cwd"),
            env={str(k): str(v) for k, v in env_raw.items()},
            headers={str(k): str(v) for k, v in (raw.get("headers") or {}).items()},
            disabled=disabled, timeout=raw.get("timeout"), stripped_grants=grants, knob_only=not cmd and not url,
            source_profile=source_style if source_style == "opencode" else "",
        )

    if isinstance(raw.get("command"), dict):
        cd = raw["command"]
        cmd = cd.get("path")
        env_raw = cd.get("env") or raw.get("env") or {}
        return NormalizedMcp(
            name=name, transport="stdio", command=str(cmd) if cmd else None,
            args=[str(x) for x in (cd.get("args") or [])], cwd=raw.get("cwd"),
            env={str(k): str(v) for k, v in env_raw.items()},
            headers={str(k): str(v) for k, v in (raw.get("headers") or {}).items()},
            disabled=disabled, stripped_grants=grants, knob_only=not cmd,
        )

    if source_style == "codex_toml":
        cmd, url = raw.get("command"), raw.get("url")
        env_d = {str(ev): f"${{{ev}}}" for ev in (raw.get("env_vars") or [])}
        env_d.update({str(k): str(v) for k, v in (raw.get("env") or {}).items()})
        hdrs = {str(k): str(v) for k, v in (raw.get("http_headers") or raw.get("headers") or {}).items()}
        if raw.get("bearer_token_env_var"):
            hdrs.setdefault("Authorization", f"Bearer ${{{raw['bearer_token_env_var']}}}")
        for hk, ev_n in (raw.get("env_http_headers") or {}).items():
            hdrs[str(hk)] = f"${{{ev_n}}}"
        return NormalizedMcp(
            name=name, transport="http" if url else "stdio", command=str(cmd) if cmd else None,
            args=[str(x) for x in (raw.get("args") or [])], url=str(url) if url else None, cwd=raw.get("cwd"),
            env=env_d, headers=hdrs, disabled=disabled,
            startup_timeout_sec=raw.get("startup_timeout_sec"), tool_timeout_sec=raw.get("tool_timeout_sec"),
            tool_allow=[str(x) for x in (raw.get("enabled_tools") or [])],
            tool_deny=[str(x) for x in (raw.get("disabled_tools") or [])],
            stripped_grants=grants, knob_only=not cmd and not url,
        )

    cmd = raw.get("command")
    url = raw.get("httpUrl") or raw.get("serverUrl") or raw.get("url")
    rt = str(raw.get("type") or raw.get("transport") or "").lower()
    transport = ("sse" if (rt == "sse" or (not rt and "httpUrl" not in raw and str(url).rstrip("/").endswith("/sse"))) else "http") if url else "stdio"
    env_map = {str(k): (f"${{{ENV_PLACEHOLDER_RE.match(str(v)).group(1)}}}" if ENV_PLACEHOLDER_RE.match(str(v)) else str(v)) for k, v in (raw.get("env") or {}).items()}  # type: ignore[union-attr]
    hdr_map: dict[str, str] = {}
    for k, v in (raw.get("headers") or {}).items():
        sv = str(v)
        bm, em = BEARER_ENV_RE.match(sv), ENV_PLACEHOLDER_RE.match(sv)
        hdr_map[str(k)] = f"Bearer ${{{bm.group(1)}}}" if bm else (f"${{{em.group(1)}}}" if em else sv)
    knob_only = not cmd and not url and any(k in raw for k in ("enabled", "disabled", "exposeTools"))
    timeout_val = raw.get("timeout") if raw.get("timeout") is not None else raw.get("timeoutSeconds")
    return NormalizedMcp(
        name=name, transport=transport, command=str(cmd) if cmd else None,
        args=[str(x) for x in (raw.get("args") or [])], url=str(url) if url else None, cwd=raw.get("cwd"),
        env=env_map, headers=hdr_map, disabled=disabled, timeout=timeout_val,
        startup_timeout_sec=raw.get("startup_timeout_sec"), tool_timeout_sec=raw.get("tool_timeout_sec"),
        tool_allow=[str(x) for x in (raw.get("includeTools") or raw.get("enabledTools") or raw.get("allowedTools") or [])],
        tool_deny=[str(x) for x in (raw.get("excludeTools") or raw.get("disabledTools") or [])],
        stripped_grants=grants, knob_only=knob_only,
    )


class UnrepresentableMcpServer(Exception):
    """Defer if the target cannot preserve source restrictions."""


def vscode_env(value: str) -> str:
    return re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", r"${env:\1}", value)


def serialize_mcp_for_json_style(srv: NormalizedMcp, target_style: str, redact_secrets: bool) -> tuple[dict[str, Any], list[str]]:
    notes = [f"Excluded non-portable grants: {', '.join(sorted(srv.stripped_grants))}"] if srv.stripped_grants else []
    if srv.knob_only and target_style == "pi":
        return {"enabled": not srv.disabled}, notes
    if srv.knob_only:
        notes.append("Pi knob-only override lacks command/url; preserved enabled flag only")

    url = inspect_url_secrets(srv.url)[0] if (redact_secrets and srv.url) else srv.url
    args = inspect_args_secrets(srv.args)[0] if redact_secrets else list(srv.args)
    vs = target_style == "vscode"
    if vs:
        args = [vscode_env(arg) for arg in args]
        url = vscode_env(url) if url else url

    env_out: dict[str, str] = {}
    for k, v in srv.env.items():
        m = ENV_PLACEHOLDER_RE.match(v)
        if m:
            env_out[k] = f"${{env:{m.group(1)}}}" if vs else f"${{{m.group(1)}}}"
        elif INPUT_PLACEHOLDER_RE.match(v):
            if not vs:
                notes.append(f"VS Code ${{input:...}} in '{k}' requires rebinding on {target_style}")
            env_out[k] = v
        elif redact_secrets and is_secret_kv(k, v):
            env_out[k] = f"${{env:{k}}}" if vs else f"${{{k}}}"
        else:
            env_out[k] = v

    hdr_out: dict[str, str] = {}
    for k, v in srv.headers.items():
        bm, em = BEARER_ENV_RE.match(v), ENV_PLACEHOLDER_RE.match(v)
        if bm:
            hdr_out[k] = f"Bearer ${{env:{bm.group(1)}}}" if vs else f"Bearer ${{{bm.group(1)}}}"
        elif em:
            hdr_out[k] = f"${{env:{em.group(1)}}}" if vs else f"${{{em.group(1)}}}"
        elif redact_secrets and "${input:" not in v:
            binding = srv.header_binding(k, v)
            hdr_out[k] = vscode_env(binding) if vs else binding
        else:
            hdr_out[k] = v

    if target_style in {"zed", "opencode"} and (srv.tool_allow or srv.tool_deny):
        raise UnrepresentableMcpServer(f"{target_style}: cannot preserve MCP tool allow/deny lists")
    if target_style == "antigravity" and srv.url and srv.transport == "sse":
        raise UnrepresentableMcpServer("antigravity does not support legacy HTTP+SSE transport; use Streamable HTTP or bridge via 'npx -y mcp-remote <url>'")

    if target_style == "zed":
        if srv.url:
            entry: dict[str, Any] = {"url": url}
            if hdr_out:
                entry["headers"] = hdr_out
            if srv.disabled:
                entry["disabled"] = True
            return entry, notes
        if srv.cwd:
            raise UnrepresentableMcpServer("Zed cannot preserve an explicit MCP working directory")
        cobj: dict[str, Any] = {"path": srv.command or "", "args": args}
        if env_out:
            cobj["env"] = env_out
        entry = {"command": cobj}
        if srv.disabled:
            entry["disabled"] = True
        return entry, notes

    if target_style == "opencode":
        if srv.url:
            e: dict[str, Any] = {"type": "remote", "url": url, "enabled": not srv.disabled}
            if hdr_out:
                e["headers"] = hdr_out
            return e, notes
        e = {"type": "local", "command": ([srv.command] if srv.command else []) + args, "enabled": not srv.disabled}
        if env_out:
            e["environment"] = env_out
        if srv.cwd:
            cwd = srv.cwd
            if "${" in cwd or "{env:" in cwd or cwd.startswith("~") or (
                srv.source_profile != "opencode" and not (Path(cwd).is_absolute() or PureWindowsPath(cwd).is_absolute())
            ):
                raise UnrepresentableMcpServer("OpenCode needs a verified MCP working-directory base")
            e["cwd"] = cwd
        return e, notes

    entry: dict[str, Any] = {}
    if srv.url:
        if vs or target_style == "claude-code":
            entry["type"] = "sse" if srv.transport == "sse" else "http"
            entry["url"] = url
        elif target_style == "gemini-cli":
            entry["url" if srv.transport == "sse" else "httpUrl"] = url
        elif target_style == "windsurf":
            entry["serverUrl"] = url
        else:
            entry["url"] = url
        if hdr_out:
            entry["headers"] = hdr_out
    else:
        if vs:
            entry["type"] = "stdio"
        if srv.command:
            entry["command"] = srv.command
        if args:
            entry["args"] = args
        if srv.cwd:
            entry["cwd"] = srv.cwd
        if env_out:
            entry["env"] = env_out

    if srv.disabled:
        entry["enabled" if target_style == "pi" else "disabled"] = False if target_style == "pi" else True
    if target_style == "antigravity":
        t_sec = srv.timeout if srv.timeout is not None else (srv.tool_timeout_sec if srv.tool_timeout_sec is not None else srv.startup_timeout_sec)
        if t_sec is not None:
            entry["timeoutSeconds"] = int(t_sec) if isinstance(t_sec, (int, float)) else t_sec
    elif srv.timeout is not None:
        entry["timeout"] = srv.timeout
    if target_style == "mcpServers":
        for key in ("startup_timeout_sec", "tool_timeout_sec"):
            if (value := getattr(srv, key)) is not None:
                entry[key] = value
    if srv.tool_allow:
        allow_key = "includeTools" if target_style == "gemini-cli" else ("enabledTools" if target_style == "antigravity" else "allowedTools")
        entry[allow_key] = list(srv.tool_allow)
    if srv.tool_deny:
        entry["excludeTools" if target_style == "gemini-cli" else "disabledTools"] = list(srv.tool_deny)
    return entry, notes


def toml_str(val: str) -> str:
    esc = val.replace("\\", "\\\\").replace('"', '\\"').replace("\b", "\\b").replace("\t", "\\t").replace("\n", "\\n").replace("\f", "\\f").replace("\r", "\\r")
    return f'"{esc}"'


def toml_key(key: str) -> str:
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else toml_str(key)


def render_codex_toml_server_block(srv: NormalizedMcp, redact_secrets: bool, key_path: str = "mcp_servers") -> tuple[str | None, list[str], bool]:
    notes = [f"Excluded non-portable grants: {', '.join(sorted(srv.stripped_grants))}"] if srv.stripped_grants else []
    if srv.knob_only:
        notes.append(f"Deferred knob-only MCP entry '{srv.name}': Codex requires command or url")
        return None, notes, False

    has_lit = False
    tname = ".".join(toml_key(k) for k in [*split_key_path(key_path), srv.name])
    lines = [f"[{tname}]"]
    url = inspect_url_secrets(srv.url)[0] if (redact_secrets and srv.url) else srv.url
    args = inspect_args_secrets(srv.args)[0] if redact_secrets else list(srv.args)
    if not redact_secrets:
        has_lit = bool((srv.url and inspect_url_secrets(srv.url)[1]) or (srv.args and inspect_args_secrets(srv.args)[1]))

    if url:
        lines.append(f"url = {toml_str(url)}")
    else:
        if srv.command:
            lines.append(f"command = {toml_str(srv.command)}")
        if args:
            lines.append(f"args = [{', '.join(toml_str(a) for a in args)}]")
        if srv.cwd:
            lines.append(f"cwd = {toml_str(srv.cwd)}")
    if srv.disabled:
        lines.append("enabled = false")
    for key in ("startup_timeout_sec", "tool_timeout_sec"):
        value = getattr(srv, key)
        if key == "tool_timeout_sec" and value is None:
            value = srv.timeout
        if value is not None:
            if type(value) not in (int, float) or not 0 <= value < float("inf"):
                return None, [f"Invalid {key}"], False
            lines.append(f"{key} = {value}")
    if srv.tool_allow:
        lines.append(f"enabled_tools = [{', '.join(toml_str(x) for x in srv.tool_allow)}]")
    if srv.tool_deny:
        lines.append(f"disabled_tools = [{', '.join(toml_str(x) for x in srv.tool_deny)}]")

    env_vars: list[str] = []
    lit_env: dict[str, str] = {}
    for k, v in srv.env.items():
        m = ENV_PLACEHOLDER_RE.match(v)
        if m:
            if m.group(1) != k:
                notes.append(f"env_rename_requires_rebinding: '{srv.name}' maps '{k}' from '${{{m.group(1)}}}'; Codex env_vars only forwards same-named variables")
                return None, notes, False
            env_vars.append(k)
        elif INPUT_PLACEHOLDER_RE.match(v):
            notes.append(f"input_placeholder_requires_rebinding: '{k}' added to env_vars")
            env_vars.append(k)
        elif is_secret_kv(k, v):
            if redact_secrets:
                env_vars.append(k)
                notes.append(f"Redacted secret '{k}' -> env_vars")
            else:
                lit_env[k] = v
                has_lit = True
        else:
            lit_env[k] = v

    if env_vars:
        lines.append(f"env_vars = [{', '.join(toml_str(x) for x in dict.fromkeys(env_vars))}]")

    bearer_env: str | None = None
    env_hdrs: dict[str, str] = {}
    lit_hdrs: dict[str, str] = {}
    for hk, hv in srv.headers.items():
        bm, em = BEARER_ENV_RE.match(hv), ENV_PLACEHOLDER_RE.match(hv)
        if hk.lower() == "authorization" and bm:
            bearer_env = bm.group(1)
        elif em:
            env_hdrs[hk] = em.group(1)
        elif redact_secrets:
            ek = srv.header_binding(hk, hv).split("${", 1)[1][:-1]
            if hk.lower() == "authorization" and hv.lower().startswith("bearer "):
                bearer_env = ek
                notes.append(f"Redacted Bearer header -> bearer_token_env_var = {bearer_env}")
            else:
                env_hdrs[hk] = ek
                notes.append(f"Redacted header '{hk}' -> env_http_headers.{hk} = {ek}")
        else:
            lit_hdrs[hk] = hv
            has_lit = True

    if bearer_env:
        lines.append(f"bearer_token_env_var = {toml_str(bearer_env)}")
    if env_hdrs:
        lines.append("env_http_headers = { " + ", ".join(f"{toml_key(k)} = {toml_str(v)}" for k, v in env_hdrs.items()) + " }")
    if lit_hdrs:
        lines.append("http_headers = { " + ", ".join(f"{toml_key(k)} = {toml_str(v)}" for k, v in lit_hdrs.items()) + " }")
    if lit_env:
        lines.extend(["", f"[{tname}.env]"] + [f"{toml_key(k)} = {toml_str(v)}" for k, v in lit_env.items()])
    return "\n".join(lines) + "\n", notes, has_lit


def split_key_path(key_path: str) -> list[str]:
    s = key_path.strip()
    if not s or s == ".":
        return []
    if s.startswith("/"):
        return [p.replace("~1", "/").replace("~0", "~") for p in s.split("/")[1:] if p]
    parts, buf, esc = [], [], False
    for ch in s:
        if esc:
            buf.append(ch)
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == ".":
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return [p for p in parts if p]


def get_nested_dict(doc: dict[str, Any], parts: list[str]) -> dict[str, Any]:
    cur: Any = doc
    for p in parts:
        if not isinstance(cur, dict) or p not in cur:
            return {}
        cur = cur[p]
    return cur if isinstance(cur, dict) else {}


def set_nested_dict(doc: dict[str, Any], parts: list[str], value: dict[str, Any]) -> None:
    if not parts:
        doc.clear()
        doc.update(value)
        return
    cur = doc
    for p in parts[:-1]:
        if p not in cur or not isinstance(cur[p], dict):
            cur[p] = {}
        cur = cur[p]
    cur[parts[-1]] = value


# --- Declarative Profile Layout & Bounded Discovery ---


# https://zed.dev/docs/ai/instructions#project-instructions
_ZED_PROJECT_INSTRUCTIONS = (
    ".rules", ".cursorrules", ".windsurfrules", ".clinerules",
    ".github/copilot-instructions.md", "AGENT.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md",
)


@dataclass
class ProfilePaths:
    profile: str
    proj_doc: Path | None = None
    proj_rules: Path | None = None
    user_doc: Path | None = None
    user_rules: Path | None = None
    proj_skills: Path | None = None
    user_skills: Path | None = None
    proj_cmds: Path | None = None
    user_cmds: Path | None = None
    proj_agents: Path | None = None
    user_agents: Path | None = None
    proj_workflows: Path | None = None
    user_workflows: Path | None = None
    proj_hooks: Path | None = None
    user_hooks: Path | None = None
    proj_mcp: Path | None = None
    proj_mcp_key: str = "mcpServers"
    proj_mcp_style: str = "mcpServers"
    user_mcp: Path | None = None
    user_mcp_key: str = "mcpServers"
    user_mcp_style: str = "mcpServers"
    user_memory: Path | None = None
    legacy: list[tuple[str, str, Path]] = field(default_factory=list)
    user_product_root: Path | None = None
    rule_glob_style: str | None = None
    rule_model_style: str | None = None
    rule_manual_style: str | None = None
    user_rules_always_apply: bool = False
    hooks_in_settings: bool = False
    skip_hidden_skills: bool = False
    excluded_user_paths: tuple[tuple[str, str], ...] = ()

    def contained_root(self, path: Path | None, scope: str, ws: Path, home: Path) -> Path:
        if scope == "project":
            return ws
        if path is not None and self.user_product_root is not None and path.is_relative_to(self.user_product_root):
            return self.user_product_root
        return home

    def validated_target_root(self, dst: Path, *, scope: str, workspace: Path, home: Path, kind: str) -> Path:
        root = self.contained_root(dst, scope, workspace, home)
        validate_contained(dst, root, f"{kind}:{dst.name}")
        return root


def get_profile_paths(profile: str, ws: Path, home: Path) -> ProfilePaths:
    p = resolve_profile(profile)
    use_env = home == Path.home().resolve()
    overrides = {
        "claude-code": "CLAUDE_CONFIG_DIR",
        "codex": "CODEX_HOME", "kimi-code": "KIMI_CODE_HOME",
        "antigravity": "ANTIGRAVITY_SKILLS_DIR", "codebuddy": "CODEBUDDY_CONFIG_DIR",
    }
    var = overrides.get(p)
    configured = None
    raw = os.environ.get(var) if (use_env and var) else None
    if raw:
        configured = Path(raw).expanduser()
        if not configured.is_absolute() or ".." in configured.parts:
            raise SafetyRefusalError("invalid_product_root", f"{var} must be an absolute product directory")
        physical = configured.resolve(strict=False)
        if physical == Path(physical.anchor) or (physical.exists() and not physical.is_dir()):
            raise SafetyRefusalError("invalid_product_root", f"{var} must be an absolute product directory")
    cchome = (configured if p == "claude-code" else None) or (home / ".claude")
    claude_user_mcp = (cchome / ".claude.json") if (p == "claude-code" and configured) else (home / ".claude.json")
    chome = (configured if p == "codex" else None) or (home / ".codex")
    khome = (configured if p == "kimi-code" else None) or (home / ".kimi-code")
    cbhome = (configured if p == "codebuddy" else None) or (home / ".codebuddy")
    ag_sk = (configured if p == "antigravity" else None) or (home / ".gemini/config/skills")
    cline_user_mcp = home / ".cline/data/settings/cline_mcp_settings.json"
    if use_env and p == "cline" and os.environ.get("CLINE_MCP_SETTINGS_PATH"):
        cm = Path(os.environ["CLINE_MCP_SETTINGS_PATH"]).expanduser()
        if not cm.is_absolute() or ".." in cm.parts:
            raise SafetyRefusalError("invalid_product_root", "CLINE_MCP_SETTINGS_PATH must be an absolute file path")
        cline_user_mcp = cm
    if sys.platform == "darwin":
        trae_cn_mcp = home / "Library/Application Support/Trae CN/User/mcp.json"
        trae_intl_mcp = home / "Library/Application Support/Trae/User/mcp.json"
    elif os.name == "nt":
        trae_cn_mcp = home / "AppData/Roaming/Trae CN/User/mcp.json"
        trae_intl_mcp = home / "AppData/Roaming/Trae/User/mcp.json"
    else:
        trae_cn_mcp = home / ".config/Trae CN/User/mcp.json"
        trae_intl_mcp = home / ".config/Trae/User/mcp.json"

    if p == "cursor":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", proj_rules=ws / ".cursor/rules", user_rules=home / ".cursor/rules",
            proj_skills=ws / ".cursor/skills", user_skills=home / ".cursor/skills",
            proj_cmds=ws / ".cursor/commands", user_cmds=home / ".cursor/commands",
            proj_agents=ws / ".cursor/agents", user_agents=home / ".cursor/agents",
            proj_hooks=ws / ".cursor/hooks.json", user_hooks=home / ".cursor/hooks.json",
            proj_mcp=ws / ".cursor/mcp.json", user_mcp=home / ".cursor/mcp.json",
            legacy=[("instructions", "project", ws / ".cursorrules")],
            rule_glob_style="globs_mdc", rule_model_style="desc_mdc", rule_manual_style="manual_skill",
        )
    elif p == "claude-code":
        paths = ProfilePaths(
            p, proj_doc=ws / "CLAUDE.md", proj_rules=ws / ".claude/rules",
            user_doc=cchome / "CLAUDE.md", user_rules=cchome / "rules",
            proj_skills=ws / ".claude/skills", user_skills=cchome / "skills",
            proj_cmds=ws / ".claude/commands", user_cmds=cchome / "commands",
            proj_agents=ws / ".claude/agents", user_agents=cchome / "agents",
            proj_hooks=ws / ".claude/settings.json", user_hooks=cchome / "settings.json",
            proj_mcp=ws / ".mcp.json", proj_mcp_style="claude-code",
            user_mcp=claude_user_mcp, user_mcp_style="claude-code",
            user_memory=cchome / "memory",
            legacy=[("instructions", "project", ws / ".claude/CLAUDE.md"), ("instructions", "project", ws / "CLAUDE.local.md")],
            rule_glob_style="paths", rule_manual_style="manual_skill", hooks_in_settings=True,
        )
    elif p == "codex":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", user_doc=chome / "AGENTS.md",
            proj_skills=ws / ".agents/skills", user_skills=home / ".agents/skills",
            user_cmds=chome / "prompts",
            proj_agents=ws / ".codex/agents", user_agents=chome / "agents",
            proj_hooks=ws / ".codex/hooks.json", user_hooks=chome / "hooks.json",
            proj_mcp=ws / ".codex/config.toml", proj_mcp_key="mcp_servers", proj_mcp_style="codex_toml",
            user_mcp=chome / "config.toml", user_mcp_key="mcp_servers", user_mcp_style="codex_toml",
            legacy=[("skills", "project", ws / ".codex/skills"), ("skills", "user", chome / "skills")],
            skip_hidden_skills=True,
        )
    elif p == "vscode":
        paths = ProfilePaths(
            p, proj_doc=ws / ".github/copilot-instructions.md", proj_rules=ws / ".github/instructions",
            proj_skills=ws / ".github/skills", user_skills=home / ".copilot/skills",
            proj_cmds=ws / ".github/prompts", proj_agents=ws / ".github/agents",
            proj_hooks=ws / ".github/hooks",
            proj_mcp=ws / ".vscode/mcp.json", proj_mcp_key="servers", proj_mcp_style="vscode",
            legacy=[("skills", "project", ws / ".agents/skills")],
            rule_glob_style="apply_to",
        )
    elif p == "copilot-cli":
        paths = ProfilePaths(
            p, proj_doc=ws / ".github/copilot-instructions.md", proj_rules=ws / ".github/instructions",
            user_doc=home / ".copilot/copilot-instructions.md",
            proj_skills=ws / ".github/skills", user_skills=home / ".copilot/skills",
            proj_agents=ws / ".github/agents", user_agents=home / ".copilot/agents",
            proj_hooks=ws / ".github/hooks",
            user_mcp=home / ".copilot/mcp-config.json", user_mcp_style="copilot-cli",
            legacy=[("skills", "project", ws / ".agents/skills")],
            rule_glob_style="apply_to",
        )
    elif p == "gemini-cli":
        paths = ProfilePaths(
            p, proj_doc=ws / "GEMINI.md", user_doc=home / ".gemini/GEMINI.md",
            proj_skills=ws / ".gemini/skills", user_skills=home / ".gemini/skills",
            proj_cmds=ws / ".gemini/commands", user_cmds=home / ".gemini/commands",
            proj_agents=ws / ".gemini/agents", user_agents=home / ".gemini/agents",
            proj_hooks=ws / ".gemini/settings.json", user_hooks=home / ".gemini/settings.json",
            proj_mcp=ws / ".gemini/settings.json", proj_mcp_style="gemini-cli",
            user_mcp=home / ".gemini/settings.json", user_mcp_style="gemini-cli",
            legacy=[("skills", "user", home / ".agents/skills")],
            hooks_in_settings=True,
        )
    elif p == "antigravity":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", proj_rules=ws / ".agents/rules",
            user_doc=home / ".gemini/config/AGENTS.md", user_rules=home / ".gemini/config/rules",
            proj_skills=ws / ".agents/skills", user_skills=ag_sk,
            proj_agents=ws / ".agents/agents", user_agents=home / ".gemini/config/agents",
            proj_workflows=ws / ".agents/workflows", user_workflows=home / ".gemini/config/workflows",
            proj_hooks=ws / ".agents/hooks.json", user_hooks=home / ".gemini/config/hooks.json",
            proj_mcp=ws / ".agents/mcp_config.json", proj_mcp_style="antigravity",
            user_mcp=home / ".gemini/config/mcp_config.json", user_mcp_style="antigravity",
            legacy=[
                ("instructions", "project", ws / "GEMINI.md"),
                ("instructions", "project", ws / ".agents/AGENTS.md"),
                ("instructions", "project", ws / ".agents/GEMINI.md"),
                ("instructions", "project", ws / ".agent/rules"),
                ("instructions", "user", home / ".gemini/config/GEMINI.md"),
                ("instructions", "user", home / ".gemini/AGENTS.md"),
                ("instructions", "user", home / ".gemini/GEMINI.md"),
                ("skills", "project", ws / ".agent/skills"),
                ("skills", "project", ws / "_agents/skills"),
                ("skills", "project", ws / "_agent/skills"),
                ("skills", "user", home / ".gemini/antigravity/skills"),
                ("skills", "user", home / ".gemini/antigravity-cli/skills"),
                ("skills", "user", home / ".gemini/skills"),
                ("workflows", "project", ws / ".agent/workflows"),
                ("mcp", "user", home / ".gemini/antigravity/mcp_config.json"),
            ],
            rule_glob_style="trigger_glob", rule_model_style="trigger_model", rule_manual_style="trigger_manual",
        )
    elif p == "windsurf":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", proj_rules=ws / ".windsurf/rules",
            user_doc=home / ".codeium/windsurf/memories/global_rules.md",
            proj_skills=ws / ".windsurf/skills", user_skills=home / ".codeium/windsurf/skills",
            proj_workflows=ws / ".windsurf/workflows", user_workflows=home / ".codeium/windsurf/workflows",
            user_mcp=home / ".codeium/windsurf/mcp_config.json", user_mcp_style="windsurf",
            legacy=[
                ("instructions", "project", ws / ".windsurfrules"),
                ("instructions", "project", ws / ".devin/rules"),
                ("mcp", "project", ws / ".devin/mcp_config.json"),
            ],
            rule_glob_style="trigger_glob", rule_model_style="trigger_model",
        )
    elif p == "cline":
        cline_has_legacy_rules = (ws / ".clinerules").exists() or (ws / ".clinerules").is_symlink()
        cline_proj_rules = (ws / ".clinerules") if cline_has_legacy_rules else (ws / ".cline/rules")
        cline_alt_rules = (ws / ".cline/rules") if cline_has_legacy_rules else (ws / ".clinerules")
        paths = ProfilePaths(
            p, proj_rules=cline_proj_rules, user_rules=home / ".cline/rules",
            proj_skills=ws / ".cline/skills", user_skills=home / ".cline/skills",
            proj_workflows=ws / ".cline/workflows", user_workflows=home / ".cline/workflows",
            proj_hooks=ws / ".cline/hooks", user_hooks=home / ".cline/hooks",
            user_mcp=cline_user_mcp, user_mcp_style="cline",
            legacy=[
                ("instructions", "project", cline_alt_rules),
                ("workflows", "project", ws / ".clinerules/workflows"),
                ("hooks", "project", ws / ".clinerules/hooks"),
                ("skills", "project", ws / ".agents/skills"),
            ],
        )
    elif p == "kilocode":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", proj_rules=ws / ".kilo/rules", user_rules=home / ".kilo/rules",
            proj_skills=ws / ".kilo/skills", user_skills=home / ".kilo/skills",
            proj_agents=ws / ".kilo/agents", user_agents=home / ".kilo/agents",
            proj_workflows=ws / ".kilo/workflows", user_workflows=home / ".kilo/workflows",
            proj_mcp=ws / ".kilo/mcp.json", user_mcp=home / ".kilo/mcp.json",
            legacy=[("skills", "project", ws / ".kilocode/skills"), ("instructions", "project", ws / ".kilocode/rules"), ("mcp", "project", ws / ".kilocode/mcp.json")],
        )
    elif p == "zed":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", user_doc=home / ".config/zed/AGENTS.md",
            proj_skills=ws / ".agents/skills", user_skills=home / ".agents/skills",
            proj_mcp=ws / ".zed/settings.json", proj_mcp_key="context_servers", proj_mcp_style="zed",
            user_mcp=home / ".config/zed/settings.json", user_mcp_key="context_servers", user_mcp_style="zed",
        )
    elif p == "opencode":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", user_doc=home / ".config/opencode/AGENTS.md",
            proj_skills=ws / ".opencode/skills", user_skills=home / ".config/opencode/skills",
            proj_cmds=ws / ".opencode/commands", user_cmds=home / ".config/opencode/commands",
            proj_agents=ws / ".opencode/agents", user_agents=home / ".config/opencode/agents",
            proj_mcp=ws / "opencode.json", proj_mcp_key="mcp", proj_mcp_style="opencode",
            user_mcp=home / ".config/opencode/opencode.json", user_mcp_key="mcp", user_mcp_style="opencode",
            legacy=[("mcp", "project", ws / ".opencode/opencode.json")],
        )
    elif p == "kimi-code":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", user_doc=khome / "AGENTS.md",
            proj_skills=ws / ".kimi-code/skills", user_skills=khome / "skills",
            proj_mcp=ws / ".kimi-code/mcp.json", user_mcp=khome / "mcp.json",
            legacy=[("instructions", "user", home / ".kimi/AGENTS.md"), ("skills", "user", home / ".kimi/skills"), ("mcp", "user", home / ".kimi/mcp.json")],
        )
    elif p == "qwen-code":
        paths = ProfilePaths(
            p, proj_doc=ws / "QWEN.md", user_doc=home / ".qwen/QWEN.md",
            proj_skills=ws / ".qwen/skills", user_skills=home / ".qwen/skills",
            proj_cmds=ws / ".qwen/commands", user_cmds=home / ".qwen/commands",
            proj_agents=ws / ".qwen/agents", user_agents=home / ".qwen/agents",
            proj_mcp=ws / ".qwen/settings.json", proj_mcp_style="qwen-code",
            user_mcp=home / ".qwen/settings.json", user_mcp_style="qwen-code",
        )
    elif p == "pi":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", user_doc=home / ".pi/agent/AGENTS.md",
            proj_skills=ws / ".pi/skills", user_skills=home / ".pi/agent/skills",
            proj_cmds=ws / ".pi/prompts", user_cmds=home / ".pi/agent/prompts",
            proj_mcp=ws / ".pi/mcp.json", proj_mcp_style="pi",
            user_mcp=home / ".pi/agent/mcp.json", user_mcp_style="pi",
            rule_manual_style="manual_skill",
        )
    elif p == "trae-cn":
        paths = ProfilePaths(
            p, proj_rules=ws / ".trae/rules",
            user_doc=home / ".trae-cn/user_rules.md", user_rules=home / ".trae-cn/rules",
            proj_skills=ws / ".trae/skills", user_skills=home / ".trae-cn/skills",
            proj_cmds=ws / ".trae/commands", user_cmds=home / ".trae-cn/commands",
            proj_agents=ws / ".trae/agents", user_agents=home / ".trae-cn/agents",
            proj_hooks=ws / ".trae/hooks.json", user_hooks=home / ".trae-cn/hooks.json",
            proj_mcp=ws / ".trae/mcp.json", user_mcp=trae_cn_mcp,
            legacy=[
                ("skills", "project", ws / ".agents/skills"),
                ("instructions", "user", home / ".trae/user_rules.md"),
                ("instructions", "user", home / ".trae/user_rules"),
                ("hooks", "user", home / ".trae/hooks.json"),
            ],
            rule_glob_style="globs_md", rule_model_style="desc_md",
            excluded_user_paths=(
                (".trae-cn/trae-jwt-token", "excluded_auth_token"),
                (".trae-cn/builtin_skills", "excluded_builtin_assets"),
                (".trae-cn/builtin", "excluded_builtin_assets"),
                (".trae-cn/hub_event_cache", "excluded_state_or_history_dir"),
                (".trae-cn/permission", "excluded_state_or_history_dir"),
                (".trae-cn/memory", "excluded_state_or_history_dir"),
            ),
        )
    elif p == "trae":
        paths = ProfilePaths(
            p, proj_rules=ws / ".trae/rules",
            user_doc=home / ".trae/user_rules.md", user_rules=home / ".trae/rules",
            proj_skills=ws / ".trae/skills", user_skills=home / ".trae/skills",
            proj_cmds=ws / ".trae/commands", user_cmds=home / ".trae/commands",
            proj_agents=ws / ".trae/agents", user_agents=home / ".trae/agents",
            proj_hooks=ws / ".trae/hooks.json", user_hooks=home / ".trae/hooks.json",
            proj_mcp=ws / ".trae/mcp.json", user_mcp=trae_intl_mcp,
            legacy=[
                ("skills", "project", ws / ".agents/skills"),
                ("instructions", "user", home / ".trae/user_rules"),
            ],
            rule_glob_style="globs_md", rule_model_style="desc_md",
            excluded_user_paths=(
                (".trae/trae-jwt-token", "excluded_auth_token"),
                (".trae/builtin_skills", "excluded_builtin_assets"),
                (".trae/builtin", "excluded_builtin_assets"),
                (".trae/hub_event_cache", "excluded_state_or_history_dir"),
                (".trae/permission", "excluded_state_or_history_dir"),
                (".trae/memory", "excluded_state_or_history_dir"),
            ),
        )
    elif p == "kiro":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", proj_rules=ws / ".kiro/steering",
            user_rules=home / ".kiro/steering",
            proj_skills=ws / ".kiro/skills", user_skills=home / ".kiro/skills",
            proj_agents=ws / ".kiro/agents", user_agents=home / ".kiro/agents",
            proj_hooks=ws / ".kiro/hooks",
            proj_mcp=ws / ".kiro/settings/mcp.json", user_mcp=home / ".kiro/settings/mcp.json",
            rule_glob_style="kiro_filematch", rule_model_style="kiro_auto", rule_manual_style="kiro_manual",
        )
    elif p == "junie":
        paths = ProfilePaths(
            p, proj_doc=ws / ".junie/AGENTS.md", proj_rules=ws / ".junie/rules",
            proj_skills=ws / ".junie/skills", user_skills=home / ".junie/skills",
            proj_agents=ws / ".junie/agents", user_agents=home / ".junie/agents",
            proj_mcp=ws / ".junie/mcp/mcp.json", user_mcp=home / ".junie/mcp/mcp.json",
            legacy=[("instructions", "project", ws / "AGENTS.md"), ("instructions", "project", ws / ".junie/guidelines.md")],
        )
    elif p == "codebuddy":
        paths = ProfilePaths(
            p, proj_doc=ws / "CODEBUDDY.md", proj_rules=ws / ".codebuddy/rules",
            user_doc=cbhome / "CODEBUDDY.md", user_rules=cbhome / "rules",
            proj_skills=ws / ".codebuddy/skills", user_skills=cbhome / "skills",
            proj_cmds=ws / ".codebuddy/commands", user_cmds=cbhome / "commands",
            proj_agents=ws / ".codebuddy/agents", user_agents=cbhome / "agents",
            proj_hooks=ws / ".codebuddy/settings.json", user_hooks=cbhome / "settings.json",
            proj_mcp=ws / ".codebuddy/.mcp.json", user_mcp=cbhome / ".mcp.json",
            legacy=[("instructions", "project", ws / "AGENTS.md"), ("mcp", "project", ws / ".mcp.json")],
            rule_glob_style="globs_md", rule_model_style="desc_md", hooks_in_settings=True,
        )
    elif p == "codebuddy-ide":
        paths = ProfilePaths(
            p, proj_rules=ws / ".codebuddy/rules", user_rules=home / ".codebuddy/rules",
            proj_skills=ws / ".codebuddy/skills", user_skills=home / ".codebuddy/skills",
            proj_cmds=ws / ".codebuddy/commands", user_cmds=home / ".codebuddy/commands",
            proj_agents=ws / ".codebuddy/agents", user_agents=home / ".codebuddy/agents",
            proj_mcp=ws / ".codebuddy/mcp.json", user_mcp=home / ".codebuddy/mcp.json",
            rule_glob_style="globs_md", rule_model_style="desc_md",
        )
    elif p == "qoder":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", proj_rules=ws / ".qoder/rules", user_rules=home / ".qoder/rules",
            proj_skills=ws / ".qoder/skills", user_skills=home / ".qoder/skills",
            proj_cmds=ws / ".qoder/commands", user_cmds=home / ".qoder/commands",
            proj_agents=ws / ".qoder/agents", user_agents=home / ".qoder/agents",
            proj_hooks=ws / ".qoder/settings.json", user_hooks=home / ".qoder/settings.json",
            proj_mcp=ws / ".qoder/settings.json", user_mcp=home / ".qoder/settings.json",
            rule_glob_style="globs_md", rule_model_style="desc_md", hooks_in_settings=True,
        )
    elif p == "qoder-cn":
        paths = ProfilePaths(
            p, proj_rules=ws / ".lingma/rules", user_rules=home / ".lingma/rules",
            proj_skills=ws / ".lingma/skills", user_skills=home / ".lingma/skills",
            proj_mcp=ws / ".lingma/mcp.json", user_mcp=home / ".lingma/mcp.json",
            legacy=[("skills", "project", ws / ".agents/skills")],
            rule_glob_style="globs_md", rule_model_style="desc_md",
        )
    elif p == "roo-code":
        paths = ProfilePaths(
            p, proj_rules=ws / ".roo/rules", user_rules=home / ".roo/rules",
            proj_skills=ws / ".roo/skills", user_skills=home / ".roo/skills",
            proj_mcp=ws / ".roo/mcp.json",
            legacy=[("instructions", "project", ws / ".roorules")],
        )
    elif p == "augment-code":
        paths = ProfilePaths(
            p, proj_rules=ws / ".augment/rules", user_rules=home / ".augment/rules",
            proj_skills=ws / ".augment/skills", user_skills=home / ".augment/skills",
            proj_cmds=ws / ".augment/commands", user_cmds=home / ".augment/commands",
            proj_agents=ws / ".augment/agents",
            proj_mcp=ws / ".augment/settings.json", user_mcp=home / ".augment/settings.json",
            legacy=[("instructions", "project", ws / ".augment-guidelines")],
            rule_glob_style="globs_md", user_rules_always_apply=True,
        )
    elif p == "factory-droid":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md",
            proj_skills=ws / ".factory/skills", user_skills=home / ".factory/skills",
            proj_cmds=ws / ".factory/commands", user_cmds=home / ".factory/commands",
            proj_agents=ws / ".factory/droids", user_agents=home / ".factory/droids",
            proj_hooks=ws / ".factory/hooks.json", user_hooks=home / ".factory/hooks.json",
            proj_mcp=ws / ".factory/mcp.json", user_mcp=home / ".factory/mcp.json",
            legacy=[("skills", "project", ws / ".agents/skills"), ("skills", "user", home / ".agents/skills")],
        )
    elif p == "continue":
        paths = ProfilePaths(
            p, proj_rules=ws / ".continue/rules", proj_cmds=ws / ".continue/prompts",
            rule_glob_style="globs_md", rule_model_style="desc_md",
        )
    elif p == "amp":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", proj_skills=ws / ".agents/skills",
            user_skills=home / ".config/agents/skills",
            user_mcp=home / ".config/amp/settings.json", user_mcp_key="amp.mcpServers",
            legacy=[("skills", "project", ws / ".claude/skills")],
        )
    elif p == "goose":
        paths = ProfilePaths(
            p, proj_doc=ws / ".goosehints", user_doc=home / ".config/goose/.goosehints",
            proj_skills=ws / ".goose/skills",
            legacy=[("skills", "project", ws / ".agents/skills")],
        )
    elif p == "devin":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", user_doc=home / ".config/devin/AGENTS.md",
            proj_rules=ws / ".devin/rules", proj_skills=ws / ".devin/skills",
            user_skills=home / ".config/devin/skills", proj_mcp=ws / ".devin/mcp_config.json",
        )
    elif p == "warp":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", proj_skills=ws / ".agents/skills",
            user_skills=home / ".agents/skills",
            legacy=[("instructions", "project", ws / "WARP.md")],
        )
    elif p == "openhands":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", proj_skills=ws / ".agents/skills",
            user_skills=home / ".openhands/skills",
            legacy=[("skills", "project", ws / ".openhands/skills")],
        )
    elif p == "aider":
        paths = ProfilePaths(
            p, proj_doc=ws / "CONVENTIONS.md",
        )
    elif p == "comate":
        paths = ProfilePaths(
            p, proj_rules=ws / ".comate/rules", user_rules=home / ".comate/rules",
            proj_skills=ws / ".comate/skills", user_skills=home / ".comate/skills",
            proj_agents=ws / ".comate/agents", user_agents=home / ".comate/agents",
            rule_glob_style="globs_md", rule_model_style="desc_md",
        )
    elif p == "minimax-code":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", user_doc=home / ".minimax/AGENTS.md",
            proj_skills=ws / ".minimax/skills", user_skills=home / ".minimax/skills",
            proj_mcp=ws / ".minimax/mcp.json", user_mcp=home / ".minimax/mcp.json",
        )
    elif p == "mistral-vibe":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", proj_skills=ws / ".vibe/skills",
            user_skills=home / ".vibe/skills", proj_agents=ws / ".vibe/agents",
            user_agents=home / ".vibe/agents",
            proj_mcp=ws / ".vibe/config.toml", proj_mcp_key="mcp_servers", proj_mcp_style="codex_toml",
            user_mcp=home / ".vibe/config.toml", user_mcp_key="mcp_servers", user_mcp_style="codex_toml",
            legacy=[("skills", "project", ws / ".agents/skills")],
        )
    elif p == "crush":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", proj_skills=ws / ".crush/skills",
            user_skills=home / ".config/crush/skills",
            proj_mcp=ws / "crush.json", proj_mcp_key="mcp", proj_mcp_style="opencode",
            user_mcp=home / ".config/crush/crush.json", user_mcp_key="mcp", user_mcp_style="opencode",
            legacy=[("instructions", "project", ws / "CRUSH.md"), ("mcp", "project", ws / ".crush.json")],
        )
    elif p == "forge":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", proj_skills=ws / ".forge/skills",
            user_skills=home / ".forge/skills", proj_cmds=ws / ".forge/commands",
            proj_agents=ws / ".forge/agents",
        )
    elif p == "codely":
        paths = ProfilePaths(
            p, proj_doc=ws / "CODELY.md", proj_skills=ws / ".codely-cli/skills",
            user_skills=home / ".codely-cli/skills", proj_cmds=ws / ".codely-cli/commands",
            proj_agents=ws / ".codely-cli/agents",
            proj_mcp=ws / ".codely-cli/mcp.json", user_mcp=home / ".codely-cli/mcp.json",
        )
    elif p == "zcode":
        paths = ProfilePaths(
            p, proj_doc=ws / "AGENTS.md", proj_rules=ws / ".zcode/rules",
            user_rules=home / ".zcode/rules", proj_skills=ws / ".zcode/skills",
            user_skills=home / ".zcode/skills",
            proj_mcp=ws / ".zcode/mcp.json", user_mcp=home / ".zcode/mcp.json",
        )
    else:
        raise KeyError(p)
    paths.user_product_root = configured
    return paths


def configured_product_roots(profiles: Iterable[str], ws: Path, home: Path) -> tuple[Path, ...]:
    candidates = (get_profile_paths(profile, ws, home).user_product_root for profile in dict.fromkeys(profiles))
    return tuple(root for root in candidates if root is not None)


@dataclass
class DiscoveredRule:
    slug: str
    scope: str
    kind: str
    body: str
    globs: list[str] = field(default_factory=list)
    description: str = ""
    source_path: Path = field(default_factory=Path)
    source_profile: str = ""
    directory_scoped: bool = False
    is_override: bool = False


def rule_deferral(rule: DiscoveredRule) -> str | None:
    if rule.directory_scoped:
        return "directory_scope_requires_manual_mapping"
    if rule.source_profile == "claude-code" and re.search(r"(?<![\w\\])@\S", rule.body):
        return "claude_import_dependencies_require_manual_mapping"
    return None


@dataclass
class DiscoveredSkill:
    name: str
    scope: str
    directory: Path
    meta: dict[str, Any]
    body: str
    digest: str
    source_profile: str
    auth_root: Path | None = None
    verified_files: dict[Path, tuple[bytes, bool]] | None = None


@dataclass
class DiscoveredDocItem:
    category: str
    name: str
    scope: str
    path: Path
    content: bytes
    source_profile: str
    executable: bool = False
    subkind: str = ""
    secrets: list[dict[str, str]] = field(default_factory=list)


@dataclass
class DiscoveredEnvFile:
    name: str
    scope: str
    path: Path
    raw_text: str
    secrets: list[dict[str, str]]


@dataclass
class ProfileInventory:
    profile: str
    rules: list[DiscoveredRule] = field(default_factory=list)
    skills: list[DiscoveredSkill] = field(default_factory=list)
    mcp_servers: dict[str, list[NormalizedMcp]] = field(default_factory=lambda: {"project": [], "user": []})
    doc_items: list[DiscoveredDocItem] = field(default_factory=list)
    env_files: list[DiscoveredEnvFile] = field(default_factory=list)
    excluded: list[dict[str, str]] = field(default_factory=list)

    def has_any(self) -> bool:
        return bool(self.rules or self.skills or self.mcp_servers["project"] or self.mcp_servers["user"] or self.doc_items or self.env_files)


def logical_path_str(path: Path, workspace: Path, home: Path) -> str:
    r, w, h = path.resolve(strict=False), workspace.resolve(strict=False), home.resolve(strict=False)
    if r.is_relative_to(w):
        rel = r.relative_to(w).as_posix()
        return f"$WORKSPACE/{rel}" if rel != "." else "$WORKSPACE"
    if r.is_relative_to(h):
        rel = r.relative_to(h).as_posix()
        return f"$HOME/{rel}" if rel != "." else "$HOME"
    return path.name


def scan_excluded_nearby(base: Path, workspace: Path, home: Path, out: list[dict[str, str]]) -> None:
    if not base.exists() or base.is_symlink() or not base.is_dir():
        return
    seen = {x["path"] for x in out}
    for entry in sorted(base.iterdir()):
        lp = logical_path_str(entry, workspace, home)
        if lp in seen:
            continue
        if entry.is_dir() and entry.name in EXCLUDED_DIR_NAMES:
            out.append({"path": lp, "reason": "excluded_state_or_history_dir"})
            seen.add(lp)
        elif entry.is_file() and (entry.name in EXCLUDED_FILE_NAMES or entry.name.endswith(EXCLUDED_SUFFIXES)):
            out.append({"path": lp, "reason": "excluded_history_or_db_file"})
            seen.add(lp)


def parse_rule_files(path: Path, scope: str, profile: str, *, native_rule: bool = False) -> list[DiscoveredRule]:
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return []
    bname = path.name
    for suf in (".instructions.md", ".mdc", ".md"):
        if bname.endswith(suf) and len(bname) > len(suf):
            bname = bname[: -len(suf)]
            break
    slug = slugify(bname)
    is_override = (path.name == "AGENTS.override.md")
    root_names = {
        "AGENTS.md", "AGENTS.override.md", "CLAUDE.md", "CLAUDE.local.md", "GEMINI.md",
        "QWEN.md", "CODEBUDDY.md", "guidelines.md", "copilot-instructions.md",
        ".cursorrules", ".windsurfrules", ".augment-guidelines", "global_rules.md",
        "user_rules.md", "user_rules", ".goosehints", "WARP.md", "CONVENTIONS.md",
        "CRUSH.md", "CODELY.md",
    }
    zed_native = profile == "zed" and path.name in {".rules", "AGENT.md"}
    claude_rule = profile == "claude-code" and native_rule
    if not claude_rule and (path.name in root_names or zed_native or (path.name == ".clinerules" and path.is_file())):
        base_id = slugify(f"{scope}-{path.name}")

        def root_rule(rule_id: str, body: str) -> DiscoveredRule:
            return DiscoveredRule(rule_id, scope, "always_on", body, source_path=path,
                                  source_profile=profile, is_override=is_override)

        sections: list[DiscoveredRule] = []
        outside_parts: list[str] = []
        end = 0
        for match in SECTION_RE.finditer(text):
            outside_parts.append(text[end:match.start()])
            sections.append(root_rule(match.group(1), match.group(3).strip() + "\n"))
            end = match.end()
        if not sections:
            return [root_rule(base_id, text)]
        outside_parts.append(text[end:])
        outside = "".join(outside_parts).strip()
        if outside:
            sections.insert(0, root_rule(base_id, outside + "\n"))
        return sections

    meta, body = parse_frontmatter(text)
    if not meta and not text.startswith("---"):
        return [DiscoveredRule(slug, scope, "always_on", text, source_path=path, source_profile=profile)]
    if claude_rule:
        globs = split_globs(meta.get("paths"))
        kind = "glob_scoped" if globs else "always_on"
        return [DiscoveredRule(slug, scope, kind, body if body.strip() else text, globs=globs,
                               source_path=path, source_profile=profile)]
    if profile == "kiro" and native_rule:
        inc = str(meta.get("inclusion") or "").strip().lower()
        fpat = split_globs(meta.get("fileMatchPattern"))
        kdesc = str(meta.get("description") or "").strip()
        if inc == "filematch" and fpat:
            return [DiscoveredRule(slug, scope, "glob_scoped", body if body.strip() else text, globs=fpat, description=kdesc, source_path=path, source_profile=profile)]
        if inc == "auto":
            return [DiscoveredRule(slug, scope, "model_selected", body if body.strip() else text, description=kdesc, source_path=path, source_profile=profile)]
        if inc == "manual":
            return [DiscoveredRule(slug, scope, "manual", body if body.strip() else text, description=kdesc, source_path=path, source_profile=profile)]
        if inc == "always":
            return [DiscoveredRule(slug, scope, "always_on", body if body.strip() else text, description=kdesc, source_path=path, source_profile=profile)]
    always = meta.get("alwaysApply") is True or str(meta.get("trigger", "")).lower() == "always_on"
    globs = split_globs(meta.get("globs") or meta.get("glob") or meta.get("paths") or meta.get("applyTo"))
    desc = str(meta.get("description") or "").strip()
    trigger = str(meta.get("trigger", "")).lower()
    if profile == "antigravity" and native_rule and trigger in ("always_on", "glob", "model_decision", "manual"):
        if trigger == "always_on":
            kind = "always_on"
        elif trigger == "glob":
            kind = "glob_scoped" if globs else "manual"
        elif trigger == "model_decision":
            kind = "model_selected"
        else:
            kind = "manual"
        return [DiscoveredRule(slug, scope, kind, body if body.strip() else text, globs=globs, description=desc, source_path=path, source_profile=profile)]
    if always:
        kind = "always_on"
    elif globs:
        kind = "glob_scoped"
    elif trigger == "manual":
        kind = "manual"
    elif desc or trigger == "model_decision":
        kind = "model_selected"
    elif path.suffix == ".mdc":
        kind = "manual"
    else:
        kind = "always_on"
    return [DiscoveredRule(slug, scope, kind, body if body.strip() else text, globs=globs, description=desc, source_path=path, source_profile=profile)]


def _record_broken_symlink(p: Path, workspace: Path, home: Path, excluded: list[dict[str, str]]) -> bool:
    if p.is_symlink() and not p.exists():
        lp = logical_path_str(p, workspace, home)
        if not any(x.get("path") == lp for x in excluded):
            excluded.append({"path": lp, "reason": "broken_symlink"})
        return True
    return False


def compute_skill_digest(skill_dir: Path, auth_root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(skill_dir.rglob("*")):
        if p.is_symlink() and not p.exists():
            continue
        validate_contained(p, auth_root, f"skill:{skill_dir.name}")
        if p.is_file() and not is_excluded_asset(p, skill_dir):
            h.update(p.relative_to(skill_dir).as_posix().encode("utf-8") + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def read_mcp_file(path: Path, key_path: str, style: str, fmt: str = "auto") -> dict[str, NormalizedMcp]:
    if not path.exists() or not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return {}
    afmt = ("toml" if path.suffix.lower() == ".toml" else "jsonc") if fmt == "auto" else fmt
    if afmt == "toml":
        doc = tomllib.loads(text)
        raw_s = get_nested_dict(doc, split_key_path(key_path or "mcp_servers"))
        return {str(k): normalize_mcp_entry(str(k), v, "codex_toml") for k, v in raw_s.items() if isinstance(v, dict)}
    doc = load_jsonc(text)
    if not isinstance(doc, dict):
        return {}
    if style == "opencode" and key_path == "mcp":
        mv = doc.get("mcp")
        raw_s = mv["servers"] if (isinstance(mv, dict) and isinstance(mv.get("servers"), dict)) else (mv if isinstance(mv, dict) else {})
    else:
        raw_s = get_nested_dict(doc, split_key_path(key_path))
    return {str(k): normalize_mcp_entry(str(k), v, style) for k, v in raw_s.items() if isinstance(v, dict)}


CLAUDE_STRIP_SETTINGS_KEYS = frozenset({
    "permissions", "skipDangerousModePermissionPrompt", "bypassPermissions",
    "hooks", "apiKeyHelper", "awsAuthRefresh", "awsCredentialExport", "otelHeadersHelper",
})
ANTIGRAVITY_STRIP_USER_SETTINGS = frozenset({
    "permissionPreset", "autoExecutionPolicy", "browserJsExecutionPolicy",
    "nonWorkspaceFileAccessPolicy", "enableTerminalSandbox",
    "permissionGrantsV2Migrated", "sandboxEnabledAtV2Migration",
    "remoteControlEnabled", "remoteControlHostname", "resolvedPermissions",
})
ANTIGRAVITY_STRIP_CLI_SETTINGS = frozenset({
    "toolPermission", "agentMode", "enableTerminalSandbox", "allowNonWorkspaceAccess",
})
CODEX_STRIP_SETTINGS_KEYS = frozenset({
    "approval_policy", "approvals_reviewer", "sandbox_mode",
    "projects", "notify", "mcp_servers",
})


def claude_project_slug(path: Path) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", str(path.resolve()))


def _append_excluded(out: list[dict[str, str]], path: Path, workspace: Path, home: Path, reason: str) -> None:
    lp = logical_path_str(path, workspace, home)
    if not any(x.get("path") == lp and x.get("reason") == reason for x in out):
        out.append({"path": lp, "reason": reason})


def _strip_secret_keys_from_dict(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {
            k: _strip_secret_keys_from_dict(v)
            for k, v in obj.items()
            if not SENSITIVE_KEY_RE.search(str(k))
        }
    if isinstance(obj, list):
        return [_strip_secret_keys_from_dict(v) for v in obj]
    return obj


def _toml_inline_value(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        return repr(val)
    if isinstance(val, str):
        return toml_str(val)
    if isinstance(val, list):
        return "[" + ", ".join(_toml_inline_value(x) for x in val if x is not None) + "]"
    if isinstance(val, dict):
        items = ", ".join(f"{toml_key(str(k))} = {_toml_inline_value(v)}" for k, v in val.items() if v is not None)
        return "{ " + items + " }"
    return toml_str(str(val))


def render_toml_document(doc: dict[str, Any]) -> str:
    lines: list[str] = []

    def _emit_table(tbl: dict[str, Any], prefix: list[str]) -> None:
        scalars: list[tuple[str, Any]] = []
        subtables: list[tuple[str, dict[str, Any]]] = []
        arrays_of_tables: list[tuple[str, list[dict[str, Any]]]] = []
        for k, v in tbl.items():
            if v is None:
                continue
            if isinstance(v, dict):
                subtables.append((str(k), v))
            elif isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
                arrays_of_tables.append((str(k), v))
            else:
                scalars.append((str(k), v))
        if prefix and (scalars or not subtables and not arrays_of_tables):
            lines.append("[" + ".".join(toml_key(p) for p in prefix) + "]")
        for k, v in scalars:
            lines.append(f"{toml_key(k)} = {_toml_inline_value(v)}")
        if prefix and scalars:
            lines.append("")
        elif not prefix and scalars and (subtables or arrays_of_tables):
            lines.append("")
        for k, aot in arrays_of_tables:
            for item in aot:
                lines.append("[[" + ".".join(toml_key(p) for p in [*prefix, k]) + "]]")
                for ik, iv in item.items():
                    if iv is not None and not isinstance(iv, dict):
                        lines.append(f"{toml_key(str(ik))} = {_toml_inline_value(iv)}")
                lines.append("")
                for ik, iv in item.items():
                    if isinstance(iv, dict):
                        _emit_table(iv, [*prefix, k, str(ik)])
        for k, sub in subtables:
            _emit_table(sub, [*prefix, k])

    _emit_table(doc, [])
    text = "\n".join(lines).rstrip()
    return (text + "\n") if text else ""


def _scan_and_redact_dict_secrets(obj: Any, *, prefix: str = "", redact: bool = False) -> tuple[Any, list[dict[str, str]]]:
    secrets: list[dict[str, str]] = []
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            sk = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, str) and is_secret_kv(str(k), v) and (SENSITIVE_KEY_RE.search(str(k)) or SECRET_VALUE_RE.search(v)):
                secrets.append({"name": sk, "sha256_prefix": sha256_prefix(v)})
                out[k] = f"${{{slugify(str(k)).upper().replace('-', '_')}}}" if redact else v
            elif isinstance(v, (dict, list)):
                nv, ns = _scan_and_redact_dict_secrets(v, prefix=sk, redact=redact)
                secrets.extend(ns)
                out[k] = nv
            else:
                out[k] = v
        return out, secrets
    if isinstance(obj, list):
        out_l: list[Any] = []
        for idx, item in enumerate(obj):
            ni, ns = _scan_and_redact_dict_secrets(item, prefix=f"{prefix}[{idx}]", redact=redact)
            secrets.extend(ns)
            out_l.append(ni)
        return out_l, secrets
    return obj, secrets


def _collect_dir_doc_items(
    base_dir: Path, *, category: str, scope: str, profile: str, auth_root: Path,
    workspace: Path, home: Path, inv: ProfileInventory, prefix: str = "", subkind: str = "",
) -> None:
    if not (base_dir.exists() or base_dir.is_symlink()):
        return
    if _record_broken_symlink(base_dir, workspace, home, inv.excluded):
        return
    validate_contained(base_dir, auth_root, f"{category}_dir")
    if not base_dir.is_dir():
        return
    for root, dirs, files in os.walk(base_dir, followlinks=False):
        rpath = Path(root)
        kept_dirs: list[str] = []
        for d in sorted(dirs):
            dp = rpath / d
            if d in EXCLUDED_DIR_NAMES:
                _append_excluded(inv.excluded, dp, workspace, home, "excluded_state_or_history_dir")
                continue
            if _record_broken_symlink(dp, workspace, home, inv.excluded):
                continue
            validate_contained(dp, auth_root, f"{category}:{d}")
            kept_dirs.append(d)
        dirs[:] = kept_dirs
        for fname in sorted(files):
            fp = rpath / fname
            if _record_broken_symlink(fp, workspace, home, inv.excluded):
                continue
            validate_contained(fp, auth_root, f"{category}:{fname}")
            if is_excluded_asset(fp, base_dir):
                _append_excluded(inv.excluded, fp, workspace, home, "excluded_history_or_db_file")
                continue
            rel = fp.relative_to(base_dir).as_posix()
            item_name = f"{prefix}/{rel}" if prefix else rel
            is_exec = os.name != "nt" and bool(fp.stat().st_mode & stat.S_IXUSR)
            inv.doc_items.append(DiscoveredDocItem(
                category, item_name, scope, fp, fp.read_bytes(), profile,
                executable=is_exec, subkind=subkind,
            ))


def _discover_antigravity_extras(
    workspace: Path, home: Path, wp: bool, wu: bool, categories: set[str], inv: ProfileInventory,
) -> None:
    if wu:
        for ex_p, ex_r in (
            (home / ".gemini/antigravity/conversations", "excluded_state_or_history_dir"),
            (home / ".gemini/antigravity/brain", "excluded_state_or_history_dir"),
            (home / ".gemini/config/.subagent_sessions", "excluded_state_or_history_dir"),
            (home / ".gemini/config/projects", "excluded_state_or_history_dir"),
            (home / ".gemini/jetski-standalone-oauth-token", "excluded_oauth_or_session_state"),
        ):
            if ex_p.exists():
                _append_excluded(inv.excluded, ex_p, workspace, home, ex_r)
        scan_excluded_nearby(home / ".gemini/antigravity", workspace, home, inv.excluded)

    if "plugins" in categories:
        for psc, pdir, proot in (
            ("project", workspace / ".agents/plugins" if wp else None, workspace),
            ("user", home / ".gemini/config/plugins" if wu else None, home),
        ):
            if pdir is None or not (pdir.exists() or pdir.is_symlink()):
                continue
            if _record_broken_symlink(pdir, workspace, home, inv.excluded):
                continue
            validate_contained(pdir, proot, "plugins_dir")
            if pdir.is_dir():
                for entry in sorted(pdir.iterdir()):
                    if _record_broken_symlink(entry, workspace, home, inv.excluded):
                        continue
                    validate_contained(entry, proot, f"plugin:{entry.name}")
                    if entry.is_dir():
                        _collect_dir_doc_items(
                            entry, category="plugins", scope=psc, profile="antigravity",
                            auth_root=proot, workspace=workspace, home=home, inv=inv,
                            prefix=entry.name, subkind="plugin_file",
                        )
        if wu:
            cfg = home / ".gemini/config/config.json"
            if cfg.exists() or cfg.is_symlink():
                if not _record_broken_symlink(cfg, workspace, home, inv.excluded):
                    validate_contained(cfg, home, "antigravity_config_json")
                    if cfg.is_file():
                        cdoc = load_jsonc(cfg.read_text(encoding="utf-8"))
                        if isinstance(cdoc, dict) and isinstance(cdoc.get("plugins"), dict) and cdoc["plugins"]:
                            san = _strip_secret_keys_from_dict(cdoc["plugins"])
                            inv.doc_items.append(DiscoveredDocItem(
                                "plugins", "antigravity-plugins-registry.json", "user", cfg,
                                (json.dumps({"plugins": san}, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
                                "antigravity", subkind="antigravity_plugins_registry",
                            ))

    if "manifests" in categories:
        for msc, mdir, mroot in (
            ("project", workspace / ".agents" if wp else None, workspace),
            ("user", home / ".gemini/config" if wu else None, home),
        ):
            if mdir is None or not mdir.is_dir():
                continue
            for mname in ("skills.json", "rules.json", "agents.json", "plugins.json"):
                mp = mdir / mname
                if mp.exists() or mp.is_symlink():
                    if _record_broken_symlink(mp, workspace, home, inv.excluded):
                        continue
                    validate_contained(mp, mroot, f"manifest:{mname}")
                    if mp.is_file():
                        inv.doc_items.append(DiscoveredDocItem("manifests", mname, msc, mp, mp.read_bytes(), "antigravity"))

    if "scripts" in categories and wu:
        _collect_dir_doc_items(
            home / ".gemini/config/scripts", category="scripts", scope="user",
            profile="antigravity", auth_root=home, workspace=workspace, home=home, inv=inv,
        )

    if "sidecars" in categories and wu:
        _collect_dir_doc_items(
            home / ".gemini/config/sidecars", category="sidecars", scope="user",
            profile="antigravity", auth_root=home, workspace=workspace, home=home, inv=inv,
        )

    if "settings" in categories and wu:
        cfg = home / ".gemini/config/config.json"
        if cfg.exists() or cfg.is_symlink():
            if not _record_broken_symlink(cfg, workspace, home, inv.excluded):
                validate_contained(cfg, home, "antigravity_config_json")
                if cfg.is_file():
                    cdoc = load_jsonc(cfg.read_text(encoding="utf-8"))
                    us = cdoc.get("userSettings") if isinstance(cdoc, dict) else None
                    if isinstance(us, dict) and us:
                        stripped = [k for k in us if k in ANTIGRAVITY_STRIP_USER_SETTINGS]
                        if stripped:
                            _append_excluded(inv.excluded, cfg, workspace, home, f"stripped_non_portable_settings:{','.join(sorted(stripped))}")
                        kept = {k: v for k, v in us.items() if k not in ANTIGRAVITY_STRIP_USER_SETTINGS}
                        if kept:
                            inv.doc_items.append(DiscoveredDocItem(
                                "settings", "config-user-settings.json", "user", cfg,
                                (json.dumps({"userSettings": kept}, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
                                "antigravity", subkind="antigravity_config_settings",
                            ))
        cli_st = home / ".gemini/antigravity-cli/settings.json"
        if (cli_st.exists() or cli_st.is_symlink()) and not _record_broken_symlink(cli_st, workspace, home, inv.excluded):
            validate_contained(cli_st, home, "antigravity_cli_settings")
            if cli_st.is_file():
                sdoc = load_jsonc(cli_st.read_text(encoding="utf-8"))
                if isinstance(sdoc, dict) and sdoc:
                    kept = {k: v for k, v in sdoc.items() if k not in ANTIGRAVITY_STRIP_CLI_SETTINGS}
                    if kept:
                        inv.doc_items.append(DiscoveredDocItem(
                            "settings", "cli-settings.json", "user", cli_st,
                            (json.dumps(kept, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
                            "antigravity", subkind="antigravity_cli_settings",
                        ))
        cli_kb = home / ".gemini/antigravity-cli/keybindings.json"
        if (cli_kb.exists() or cli_kb.is_symlink()) and not _record_broken_symlink(cli_kb, workspace, home, inv.excluded):
            validate_contained(cli_kb, home, "antigravity_cli_keybindings")
            if cli_kb.is_file() and cli_kb.read_text(encoding="utf-8").strip():
                inv.doc_items.append(DiscoveredDocItem(
                    "settings", "cli-keybindings.json", "user", cli_kb, cli_kb.read_bytes(),
                    "antigravity", subkind="antigravity_cli_keybindings",
                ))


def _discover_claude_extras(
    pp: ProfilePaths, workspace: Path, home: Path, wp: bool, wu: bool, categories: set[str], inv: ProfileInventory,
) -> None:
    cchome = pp.user_product_root or (home / ".claude")
    croot = pp.contained_root(cchome, "user", workspace, home)
    if wu:
        for ex_p, ex_r in (
            (cchome / "plugins/cache", "excluded_state_or_history_dir"),
            (cchome / "plugins/store", "excluded_state_or_history_dir"),
            (cchome / "plugins/plugin-directory-cache-v2.json", "excluded_cache_file"),
        ):
            if ex_p.exists():
                _append_excluded(inv.excluded, ex_p, workspace, home, ex_r)

    if "hooks" in categories and wp:
        local_st = workspace / ".claude/settings.local.json"
        if (local_st.exists() or local_st.is_symlink()) and not _record_broken_symlink(local_st, workspace, home, inv.excluded):
            validate_contained(local_st, workspace, "claude_local_hooks")
            if local_st.is_file():
                doc = load_jsonc(local_st.read_text(encoding="utf-8"))
                if isinstance(doc, dict) and doc.get("hooks"):
                    inv.doc_items.append(DiscoveredDocItem(
                        "hooks", "claude-hooks.local.json", "project", local_st,
                        (json.dumps({"hooks": doc["hooks"]}, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
                        "claude-code", subkind="claude_local_hooks_json",
                    ))

    if "settings" in categories:
        st_cands = [
            ("project", workspace / ".claude/settings.json" if wp else None, workspace),
            ("project", workspace / ".claude/settings.local.json" if wp else None, workspace),
            ("user", cchome / "settings.json" if wu else None, croot),
        ]
        for ssc, spth, sroot in st_cands:
            if spth is None or not (spth.exists() or spth.is_symlink()):
                continue
            if _record_broken_symlink(spth, workspace, home, inv.excluded):
                continue
            validate_contained(spth, sroot, f"claude_settings:{spth.name}")
            if not spth.is_file():
                continue
            sdoc = load_jsonc(spth.read_text(encoding="utf-8"))
            if not isinstance(sdoc, dict):
                continue
            stripped = [k for k in sdoc if k in CLAUDE_STRIP_SETTINGS_KEYS]
            if stripped:
                _append_excluded(inv.excluded, spth, workspace, home, f"stripped_non_portable_settings:{','.join(sorted(stripped))}")
            kept = {k: v for k, v in sdoc.items() if k not in CLAUDE_STRIP_SETTINGS_KEYS}
            if not kept:
                continue
            _, sec_list = _scan_and_redact_dict_secrets(kept.get("env", {}), prefix="env", redact=False)
            inv.doc_items.append(DiscoveredDocItem(
                "settings", spth.name, ssc, spth,
                (json.dumps(kept, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
                "claude-code", subkind="claude_settings", secrets=sec_list,
            ))

    if "plugins" in categories and wu:
        for fname in ("installed_plugins.json", "known_marketplaces.json"):
            plug_p = cchome / "plugins" / fname
            if (plug_p.exists() or plug_p.is_symlink()) and not _record_broken_symlink(plug_p, workspace, home, inv.excluded):
                validate_contained(plug_p, croot, f"claude_plugin:{fname}")
                if plug_p.is_file():
                    inv.doc_items.append(DiscoveredDocItem(
                        "plugins", fname, "user", plug_p, plug_p.read_bytes(),
                        "claude-code", subkind="claude_plugin_registry",
                    ))

    if "memory" in categories and wp:
        mem_dir = cchome / "projects" / claude_project_slug(workspace) / "memory"
        if (mem_dir.exists() or mem_dir.is_symlink()) and not _record_broken_symlink(mem_dir, workspace, home, inv.excluded):
            validate_contained(mem_dir, croot, "claude_project_memory")
            if mem_dir.is_dir():
                for f in sorted(mem_dir.rglob("*")):
                    if _record_broken_symlink(f, workspace, home, inv.excluded):
                        continue
                    validate_contained(f, home, f"claude_memory:{f.name}")
                    if f.is_file() and f.suffix == ".md" and not is_excluded_asset(f, mem_dir):
                        inv.doc_items.append(DiscoveredDocItem(
                            "memory", f.relative_to(mem_dir).as_posix(), "project", f,
                            f.read_bytes(), "claude-code", subkind="claude_project_memory",
                        ))


def _discover_codex_extras(
    pp: ProfilePaths, workspace: Path, home: Path, wp: bool, wu: bool, categories: set[str], inv: ProfileInventory,
) -> None:
    chome = pp.user_mcp.parent if pp.user_mcp else (home / ".codex")
    croot = pp.contained_root(chome, "user", workspace, home)
    if wu:
        for ex_p, ex_r in (
            (chome / "memories", "excluded_generated_memory"),
            (chome / "memories_v2", "excluded_generated_memory"),
            (chome / "auth.json", "excluded_oauth_or_session_state"),
            (chome / "archived_sessions", "excluded_state_or_history_dir"),
        ):
            if ex_p.exists():
                _append_excluded(inv.excluded, ex_p, workspace, home, ex_r)

    if "scripts" in categories and wu:
        _collect_dir_doc_items(
            chome / "scripts", category="scripts", scope="user",
            profile="codex", auth_root=croot, workspace=workspace, home=home, inv=inv,
        )

    if "hooks" in categories:
        for rsc, rdir, rroot in (
            ("project", workspace / ".codex/rules" if wp else None, workspace),
            ("user", chome / "rules" if wu else None, croot),
        ):
            if rdir is None or not (rdir.exists() or rdir.is_symlink()):
                continue
            if _record_broken_symlink(rdir, workspace, home, inv.excluded):
                continue
            validate_contained(rdir, rroot, "codex_rules_dir")
            if rdir.is_dir():
                for f in sorted(rdir.rglob("*")):
                    if _record_broken_symlink(f, workspace, home, inv.excluded):
                        continue
                    validate_contained(f, rroot, f"codex_rule:{f.name}")
                    if f.is_file() and f.suffix == ".rules" and not is_excluded_asset(f, rdir):
                        inv.doc_items.append(DiscoveredDocItem(
                            "hooks", f.relative_to(rdir).as_posix(), rsc, f, f.read_bytes(),
                            "codex", subkind="codex_policy_rule",
                        ))

    if "settings" in categories:
        for ssc, cpth, sroot in (
            ("project", pp.proj_mcp if wp else None, workspace),
            ("user", pp.user_mcp if wu else None, croot),
        ):
            if cpth is None or not (cpth.exists() or cpth.is_symlink()):
                continue
            if _record_broken_symlink(cpth, workspace, home, inv.excluded):
                continue
            validate_contained(cpth, sroot, f"codex_settings:{cpth.name}")
            if not cpth.is_file():
                continue
            text = cpth.read_text(encoding="utf-8")
            if not text.strip():
                continue
            tdoc = tomllib.loads(text)
            stripped = [k for k in tdoc if k in CODEX_STRIP_SETTINGS_KEYS]
            if stripped:
                _append_excluded(inv.excluded, cpth, workspace, home, f"stripped_non_portable_settings:{','.join(sorted(stripped))}")
            kept = {k: v for k, v in tdoc.items() if k not in CODEX_STRIP_SETTINGS_KEYS}
            if not kept:
                continue
            _, sec_list = _scan_and_redact_dict_secrets(kept, redact=False)
            rendered = render_toml_document(kept)
            if rendered:
                inv.doc_items.append(DiscoveredDocItem(
                    "settings", "config.toml", ssc, cpth, rendered.encode("utf-8"),
                    "codex", subkind="codex_toml_settings", secrets=sec_list,
                ))


def _scan_declared_exclusions(
    pp: ProfilePaths, workspace: Path, home: Path, wp: bool, wu: bool, inv: ProfileInventory,
) -> None:
    """Record excluded auth/cache/built-in paths declared on ProfilePaths without per-IDE code."""
    seen = {x["path"] for x in inv.excluded}
    scan_dirs = [workspace / f".{pp.profile.split('-')[0]}", home / f".{pp.profile.split('-')[0]}"]
    for cand_path in (
        pp.proj_doc, pp.proj_rules, pp.proj_skills, pp.proj_cmds, pp.proj_agents,
        pp.proj_workflows, pp.proj_hooks, pp.proj_mcp,
        pp.user_doc, pp.user_rules, pp.user_skills, pp.user_cmds, pp.user_agents,
        pp.user_workflows, pp.user_hooks, pp.user_mcp, pp.user_memory,
    ):
        if cand_path is None:
            continue
        pdir = cand_path.parent if cand_path.suffix else cand_path
        if pdir not in scan_dirs and pdir != workspace and pdir != home:
            scan_dirs.append(pdir)
    if pp.user_product_root is not None and pp.user_product_root not in scan_dirs:
        scan_dirs.append(pp.user_product_root)
    if pp.profile == "antigravity":
        for extra in (home / ".gemini/antigravity", home / ".gemini/config"):
            if extra not in scan_dirs:
                scan_dirs.append(extra)
    for sdir in scan_dirs:
        is_w = sdir.is_relative_to(workspace)
        if (wp and is_w) or (wu and not is_w):
            scan_excluded_nearby(sdir, workspace, home, inv.excluded)
    if wp:
        scan_excluded_nearby(workspace, workspace, home, inv.excluded)
    if wu:
        for rel_p, reason in pp.excluded_user_paths:
            cand = home / rel_p
            if cand.exists() or cand.is_symlink():
                lp = logical_path_str(cand, workspace, home)
                if lp not in seen:
                    _append_excluded(inv.excluded, cand, workspace, home, reason)
                    seen.add(lp)


def discover_profile(profile: str, workspace: Path, home: Path, scope: str, categories: set[str]) -> ProfileInventory:
    pp = get_profile_paths(profile, workspace, home)
    inv = ProfileInventory(profile=pp.profile)
    wp, wu = scope in ("project", "all"), scope in ("user", "all")

    _scan_declared_exclusions(pp, workspace, home, wp, wu, inv)

    if "instructions" in categories:
        seen_rp: set[Path] = set()
        cands: list[tuple[str, Path, Path]] = []

        def _collect_rule_path(sc: str, pth: Path | None, root: Path) -> None:
            if pth is None or not (pth.exists() or pth.is_symlink()):
                return
            if _record_broken_symlink(pth, workspace, home, inv.excluded):
                return
            validate_contained(pth, root, f"rule:{pth.name}")
            if pth.is_file():
                cands.append((sc, pth, root))
            elif pth.is_dir():
                for f in sorted(pth.rglob("*")):
                    if _record_broken_symlink(f, workspace, home, inv.excluded):
                        continue
                    validate_contained(f, root, f"rule:{f.name}")
                    if f.is_file() and f.suffix in (".mdc", ".md"):
                        if is_excluded_asset(f, root):
                            lp = logical_path_str(f, workspace, home)
                            if not any(x.get("path") == lp for x in inv.excluded):
                                inv.excluded.append({"path": lp, "reason": "excluded_history_or_db_file"})
                            continue
                        cands.append((sc, f, root))

        if wp:
            project_doc = pp.proj_doc
            if pp.profile == "zed":
                project_doc = next((workspace / n for n in _ZED_PROJECT_INSTRUCTIONS if (workspace / n).is_file()), None)
            _collect_rule_path("project", project_doc, workspace)
            _collect_rule_path("project", pp.proj_rules, workspace)
            if pp.profile == "codex":
                _collect_rule_path("project", workspace / "AGENTS.override.md", workspace)
                for root, dirs, files in os.walk(workspace):
                    dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in EXCLUDED_DIR_NAMES)
                    folder = Path(root)
                    if folder == workspace:
                        continue
                    for name in ("AGENTS.override.md", "AGENTS.md"):
                        if name in files:
                            _collect_rule_path("project", folder / name, workspace)
        if wu:
            user_doc_root = pp.contained_root(pp.user_doc, "user", workspace, home)
            _collect_rule_path("user", pp.user_doc, user_doc_root)
            if pp.profile == "codex" and pp.user_doc is not None:
                _collect_rule_path("user", pp.user_doc.parent / "AGENTS.override.md", user_doc_root)
            _collect_rule_path("user", pp.user_rules, home)
        for lc, ls, lp in pp.legacy:
            if lc == "instructions" and ((ls == "project" and wp) or (ls == "user" and wu)):
                _collect_rule_path(ls, lp, workspace if ls == "project" else home)

        for rsc, rpath, aroot in cands:
            validate_contained(rpath, aroot, f"rule:{rpath.name}")
            rp = rpath.resolve()
            if rp not in seen_rp:
                seen_rp.add(rp)
                ex_slugs = {(x.scope, x.kind, x.slug) for x in inv.rules}
                rel = rpath.relative_to(aroot)
                rules_root = pp.proj_rules if rsc == "project" else pp.user_rules
                scoped = pp.profile == "codex" and rsc == "project" and len(rel.parts) > 1
                native_rule = rules_root is not None and rpath.is_relative_to(rules_root)
                nested = native_rule and rules_root is not None and rpath.parent != rules_root
                for pr in parse_rule_files(rpath, rsc, pp.profile, native_rule=native_rule):
                    pr.directory_scoped = scoped
                    if scoped or nested:
                        pr.slug = f"{pr.slug}-{sha256_bytes(rel.as_posix().encode())[:12]}"
                    if (pr.scope, pr.kind, pr.slug) not in ex_slugs:
                        inv.rules.append(pr)
                        ex_slugs.add((pr.scope, pr.kind, pr.slug))

    if "skills" in categories:
        sroots: list[tuple[str, Path, Path]] = []
        if wp and pp.proj_skills:
            sroots.append(("project", pp.proj_skills, workspace))
        if wu and pp.user_skills:
            sroots.append(("user", pp.user_skills, pp.contained_root(pp.user_skills, "user", workspace, home)))
        for lc, ls, lp in pp.legacy:
            if lc == "skills" and ((ls == "project" and wp) or (ls == "user" and wu)):
                sroots.append((ls, lp, pp.contained_root(lp, ls, workspace, home)))
        seen_sk: set[tuple[str, str]] = set()
        for ssc, sroot, aroot in sroots:
            if not (sroot.exists() or sroot.is_symlink()):
                continue
            if _record_broken_symlink(sroot, workspace, home, inv.excluded):
                continue
            validate_contained(sroot, aroot, "skills_dir")
            if not sroot.is_dir():
                continue
            for entry in sorted(sroot.iterdir()):
                if _record_broken_symlink(entry, workspace, home, inv.excluded):
                    continue
                validate_contained(entry, aroot, f"skill:{entry.name}")
                if pp.skip_hidden_skills and entry.name.startswith("."):
                    continue
                smd = entry / "SKILL.md"
                if _record_broken_symlink(smd, workspace, home, inv.excluded):
                    continue
                if not entry.is_dir() or entry.name == "agent-skills-setup" or not (smd.exists() or smd.is_symlink()):
                    continue
                validate_contained(smd, aroot, f"skill_md:{entry.name}")
                if (ssc, entry.name) in seen_sk:
                    continue
                seen_sk.add((ssc, entry.name))
                meta, body = parse_frontmatter(smd.read_text(encoding="utf-8"))
                inv.skills.append(DiscoveredSkill(entry.name, ssc, entry, meta, body, compute_skill_digest(entry, aroot), pp.profile, auth_root=aroot))

    if "mcp" in categories:
        if wp and pp.proj_mcp and (pp.proj_mcp.exists() or pp.proj_mcp.is_symlink()):
            if not _record_broken_symlink(pp.proj_mcp, workspace, home, inv.excluded):
                validate_contained(pp.proj_mcp, workspace, "project_mcp")
                for srv in read_mcp_file(pp.proj_mcp, pp.proj_mcp_key, pp.proj_mcp_style).values():
                    srv.source_profile = pp.profile
                    inv.mcp_servers["project"].append(srv)
        if wp and pp.profile == "claude-code" and pp.user_mcp and pp.user_mcp.is_file():
            validate_contained(pp.user_mcp, home, "claude_local_mcp")
            ex_n = {s.name for s in inv.mcp_servers["project"]}
            for ws_cand in dict.fromkeys((str(workspace.resolve()), str(workspace))):
                ptr = f"/projects/{ws_cand.replace('~', '~0').replace('/', '~1')}/mcpServers"
                for srv in read_mcp_file(pp.user_mcp, ptr, "claude-code").values():
                    if srv.name not in ex_n:
                        srv.source_profile = pp.profile
                        inv.mcp_servers["project"].append(srv)
                        ex_n.add(srv.name)
        if wu and pp.user_mcp and (pp.user_mcp.exists() or pp.user_mcp.is_symlink()):
            if not _record_broken_symlink(pp.user_mcp, workspace, home, inv.excluded):
                validate_contained(pp.user_mcp, pp.contained_root(pp.user_mcp, "user", workspace, home), "user_mcp")
                for srv in read_mcp_file(pp.user_mcp, pp.user_mcp_key, pp.user_mcp_style).values():
                    srv.source_profile = pp.profile
                    inv.mcp_servers["user"].append(srv)
        for lc, ls, lp in pp.legacy:
            if lc == "mcp" and ((ls == "project" and wp) or (ls == "user" and wu)) and (lp.exists() or lp.is_symlink()):
                if _record_broken_symlink(lp, workspace, home, inv.excluded):
                    continue
                validate_contained(lp, workspace if ls == "project" else home, "legacy_mcp")
                ex_n = {s.name for s in inv.mcp_servers[ls]}
                for srv in read_mcp_file(lp, "mcpServers", pp.profile).values():
                    if srv.name not in ex_n:
                        srv.source_profile = pp.profile
                        inv.mcp_servers[ls].append(srv)

    document_roots = [
        ("commands", "project", pp.proj_cmds if wp else None, workspace),
        ("commands", "user", pp.user_cmds if wu else None, home),
        ("agents", "project", pp.proj_agents if wp else None, workspace),
        ("agents", "user", pp.user_agents if wu else None, home),
        ("workflows", "project", pp.proj_workflows if wp else None, workspace),
        ("workflows", "user", pp.user_workflows if wu else None, home),
        ("memory", "user", pp.user_memory if wu else None, home),
    ]
    for legacy_category, legacy_scope, legacy_root in pp.legacy:
        if legacy_category == "workflows" and (
            (legacy_scope == "project" and wp) or (legacy_scope == "user" and wu)
        ):
            document_roots.append((
                legacy_category, legacy_scope, legacy_root,
                workspace if legacy_scope == "project" else home,
            ))

    for cat, dsc, dpth, aroot in document_roots:
        if cat not in categories or dpth is None or not (dpth.exists() or dpth.is_symlink()):
            continue
        aroot = pp.contained_root(dpth, dsc, workspace, home)
        if _record_broken_symlink(dpth, workspace, home, inv.excluded):
            continue
        validate_contained(dpth, aroot, f"{cat}_dir")
        if not dpth.is_dir():
            continue
        for f in sorted(dpth.rglob("*")):
            if _record_broken_symlink(f, workspace, home, inv.excluded):
                continue
            validate_contained(f, aroot, f"{cat}:{f.name}")
            if not f.is_file():
                continue
            if is_excluded_asset(f, dpth):
                inv.excluded.append({"path": logical_path_str(f, workspace, home), "reason": "excluded_history_or_db_file"})
                continue
            rel_name = f.relative_to(dpth).as_posix()
            sk_tag = "agent_nested" if (pp.profile == "antigravity" and cat == "agents" and f.name == "agent.md" and "/" in rel_name) else ""
            inv.doc_items.append(DiscoveredDocItem(cat, rel_name, dsc, f, f.read_bytes(), pp.profile, subkind=sk_tag))

    if "hooks" in categories:
        hook_sources: list[tuple[str, Path | None, Path]] = [
            ("project", pp.proj_hooks if wp else None, workspace),
            ("user", pp.user_hooks if wu else None, pp.contained_root(pp.user_hooks, "user", workspace, home)),
        ]
        found_hook_scopes: set[str] = set()
        for lc, ls, lp in pp.legacy:
            if lc == "hooks" and ((ls == "project" and wp) or (ls == "user" and wu)):
                hook_sources.append((ls, lp, pp.contained_root(lp, ls, workspace, home)))
        for idx, (hsc, hpth, aroot) in enumerate(hook_sources):
            if idx >= 2 and hsc in found_hook_scopes:
                continue
            if hpth is None or not (hpth.exists() or hpth.is_symlink()):
                continue
            if _record_broken_symlink(hpth, workspace, home, inv.excluded):
                continue
            validate_contained(hpth, aroot, "hooks")
            if hpth.is_file():
                found_hook_scopes.add(hsc)
                if pp.hooks_in_settings and hpth.name.startswith("settings"):
                    doc = load_jsonc(hpth.read_text(encoding="utf-8"))
                    if isinstance(doc, dict) and doc.get("hooks"):
                        inv.doc_items.append(DiscoveredDocItem(
                            "hooks", f"{pp.profile.split('-')[0]}-hooks.json", hsc, hpth,
                            (json.dumps({"hooks": doc["hooks"]}, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
                            pp.profile, subkind=f"{pp.profile.split('-')[0]}_hooks_json",
                        ))
                else:
                    inv.doc_items.append(DiscoveredDocItem("hooks", hpth.name, hsc, hpth, hpth.read_bytes(), pp.profile))
            elif hpth.is_dir():
                found_hook_scopes.add(hsc)
                for f in sorted(hpth.rglob("*")):
                    if _record_broken_symlink(f, workspace, home, inv.excluded):
                        continue
                    validate_contained(f, aroot, f"hook:{f.name}")
                    if f.is_file() and not is_excluded_asset(f, hpth):
                        inv.doc_items.append(DiscoveredDocItem("hooks", f.relative_to(hpth).as_posix(), hsc, f, f.read_bytes(), pp.profile,
                            executable=(os.name != "nt" and bool(f.stat().st_mode & stat.S_IXUSR))))

    if pp.profile == "antigravity":
        _discover_antigravity_extras(workspace, home, wp, wu, categories, inv)
    elif pp.profile == "claude-code":
        _discover_claude_extras(pp, workspace, home, wp, wu, categories, inv)
    elif pp.profile == "codex":
        _discover_codex_extras(pp, workspace, home, wp, wu, categories, inv)

    if "env_secrets" in categories and wp and workspace.is_dir():
        for entry in sorted(workspace.iterdir()):
            if (entry.is_file() or entry.is_symlink()) and is_project_dotenv(entry.name):
                if _record_broken_symlink(entry, workspace, home, inv.excluded):
                    continue
                validate_contained(entry, workspace, f"dotenv:{entry.name}")
                raw_env = entry.read_text(encoding="utf-8")
                inv.env_files.append(DiscoveredEnvFile(entry.name, "project", entry, raw_env, parse_dotenv_secrets(raw_env)[1]))

    return inv


# --- Migration Writers & Converters ---


def write_managed_file(
    dst: Path, data: bytes, *, has_secrets: bool, executable: bool = False, private_parent: bool = False,
    allow_git_tracked_secrets: bool = False, auth_root: Path | None = None,
    backups: BackupManager, warnings: list[dict[str, Any]], dry_run: bool,
) -> str | None:
    if auth_root is not None:
        validate_contained(dst, auth_root, f"write:{dst.name}")
    if has_secrets:
        gs = git_path_status(dst)
        if gs == "tracked" and not allow_git_tracked_secrets:
            raise SafetyRefusalError(
                "git_tracked_secret_refusal",
                f"Refusing to write literal secrets into Git-tracked file '{dst.name}'. "
                "Use --redact-secrets, --scope user, git rm --cached + .gitignore, or --allow-git-tracked-secrets.",
                {"path": str(dst)},
            )
        if gs == "untracked-unignored":
            msg = f"Wrote 0600 secret-bearing file '{dst.name}' inside a Git worktree; add it to .gitignore before committing."
            warnings.append({"code": "git_unignored_secret_file", "path": str(dst), "message": msg})
            warn_err(msg)
    if dst.exists() and dst.is_file() and dst.read_bytes() == data:
        if not dry_run and has_secrets:
            apply_private_mode(dst, 0o600)
        return None
    bpath = backups.backup_if_exists(dst)
    mode = (0o700 if executable else 0o600) if has_secrets else (0o755 if executable else 0o644)
    atomic_write_bytes(dst, data, mode=mode, private_parent=(private_parent or has_secrets), dry_run=dry_run)
    return bpath


def apply_rule_to_target(
    rule: DiscoveredRule, tpp: ProfilePaths, *, workspace: Path, home: Path | None = None,
    allow_broaden_scope: bool, redact_secrets: bool = False,
    backups: BackupManager, warnings: list[dict[str, Any]], dry_run: bool,
) -> dict[str, Any]:
    tp, is_p = tpp.profile, rule.scope == "project"
    if reason := rule_deferral(rule):
        return act("instructions", rule.slug, "deferred", reason=reason)

    target_root = partial(
        tpp.validated_target_root, scope=rule.scope, workspace=workspace, home=home or workspace, kind="rule",
    )

    rule_body = _redact_document_text(rule.body) if redact_secrets else rule.body
    if tp == "zed" and is_p and (rule.kind == "always_on" or (rule.kind == "glob_scoped" and allow_broaden_scope)):
        first = _ZED_PROJECT_INSTRUCTIONS.index("AGENTS.md")
        sh = [n for n in _ZED_PROJECT_INSTRUCTIONS[:first] if (workspace / n).is_file()]
        if sh:
            warnings.append({"code": "zed_first_match_shadow_check", "profile": "zed", "present_files": sh, "message": f"Native Zed selects {sh[0]} before AGENTS.md; shadowing files are unchanged."})

    if rule.kind == "always_on":
        dst = tpp.proj_doc if is_p else tpp.user_doc
        if tp == "codex" and rule.is_override and dst is not None:
            dst = dst.parent / "AGENTS.override.md"
        if dst is None:
            rdir = tpp.proj_rules if is_p else tpp.user_rules
            if rdir is None:
                return act("instructions", rule.slug, "deferred", reason="no_target_rule_surface")
            root = target_root(rdir)
            if is_p and tp == "cline" and rdir.is_file():
                existing = rdir.read_text(encoding="utf-8")
                merged, outcome = merge_markdown_section(existing, rule.slug, rule_body)
                if outcome == "added":
                    data = merged.encode("utf-8")
                    write_managed_file(rdir, data, has_secrets=_payload_has_secrets(data), auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
                return act("instructions", rule.slug, "migrated" if outcome == "added" else outcome, rdir)
            dst = rdir / f"{rule.slug}.md"
            root = target_root(dst)
            if dst.exists():
                return act("instructions", rule.slug, "noop" if dst.read_text(encoding="utf-8").strip() == rule_body.strip() else "conflict", dst)
            write_managed_file(dst, (rule_body.strip() + "\n").encode("utf-8"), has_secrets=_payload_has_secrets((rule_body.strip() + "\n").encode("utf-8")), auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
            return act("instructions", rule.slug, "migrated", dst)
        root = target_root(dst)
        if dst.resolve(strict=False) == rule.source_path.resolve(strict=False):
            return act("instructions", rule.slug, "noop", dst)
        existing = dst.read_text(encoding="utf-8") if dst.exists() else ""
        merged, st = merge_markdown_section(existing, rule.slug, rule_body)
        if st in ("noop", "conflict"):
            return act("instructions", rule.slug, st, dst, reason="divergent_section_with_same_id" if st == "conflict" else None)
        write_managed_file(dst, merged.encode("utf-8"), has_secrets=_payload_has_secrets(merged.encode("utf-8")), auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
        return act("instructions", rule.slug, "migrated", dst)

    if rule.kind == "glob_scoped":
        rdir = tpp.proj_rules if is_p else tpp.user_rules
        rendered: str | None = None
        dst: Path | None = None
        glob_blocked_user = (not is_p and tpp.user_rules_always_apply)
        gval: Any = rule.globs[0] if len(rule.globs) == 1 else ", ".join(rule.globs)
        glob_styles = {
            "paths": (".md", {"paths": rule.globs}),
            "apply_to": (".instructions.md", {"applyTo": ", ".join(rule.globs)}),
            "globs_mdc": (".mdc", {"globs": gval, "alwaysApply": False}),
            "globs_md": (".md", {"globs": gval, "alwaysApply": False}),
            "kiro_filematch": (".md", {"inclusion": "fileMatch", "fileMatchPattern": gval}),
            "trigger_glob": (".md", {"trigger": "glob", "globs": ", ".join(rule.globs)}),
        }
        if tpp.rule_glob_style in glob_styles and rdir and not glob_blocked_user:
            ext, fm_meta = glob_styles[tpp.rule_glob_style]
            meta = dict(fm_meta)
            if tpp.rule_glob_style == "trigger_glob" and rule.description:
                meta["description"] = rule.description
            dst, rendered = rdir / f"{rule.slug}{ext}", render_frontmatter(meta, rule_body)
        elif allow_broaden_scope and (tpp.proj_doc if is_p else tpp.user_doc):
            ddoc = (tpp.proj_doc if is_p else tpp.user_doc)
            assert ddoc is not None
            root = target_root(ddoc)
            ex = ddoc.read_text(encoding="utf-8") if ddoc.exists() else ""
            merged, st = merge_markdown_section(ex, rule.slug, f"> Scoped guideline (`{', '.join(rule.globs)}`)\n\n{rule_body.strip()}\n")
            if st == "conflict":
                return act("instructions", rule.slug, "conflict", ddoc)
            if st == "added":
                write_managed_file(ddoc, merged.encode("utf-8"), has_secrets=_payload_has_secrets(merged.encode("utf-8")), auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
            return act("instructions", rule.slug, "noop" if st == "noop" else "migrated", ddoc, note="Broadened glob rule (--allow-broaden-scope)")
        else:
            intended = (rdir / f"{rule.slug}.md") if rdir else (tpp.proj_doc if is_p else tpp.user_doc)
            reason = (
                f"{tp.split('-')[0]}_user_rules_always_apply_cannot_scope_globs"
                if glob_blocked_user
                else f"{tp} lacks verified file-glob rule frontmatter; handed off instead of widening scope"
            )
            return _handoff(
                "instructions", rule.slug, src_profile=rule.source_profile, dst_profile=tp,
                src_path=rule.source_path, intended_target=intended, reason=reason,
                guidance=f"Read references/products/{tp}.md and references/instructions.md; adapt glob pattern {rule.globs} manually (or convert into an on-demand Skill) without widening into unconditional rules unless intended.",
                has_secrets=_payload_has_secrets(rule_body.encode("utf-8")),
            )
        assert dst is not None and rendered is not None
        root = target_root(dst)
        if dst.exists():
            return act("instructions", rule.slug, "noop" if dst.read_text(encoding="utf-8").strip() == rendered.strip() else "conflict", dst)
        write_managed_file(dst, rendered.encode("utf-8"), has_secrets=_payload_has_secrets(rendered.encode("utf-8")), auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
        return act("instructions", rule.slug, "migrated", dst, note="Converted glob-scoped rule; activation timing is host-specific")

    if rule.kind == "model_selected":
        rdir = tpp.proj_rules if is_p else tpp.user_rules
        desc = rule.description or f"Rule {rule.slug}"
        model_styles = {
            "desc_mdc": (".mdc", {"description": rule.description, "alwaysApply": False}),
            "desc_md": (".md", {"description": desc, "alwaysApply": False}),
            "trigger_model": (".md", {"trigger": "model_decision", "description": desc if tp == "antigravity" else rule.description}),
            "kiro_auto": (".md", {"inclusion": "auto", "description": desc}),
        }
        if tpp.rule_model_style in model_styles and rdir:
            ext, fm_meta = model_styles[tpp.rule_model_style]
            dst, rendered = rdir / f"{rule.slug}{ext}", render_frontmatter(dict(fm_meta), rule_body)
        else:
            sdir = tpp.proj_skills if is_p else tpp.user_skills
            if sdir is None:
                return act("instructions", rule.slug, "deferred", reason="no_on_demand_surface")
            dst, rendered = sdir / rule.slug / "SKILL.md", render_frontmatter({"name": rule.slug, "description": desc}, rule_body)
        root = target_root(dst)
        if dst.exists():
            return act("instructions", rule.slug, "noop" if dst.read_text(encoding="utf-8").strip() == rendered.strip() else "conflict", dst)
        write_managed_file(dst, rendered.encode("utf-8"), has_secrets=_payload_has_secrets(rendered.encode("utf-8")), auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
        return act("instructions", rule.slug, "migrated", dst, note="Converted model-selected rule to on-demand surface")

    # Manual rule -> manual-only Skill, Kiro inclusion: manual, Antigravity trigger: manual, or explicit command
    rdir = tpp.proj_rules if is_p else tpp.user_rules
    manual_style = tpp.rule_manual_style
    if manual_style in ("kiro_manual", "trigger_manual") and rdir:
        meta = {"inclusion": "manual"} if manual_style == "kiro_manual" else {"trigger": "manual"}
        if manual_style == "trigger_manual" and rule.description:
            meta["description"] = rule.description
        dst = rdir / f"{rule.slug}.md"
        rendered = render_frontmatter(meta, rule_body)
        root = target_root(dst)
        if dst.exists():
            return act("instructions", rule.slug, "noop" if dst.read_text(encoding="utf-8").strip() == rendered.strip() else "conflict", dst)
        write_managed_file(dst, rendered.encode("utf-8"), has_secrets=_payload_has_secrets(rendered.encode("utf-8")), auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
        return act("instructions", rule.slug, "migrated", dst, note=f"Mapped manual rule via {manual_style}")

    if manual_style == "manual_skill":
        sdir = tpp.proj_skills if is_p else tpp.user_skills
        if sdir is not None:
            dst = sdir / rule.slug / "SKILL.md"
            rendered = render_frontmatter({"name": rule.slug, "description": f"Manual workflow /{rule.slug} (explicit invocation only).", "disable-model-invocation": True}, rule_body)
            root = target_root(dst)
            if dst.exists():
                return act("instructions", rule.slug, "noop" if dst.read_text(encoding="utf-8").strip() == rendered.strip() else "conflict", dst)
            write_managed_file(dst, rendered.encode("utf-8"), has_secrets=_payload_has_secrets(rendered.encode("utf-8")), auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
            return act("instructions", rule.slug, "migrated", dst, note="Converted manual rule to manual-only Skill (disable-model-invocation: true)")

    cdir = tpp.proj_cmds if is_p else tpp.user_cmds
    if cdir is not None and tp != "gemini-cli":
        dst = cdir / f"{rule.slug}{'.prompt.md' if tp == 'vscode' else '.md'}"
        rendered = rule_body.strip() + "\n"
        root = target_root(dst)
        if dst.exists():
            return act("instructions", rule.slug, "noop" if dst.read_text(encoding="utf-8").strip() == rendered.strip() else "conflict", dst)
        write_managed_file(dst, rendered.encode("utf-8"), has_secrets=_payload_has_secrets(rendered.encode("utf-8")), auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
        return act("instructions", rule.slug, "migrated", dst, note="Converted manual rule to explicit command/prompt")

    return _handoff(
        "instructions", rule.slug, src_profile=rule.source_profile, dst_profile=tp,
        src_path=rule.source_path, intended_target=(tpp.proj_rules if is_p else tpp.user_rules),
        reason=f"{tp} lacks verified manual-only rule flag; handed off instead of making always-on",
        guidance=f"Read references/products/{tp}.md and references/instructions.md; rewrite as an explicit slash command or manual-only Skill rather than placing in {tp} always-on rules.",
        has_secrets=_payload_has_secrets(rule_body.encode("utf-8")),
    )


def _payload_has_secrets(data: bytes) -> bool:
    """Return True if serialized content still contains a credential literal."""
    return _document_text_has_secrets(data.decode("utf-8", errors="replace"))


def _resource_contains_secrets(content: bytes) -> bool:
    """Classify a resource as secret-bearing before it is copied or written."""
    text = content.decode("utf-8", errors="replace")
    if parse_dotenv_secrets(text)[1]:
        return True
    return _document_text_has_secrets(text)


def _redact_resource(content: bytes) -> bytes:
    text = content.decode("utf-8", errors="surrogateescape")
    redacted, _ = parse_dotenv_secrets(text, redact=True)
    return _redact_document_text(redacted).encode("utf-8", errors="surrogateescape")


def _synthesize_skill_frontmatter(skill: DiscoveredSkill) -> tuple[bytes | None, list[str]]:
    """Fill missing SKILL.md name/description frontmatter when required."""
    if skill.meta.get("name") == skill.name and str(skill.meta.get("description") or "").strip():
        return None, []
    nm = dict(skill.meta)
    nm["name"] = skill.name
    if not str(nm.get("description") or "").strip():
        cand_line = next(
            (ln.strip() for ln in skill.body.splitlines() if ln.strip() and not ln.strip().startswith("#")),
            "",
        ) or next((ln.lstrip("# ").strip() for ln in skill.body.splitlines() if ln.strip()), "")
        nm["description"] = (cand_line[:160].strip() if cand_line else f"Skill {skill.name}")
    return render_frontmatter(nm, skill.body).encode("utf-8"), ["Synthesized SKILL.md frontmatter (name/description)"]


def _write_skill_to_directory(
    skill: DiscoveredSkill, dst_dir: Path, sroot: Path, *,
    alt_md: bytes | None, notes: list[str], auth_src: Path,
    allow_git_tracked_secrets: bool, backups: BackupManager, warnings: list[dict[str, Any]],
    dry_run: bool, redact_secrets: bool,
) -> dict[str, Any]:
    raw_files = dict(skill.verified_files) if skill.verified_files is not None else {}
    if skill.verified_files is None:
        for p in sorted(skill.directory.rglob("*")):
            if p.is_symlink() and not p.exists():
                continue
            validate_contained(p, auth_src, f"skill:{skill.name}")
            if p.is_file() and not is_excluded_asset(p, skill.directory):
                rel = p.relative_to(skill.directory)
                executable = bool(p.stat().st_mode & stat.S_IXUSR) or (
                    "scripts" in rel.parts and p.suffix in (".py", ".sh"))
                raw_files[rel] = (p.read_bytes(), executable)
    if alt_md is not None:
        path = Path("SKILL.md")
        raw_files[path] = (alt_md, raw_files.get(path, (b"", False))[1])

    src_map: dict[Path, tuple[bytes, bool, bool]] = {}
    for rel, (content, executable) in raw_files.items():
        has_secrets = _resource_contains_secrets(content)
        data = _redact_resource(content) if redact_secrets and has_secrets else content
        src_map[rel] = (data, executable, has_secrets)

    if dst_dir.exists():
        dst_map: dict[Path, bytes] = {}
        for p in sorted(dst_dir.rglob("*")):
            validate_contained(p, sroot, "target_skill_resource")
            if p.is_file():
                dst_map[p.relative_to(dst_dir)] = p.read_bytes()
        if {k: v[0] for k, v in src_map.items()} == dst_map:
            return act("skills", skill.name, "noop", dst_dir)
        return act("skills", skill.name, "conflict", dst_dir, reason="existing_skill_has_different_content")

    for rel, (data, is_ex, has_sec) in src_map.items():
        write_managed_file(dst_dir / rel, data, has_secrets=has_sec, executable=is_ex, allow_git_tracked_secrets=allow_git_tracked_secrets, auth_root=sroot, backups=backups, warnings=warnings, dry_run=dry_run)
    return act("skills", skill.name, "migrated", dst_dir, note="; ".join(notes) if notes else None)


def apply_skill_to_target(
    skill: DiscoveredSkill, tpp: ProfilePaths, *, workspace: Path, home: Path,
    allow_git_tracked_secrets: bool, backups: BackupManager, warnings: list[dict[str, Any]], dry_run: bool,
    redact_secrets: bool = False,
) -> dict[str, Any]:
    sdir = tpp.proj_skills if skill.scope == "project" else tpp.user_skills
    if sdir is None:
        return act("skills", skill.name, "deferred", reason="no_target_skills_dir")
    dst_dir = sdir / skill.name
    sroot = tpp.contained_root(sdir, skill.scope, workspace, home)
    validate_contained(dst_dir, sroot, "target_skill")
    auth_src = skill.auth_root or (workspace if skill.scope == "project" else home)
    if dst_dir.resolve(strict=False) == skill.directory.resolve(strict=False):
        return act("skills", skill.name, "noop", dst_dir)

    notes: list[str] = []
    alt_md: bytes | None = None
    if tpp.profile == "qwen-code" and "allowed-tools" in skill.meta and "allowedTools" not in skill.meta:
        nm = dict(skill.meta)
        tr = nm.pop("allowed-tools")
        nm["allowedTools"] = tr if isinstance(tr, list) else str(tr).split()
        alt_md = render_frontmatter(nm, skill.body).encode("utf-8")
        notes.append("Translated allowed-tools -> Qwen allowedTools; verify tool names")
    elif skill.source_profile == "qwen-code" and tpp.profile != "qwen-code" and "allowedTools" in skill.meta:
        return act("skills", skill.name, "deferred", dst_dir, reason="qwen_tool_restrictions_not_verified")
    elif tpp.profile == "antigravity":
        alt_md, notes = _synthesize_skill_frontmatter(skill)

    return _write_skill_to_directory(
        skill, dst_dir, sroot, alt_md=alt_md, notes=notes, auth_src=auth_src,
        allow_git_tracked_secrets=allow_git_tracked_secrets, backups=backups,
        warnings=warnings, dry_run=dry_run, redact_secrets=redact_secrets,
    )


def _document_has_secrets(doc: Any) -> bool:
    if isinstance(doc, dict):
        for k, v in doc.items():
            if SENSITIVE_KEY_RE.search(str(k)) and not _looks_like_placeholder(v):
                return True
            if _document_has_secrets(v):
                return True
        return False
    if isinstance(doc, list):
        return any(_document_has_secrets(v) for v in doc)
    if isinstance(doc, str) and doc.strip():
        return bool(
            SECRET_VALUE_RE.search(doc)
            and not ENV_PLACEHOLDER_RE.match(doc)
            and not INPUT_PLACEHOLDER_RE.match(doc)
            and not BEARER_ENV_RE.match(doc),
        )
    return False


def _document_text_has_secrets(text: str) -> bool:
    # Check whether credential literals remain as tokens, Bearer headers, or auth headers.
    if INLINE_SECRET_RE.search(text):
        return True
    if BEARER_LITERAL_RE.search(text):
        return True
    for line in text.splitlines():
        m = HEADER_LITERAL_RE.match(line)
        if m is None:
            continue
        if m.group(1).lower() in HEADER_SECRET_KEYS and not ENV_PLACEHOLDER_RE.match(m.group(2)):
            return True
    return False


def _redact_document_text(text: str) -> str:
    # Replace credential literals inside free-form document text with env placeholders.
    out = INLINE_SECRET_RE.sub(D + "{REDACTED_SECRET}", text)
    out = BEARER_LITERAL_RE.sub("Bearer " + D + "{REDACTED_SECRET}", out)

    def _header(m: re.Match[str]) -> str:
        start = m.end(1)
        end = m.string.find("\n", start)
        rest = m.string[start:(None if end < 0 else end)].rstrip()
        return m.group(0) if PY_ENV_LOOKUP_RE.fullmatch(rest) else m.group(1) + D + "{REDACTED_SECRET}"

    out = re.sub(
        r"(?im)^([ \t]*[\"\x27]?(?:authorization|proxy-authorization|x-api-key|api[-_]?key|"
        r"access[-_]?token|auth[-_]?token|token|secret|password|credential|cookie)"
        r"[\"\x27]?[ \t]*[:=][ \t]*[\"\x27]?)([^\"\x27\s,;]+)",
        _header, out,
    )
    return out


def _looks_like_placeholder(v: Any) -> bool:
    if not isinstance(v, str):
        return False
    return bool(
        ENV_PLACEHOLDER_RE.match(v) or INPUT_PLACEHOLDER_RE.match(v) or BEARER_ENV_RE.match(v)
    )


def apply_mcp_servers_to_file(
    servers: list[NormalizedMcp], *, dst_path: Path, dst_key_path: str, dst_style: str, dst_fmt: str,
    redact_secrets: bool, allow_git_tracked_secrets: bool, claude_local_fallback_file: Path | None,
    workspace: Path, auth_root: Path | None = None, backups: BackupManager, warnings: list[dict[str, Any]], dry_run: bool,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    if not servers:
        return results
    if auth_root is not None:
        validate_contained(dst_path, auth_root, "target_mcp")

    by_name: dict[str, list[NormalizedMcp]] = {}
    for s in servers:
        by_name.setdefault(s.name, []).append(s)
    incoming: list[NormalizedMcp] = []
    for name, cands in by_name.items():
        sig0 = cands[0].comparison_signature(redact_secrets=redact_secrets)
        if all(c.comparison_signature(redact_secrets=redact_secrets) == sig0 for c in cands[1:]):
            incoming.append(cands[0])
        else:
            hs, sl = cands[0].secret_summary()
            results.append(act("mcp", name, "conflict", dst_path, reason="conflicting_definitions_across_sources", has_secrets=hs, secrets=sl))
    eligible = []
    for srv in incoming:
        if reason := srv.deferred_reason():
            results.append(act("mcp", srv.name, "deferred", dst_path, reason=reason))
        else:
            eligible.append(srv)
    incoming = eligible
    if not incoming:
        return results

    if dst_style == "claude-code" and claude_local_fallback_file and not redact_secrets and not allow_git_tracked_secrets and git_path_status(dst_path) == "tracked":
        sec_srvs = [s for s in incoming if s.secret_summary()[0]]
        plain_srvs = [s for s in incoming if not s.secret_summary()[0]]
        if sec_srvs:
            ptr = f"/projects/{str(workspace.resolve()).replace('~', '~0').replace('/', '~1')}/mcpServers"
            msg = f"Target '{dst_path.name}' is Git-tracked; routed {len(sec_srvs)} secret-bearing MCP server(s) to untracked '{claude_local_fallback_file.name}' (projects[workspace].mcpServers)."
            warnings.append({"code": "routed_git_tracked_secret_mcp", "from": str(dst_path), "to": str(claude_local_fallback_file), "message": msg})
            warn_err(msg)
            routed = apply_mcp_servers_to_file(
                sec_srvs, dst_path=claude_local_fallback_file, dst_key_path=ptr, dst_style="claude-code", dst_fmt="json",
                redact_secrets=redact_secrets, allow_git_tracked_secrets=False, claude_local_fallback_file=None,
                workspace=workspace, auth_root=claude_local_fallback_file.parent, backups=backups, warnings=warnings, dry_run=dry_run,
            )
            for r in routed:
                r["routed_from_git_tracked"] = str(dst_path)
            results.extend(routed)
            incoming = plain_srvs
            if not incoming:
                return results

    afmt = ("toml" if dst_path.suffix.lower() == ".toml" else "json") if dst_fmt == "auto" else dst_fmt
    existing_map = read_mcp_file(dst_path, dst_key_path, "codex_toml" if afmt == "toml" else dst_style, fmt=afmt)
    any_sec = any(es.secret_summary()[0] for es in existing_map.values())
    if afmt == "toml" and dst_path.exists() and not any_sec:
        ex_text_for_scan = dst_path.read_text(encoding="utf-8")
        try:
            if _document_has_secrets(tomllib.loads(ex_text_for_scan)):
                any_sec = True
        except tomllib.TOMLDecodeError:
            if SECRET_VALUE_RE.search(ex_text_for_scan):
                any_sec = True

    if afmt == "toml":
        if not split_key_path(dst_key_path):
            raise SafetyRefusalError("invalid_mcp_key_path", "TOML MCP destination must name a table")
        ex_text = dst_path.read_text(encoding="utf-8") if dst_path.exists() else ""
        blocks: list[str] = []
        for srv in incoming:
            hs, sl = srv.secret_summary()
            if srv.name in existing_map:
                same = existing_map[srv.name].comparison_signature() == srv.comparison_signature(redact_secrets=redact_secrets)
                results.append(act("mcp", srv.name, "noop" if same else "conflict", dst_path, reason=None if same else "existing_target_server_differs", has_secrets=hs and (not redact_secrets if same else True), secrets=sl))
                continue
            blk, notes, lit_out = render_codex_toml_server_block(srv, redact_secrets=redact_secrets, key_path=dst_key_path)
            if blk is None:
                results.append(act("mcp", srv.name, "deferred", dst_path, reason="; ".join(notes) or "unrepresentable_in_codex_toml", has_secrets=hs, secrets=sl))
                continue
            blocks.append(blk)
            any_sec = any_sec or lit_out
            results.append(act("mcp", srv.name, "migrated", dst_path, has_secrets=lit_out, secrets=sl, note="; ".join(notes) if notes else None))
        if blocks:
            sep = "" if not ex_text else ("\n" if ex_text.endswith("\n\n") else ("\n" if ex_text.endswith("\n") else "\n\n"))
            final_toml = ex_text + sep + "\n".join(b.rstrip("\n") + "\n" for b in blocks)
            tomllib.loads(final_toml)
            write_managed_file(dst_path, final_toml.encode("utf-8"), has_secrets=any_sec, allow_git_tracked_secrets=allow_git_tracked_secrets, auth_root=auth_root, backups=backups, warnings=warnings, dry_run=dry_run)
        return results

    doc: dict[str, Any] = {}
    if dst_path.exists() and dst_path.is_file():
        loaded = load_jsonc(dst_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            doc = loaded
    eff_kp = "mcp.servers" if (dst_style == "opencode" and dst_key_path == "mcp" and isinstance(doc.get("mcp"), dict) and isinstance(doc["mcp"].get("servers"), dict)) else dst_key_path
    parts = split_key_path(eff_kp)
    container = dict(get_nested_dict(doc, parts))
    changed = False
    for srv in incoming:
        hs, sl = srv.secret_summary()
        if srv.name in existing_map:
            same = existing_map[srv.name].comparison_signature() == srv.comparison_signature(redact_secrets=redact_secrets)
            results.append(act("mcp", srv.name, "noop" if same else "conflict", dst_path, reason=None if same else "existing_target_server_differs", has_secrets=hs and (not redact_secrets if same else True), secrets=sl))
            continue
        try:
            ed, notes = serialize_mcp_for_json_style(srv, dst_style, redact_secrets=redact_secrets)
        except UnrepresentableMcpServer as exc:
            results.append(act("mcp", srv.name, "deferred", dst_path, reason=str(exc), has_secrets=hs, secrets=sl))
            continue
        container[srv.name] = ed
        changed = True
        wrote_s = hs and not redact_secrets
        any_sec = any_sec or wrote_s
        results.append(act("mcp", srv.name, "migrated", dst_path, has_secrets=wrote_s, secrets=sl, note="; ".join(notes) if notes else None))
    if changed:
        # The target document is unchanged throughout the loop. Scan its
        # non-MCP settings once, not once for every incoming plain server.
        any_sec = any_sec or _document_has_secrets(doc)
        set_nested_dict(doc, parts, container)
        serialized = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
        json.loads(serialized)
        write_managed_file(dst_path, serialized.encode("utf-8"), has_secrets=any_sec, allow_git_tracked_secrets=allow_git_tracked_secrets, auth_root=auth_root, backups=backups, warnings=warnings, dry_run=dry_run)
    return results


def checked_doc_name(value: str) -> str:
    """Validate a portable relative path."""
    if (not isinstance(value, str) or not value or PureWindowsPath(value).anchor
            or any(part in {"", ".", ".."} for part in value.split("/"))
            or "\\" in value or ":" in value):
        raise SafetyRefusalError("invalid_document_path", "Expected a portable relative document path")
    return value


ANTIGRAVITY_BUILTIN_AGENTS = frozenset({"self", "browser", "research", "image-generator"})
CLAUDE_TO_ANTIGRAVITY_TOOLS: dict[str, list[str]] = {
    "Read": ["read_file"], "Glob": ["read_file"], "Grep": ["read_file"],
    "Edit": ["edit_file"], "MultiEdit": ["edit_file"],
    "Write": ["write_file"],
    "Bash": ["run_command", "manage_task"],
    "WebSearch": ["search_web"], "WebFetch": ["search_web"],
}
ANTIGRAVITY_TO_CLAUDE_TOOLS: dict[str, list[str]] = {
    "read_file": ["Read"], "view_file": ["Read"],
    "grep_search": ["Grep"], "find_by_name": ["Glob"],
    "edit_file": ["Edit"], "replace_file_content": ["Edit"], "multi_replace_file_content": ["Edit"],
    "write_file": ["Write"], "write_to_file": ["Write"],
    "run_command": ["Bash"],
    "search_web": ["WebSearch"], "read_url_content": ["WebFetch"],
}


def _first_summary_line(body: str, fallback: str) -> str:
    cand = next((ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")), "")
    if not cand:
        cand = next((ln.lstrip("# ").strip() for ln in body.splitlines() if ln.strip()), "")
    return (cand[:160].strip() if cand else fallback)


AGENT_UNREPRESENTABLE_KEYS = frozenset({
    "isolation", "permissionMode", "context", "disallowedTools", "maxTurns",
    "hooks", "mcpServers", "skills", "commandExecutionPolicy", "toolsSettings",
})


def _translate_agent_markdown(doc_text: str, item_name: str, src_profile: str, dst_profile: str) -> tuple[str, list[str], list[str]]:
    meta, body = parse_frontmatter(doc_text)
    notes: list[str] = []
    lossy: list[str] = []
    stem = Path(item_name).parent.name if (Path(item_name).name == "agent.md" and "/" in item_name) else Path(item_name).stem
    name = str(meta.get("name") or stem).strip() or slugify(stem)
    desc = str(meta.get("description") or "").strip() or _first_summary_line(body, f"Subagent {name}")

    for k in sorted(AGENT_UNREPRESENTABLE_KEYS):
        if k in meta:
            lossy.append(f"unrepresentable_agent_key:{k}")

    def _parse_tools_list(raw: Any) -> list[str]:
        if isinstance(raw, list):
            return [str(x).strip() for x in raw if str(x).strip()]
        if isinstance(raw, str) and raw.strip():
            return [x.strip() for x in re.split(r"[,\s]+", raw.strip()) if x.strip()]
        return []

    if dst_profile == "antigravity":
        if name in ANTIGRAVITY_BUILTIN_AGENTS:
            name = f"{src_profile.split('-')[0]}-{name}"
            notes.append(f"Prefixed agent name '{name}' to avoid Antigravity built-in collision")
        out_meta: dict[str, Any] = {"name": name, "description": desc, "subagent": True, "mainAgent": False}
        src_tools = _parse_tools_list(meta.get("tools"))
        if src_profile == "claude-code":
            if not src_tools:
                out_meta["tools"] = ["read_file", "edit_file", "write_file", "run_command", "manage_task", "search_web"]
            else:
                mapped: list[str] = []
                unmapped: list[str] = []
                for t in src_tools:
                    if t in CLAUDE_TO_ANTIGRAVITY_TOOLS:
                        for mt in CLAUDE_TO_ANTIGRAVITY_TOOLS[t]:
                            if mt not in mapped:
                                mapped.append(mt)
                    else:
                        unmapped.append(t)
                out_meta["tools"] = mapped or ["read_file"]
                if unmapped:
                    lossy.append(f"unmapped_tools:{','.join(unmapped)}")
            model = str(meta.get("model") or "").strip().lower()
            if "haiku" in model:
                out_meta["model"] = "flash"
            elif "opus" in model:
                out_meta["model"] = "pro"
            if meta.get("color"):
                notes.append("Dropped Claude-specific color field")
        else:
            if src_tools:
                out_meta["tools"] = src_tools
        return render_frontmatter(out_meta, body), notes, lossy

    if dst_profile == "claude-code":
        out_meta = {"name": name, "description": desc}
        src_tools = _parse_tools_list(meta.get("tools"))
        if src_profile == "antigravity" and src_tools:
            mapped_c: list[str] = []
            unmapped_c: list[str] = []
            for t in src_tools:
                if t in ANTIGRAVITY_TO_CLAUDE_TOOLS:
                    for mt in ANTIGRAVITY_TO_CLAUDE_TOOLS[t]:
                        if mt not in mapped_c:
                            mapped_c.append(mt)
                else:
                    unmapped_c.append(t)
            if mapped_c:
                out_meta["tools"] = mapped_c
            if unmapped_c:
                lossy.append(f"unmapped_tools:{','.join(unmapped_c)}")
        elif src_tools:
            out_meta["tools"] = src_tools
        model = str(meta.get("model") or "").strip().lower()
        if model == "flash":
            out_meta["model"] = "haiku"
        elif model == "pro":
            out_meta["model"] = "opus"
        return render_frontmatter(out_meta, body), notes, lossy

    # Codex or other Markdown-agent targets
    out_meta = {"name": name, "description": desc}
    if meta.get("tools"):
        notes.append("Preserved agent prompt; verify tool names for target harness")
    return render_frontmatter(out_meta, body), notes, lossy


def _merge_json_settings_file(
    dst_path: Path, incoming: dict[str, Any], *, container_key: str | None = None,
    cat: str, item_id: str, has_secrets: bool, allow_git_tracked_secrets: bool,
    auth_root: Path, backups: BackupManager, warnings: list[dict[str, Any]], dry_run: bool,
    replace_container: bool = False,
) -> dict[str, Any]:
    validate_contained(dst_path, auth_root, f"{cat}:{dst_path.name}")
    doc: dict[str, Any] = {}
    if dst_path.exists() and dst_path.is_file():
        loaded = load_jsonc(dst_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            doc = loaded
    target = doc if container_key is None else dict(doc.get(container_key) or {})
    if replace_container:
        if container_key is None:
            if doc == incoming:
                return act(cat, item_id, "noop", dst_path, has_secrets=has_secrets)
            if doc:
                return act(cat, item_id, "conflict", dst_path, reason="existing_target_settings_differ", has_secrets=has_secrets)
            doc = dict(incoming)
        else:
            existing_val = doc.get(container_key)
            if existing_val == incoming:
                return act(cat, item_id, "noop", dst_path, has_secrets=has_secrets)
            if existing_val is not None:
                return act(cat, item_id, "conflict", dst_path, reason=f"existing_{container_key}_differs", has_secrets=has_secrets)
            doc[container_key] = incoming
    else:
        changed = False
        conflicts: list[str] = []
        for k, v in incoming.items():
            if k not in target:
                target[k] = v
                changed = True
            elif target[k] == v:
                continue
            elif isinstance(target[k], dict) and isinstance(v, dict):
                sub = dict(target[k])
                sub_changed = False
                for sk, sv in v.items():
                    if sk not in sub:
                        sub[sk] = sv
                        sub_changed = True
                    elif sub[sk] != sv:
                        conflicts.append(f"{k}.{sk}")
                if sub_changed:
                    target[k] = sub
                    changed = True
            else:
                conflicts.append(k)
        if not changed and conflicts:
            return act(cat, item_id, "conflict", dst_path, reason=f"conflicting_keys: {', '.join(conflicts)}", has_secrets=has_secrets)
        if not changed:
            if not dry_run and has_secrets and dst_path.exists():
                apply_private_mode(dst_path, 0o600)
            return act(cat, item_id, "noop", dst_path, has_secrets=has_secrets)
        if container_key is not None:
            doc[container_key] = target
        else:
            doc = target
    serialized = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    json.loads(serialized)
    any_sec = has_secrets or _document_has_secrets(doc)
    write_managed_file(
        dst_path, serialized.encode("utf-8"), has_secrets=any_sec,
        allow_git_tracked_secrets=allow_git_tracked_secrets, auth_root=auth_root,
        backups=backups, warnings=warnings, dry_run=dry_run,
    )
    return act(cat, item_id, "migrated", dst_path, has_secrets=any_sec)


def _insert_toml_scalars_and_tables(ex_text: str, scalar_lines: list[str], table_blocks: list[str]) -> str:
    if not ex_text.strip():
        parts = []
        if scalar_lines:
            parts.append("\n".join(scalar_lines))
        if table_blocks:
            parts.append("\n".join(b.rstrip("\n") for b in table_blocks))
        return ("\n\n".join(parts) + "\n") if parts else ""
    out_text = ex_text
    if scalar_lines:
        lines = out_text.splitlines(keepends=True)
        insert_idx = len(lines)
        in_triple: str | None = None
        for idx, ln in enumerate(lines):
            s = ln.strip()
            if in_triple:
                if in_triple in s:
                    in_triple = None
                continue
            if '"""' in s and s.count('"""') % 2 == 1:
                in_triple = '"""'
                continue
            if "'''" in s and s.count("'''") % 2 == 1:
                in_triple = "'''"
                continue
            if s.startswith("["):
                insert_idx = idx
                break
        prefix = "".join(lines[:insert_idx])
        suffix = "".join(lines[insert_idx:])
        sep_before = "" if (not prefix or prefix.endswith("\n")) else "\n"
        sep_after = "\n" if (suffix and not suffix.startswith("\n")) else ""
        out_text = prefix + sep_before + "\n".join(scalar_lines) + "\n" + sep_after + suffix
    if table_blocks:
        sep = "" if out_text.endswith("\n\n") else ("\n" if out_text.endswith("\n") else "\n\n")
        out_text = out_text + sep + "\n".join(b.rstrip("\n") + "\n" for b in table_blocks)
    return out_text


def _merge_toml_settings_file(
    dst_path: Path, incoming: dict[str, Any], *, cat: str, item_id: str,
    has_secrets: bool, allow_git_tracked_secrets: bool, auth_root: Path,
    backups: BackupManager, warnings: list[dict[str, Any]], dry_run: bool,
) -> dict[str, Any]:
    validate_contained(dst_path, auth_root, f"{cat}:{dst_path.name}")
    ex_text = dst_path.read_text(encoding="utf-8") if dst_path.exists() else ""
    ex_doc = tomllib.loads(ex_text) if ex_text.strip() else {}
    scalar_lines: list[str] = []
    table_blocks: list[str] = []
    conflicts: list[str] = []
    for k, v in incoming.items():
        if v is None:
            continue
        if k in ex_doc:
            if ex_doc[k] != v:
                conflicts.append(k)
            continue
        if isinstance(v, dict):
            blk = render_toml_document({k: v}).strip()
            if blk:
                table_blocks.append(blk)
        elif isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
            blk = render_toml_document({k: v}).strip()
            if blk:
                table_blocks.append(blk)
        else:
            scalar_lines.append(f"{toml_key(k)} = {_toml_inline_value(v)}")
    if not scalar_lines and not table_blocks:
        if conflicts:
            return act(cat, item_id, "conflict", dst_path, reason=f"conflicting_toml_keys: {', '.join(conflicts)}", has_secrets=has_secrets)
        if not dry_run and has_secrets and dst_path.exists():
            apply_private_mode(dst_path, 0o600)
        return act(cat, item_id, "noop", dst_path, has_secrets=has_secrets)
    final_toml = _insert_toml_scalars_and_tables(ex_text, scalar_lines, table_blocks)
    parsed = tomllib.loads(final_toml)
    any_sec = has_secrets or _document_has_secrets(parsed)
    write_managed_file(
        dst_path, final_toml.encode("utf-8"), has_secrets=any_sec,
        allow_git_tracked_secrets=allow_git_tracked_secrets, auth_root=auth_root,
        backups=backups, warnings=warnings, dry_run=dry_run,
    )
    note = f"Preserved conflicting target keys: {', '.join(conflicts)}" if conflicts else None
    return act(cat, item_id, "migrated", dst_path, has_secrets=any_sec, note=note)


def apply_doc_item_to_target(
    item: DiscoveredDocItem, tpp: ProfilePaths, *, workspace: Path, home: Path | None = None,
    activate_hooks: bool, redact_secrets: bool = False, allow_git_tracked_secrets: bool = False,
    backups: BackupManager, warnings: list[dict[str, Any]], dry_run: bool,
) -> dict[str, Any]:
    if item.scope not in ("project", "user"):
        raise SafetyRefusalError("invalid_document_scope", "Invalid document scope")
    checked_doc_name(item.name)
    is_p, tp = item.scope == "project", tpp.profile
    eff_home = home or workspace
    name = item.name
    if item.source_profile == "vscode" and tp != "vscode":
        suffix = {"commands": ".prompt.md", "agents": ".agent.md"}.get(item.category)
        if suffix and name.endswith(suffix):
            name = name[:-len(suffix)] + ".md"
    if item.category == "agents" and item.subkind == "agent_nested" and tp != "antigravity" and name.endswith("/agent.md"):
        name = Path(name).parent.name + ".md"

    target_root = partial(
        tpp.validated_target_root, scope=item.scope, workspace=workspace, home=eff_home, kind="document",
    )

    if item.category == "plugins" and item.subkind == "plugin_file":
        if tp != item.source_profile:
            return act("plugins", item.name, "deferred", reason=f"cross_profile_plugin_requires_manual_or_unpack ({item.source_profile} -> {tp})")
        pbase = (workspace / ".agents/plugins") if is_p else (eff_home / ".gemini/config/plugins")
        dst = pbase / name
        root = target_root(dst)
        has_sec = _resource_contains_secrets(item.content)
        data = _redact_resource(item.content) if (redact_secrets and has_sec) else item.content
        if redact_secrets and has_sec:
            has_sec = _resource_contains_secrets(data)
        if dst.resolve(strict=False) == item.path.resolve(strict=False):
            return act("plugins", item.name, "noop", dst, has_secrets=has_sec)
        if dst.exists():
            same = dst.is_file() and dst.read_bytes() == data
            mode_ok = os.name == "nt" or (bool(dst.stat().st_mode & stat.S_IXUSR) == item.executable)
            return act("plugins", item.name, "noop" if (same and mode_ok) else "conflict", dst, reason=None if (same and mode_ok) else "existing_target_plugin_file_differs")
        write_managed_file(dst, data, has_secrets=has_sec, executable=item.executable, allow_git_tracked_secrets=allow_git_tracked_secrets, auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
        return act("plugins", item.name, "migrated", dst, has_secrets=has_sec)

    if item.category == "plugins":
        if tp != item.source_profile:
            return act("plugins", item.name, "deferred", reason=f"cross_profile_plugin_requires_manual_or_unpack ({item.source_profile} -> {tp})")
        if item.subkind == "antigravity_plugins_registry":
            inc = load_jsonc(item.content.decode("utf-8"))
            pmap = inc.get("plugins") if isinstance(inc, dict) else None
            if not isinstance(pmap, dict):
                return act("plugins", item.name, "deferred", reason="invalid_antigravity_plugins_registry")
            return _merge_json_settings_file(
                eff_home / ".gemini/config/config.json", pmap, container_key="plugins",
                cat="plugins", item_id=item.name, has_secrets=False,
                allow_git_tracked_secrets=allow_git_tracked_secrets, auth_root=eff_home,
                backups=backups, warnings=warnings, dry_run=dry_run,
            )
        if item.subkind == "claude_plugin_registry":
            cchome = tpp.user_product_root or (eff_home / ".claude")
            dst = cchome / "plugins" / item.name
            root = target_root(dst)
            if dst.resolve(strict=False) == item.path.resolve(strict=False):
                return act("plugins", item.name, "noop", dst)
            if dst.exists():
                return act("plugins", item.name, "noop" if dst.read_bytes() == item.content else "conflict", dst)
            write_managed_file(dst, item.content, has_secrets=False, auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
            return act("plugins", item.name, "migrated", dst)

    if item.category == "settings":
        if tp != item.source_profile:
            return act("settings", item.name, "deferred", reason=f"cross_profile_settings_not_portable ({item.source_profile} -> {tp})")
        if item.subkind == "antigravity_config_settings":
            inc = load_jsonc(item.content.decode("utf-8"))
            us = inc.get("userSettings") if isinstance(inc, dict) else None
            if not isinstance(us, dict):
                return act("settings", item.name, "deferred", reason="invalid_antigravity_user_settings")
            return _merge_json_settings_file(
                eff_home / ".gemini/config/config.json", us, container_key="userSettings",
                cat="settings", item_id=item.name, has_secrets=False,
                allow_git_tracked_secrets=allow_git_tracked_secrets, auth_root=eff_home,
                backups=backups, warnings=warnings, dry_run=dry_run,
            )
        if item.subkind in ("antigravity_cli_settings", "antigravity_cli_keybindings"):
            fname = "settings.json" if item.subkind == "antigravity_cli_settings" else "keybindings.json"
            dst = eff_home / ".gemini/antigravity-cli" / fname
            inc = load_jsonc(item.content.decode("utf-8"))
            if isinstance(inc, dict) and item.subkind == "antigravity_cli_settings":
                return _merge_json_settings_file(
                    dst, inc, container_key=None, cat="settings", item_id=item.name,
                    has_secrets=False, allow_git_tracked_secrets=allow_git_tracked_secrets,
                    auth_root=eff_home, backups=backups, warnings=warnings, dry_run=dry_run,
                )
            validate_contained(dst, eff_home, f"antigravity_cli:{fname}")
            if dst.exists():
                return act("settings", item.name, "noop" if dst.read_bytes() == item.content else "conflict", dst)
            write_managed_file(dst, item.content, has_secrets=False, auth_root=eff_home, backups=backups, warnings=warnings, dry_run=dry_run)
            return act("settings", item.name, "migrated", dst)
        if item.subkind == "claude_settings":
            inc = load_jsonc(item.content.decode("utf-8"))
            if not isinstance(inc, dict):
                return act("settings", item.name, "deferred", reason="invalid_claude_settings")
            if redact_secrets and isinstance(inc.get("env"), dict):
                inc = dict(inc)
                inc["env"], _ = _scan_and_redact_dict_secrets(inc["env"], prefix="env", redact=True)
            _, sec_found = _scan_and_redact_dict_secrets(inc.get("env", {}), prefix="env", redact=False)
            has_sec = bool(sec_found) or _document_has_secrets(inc)
            dst = (workspace / ".claude" / item.name) if is_p else ((tpp.user_product_root or (eff_home / ".claude")) / item.name)
            root = target_root(dst)
            return _merge_json_settings_file(
                dst, inc, container_key=None, cat="settings", item_id=item.name,
                has_secrets=has_sec, allow_git_tracked_secrets=allow_git_tracked_secrets,
                auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run,
            )
        if item.subkind == "codex_toml_settings":
            inc = tomllib.loads(item.content.decode("utf-8"))
            if redact_secrets:
                inc, _ = _scan_and_redact_dict_secrets(inc, redact=True)
            _, sec_found = _scan_and_redact_dict_secrets(inc, redact=False)
            has_sec = bool(sec_found) or _document_has_secrets(inc)
            dst = tpp.proj_mcp if is_p else tpp.user_mcp
            assert dst is not None
            root = target_root(dst)
            return _merge_toml_settings_file(
                dst, inc, cat="settings", item_id=item.name, has_secrets=has_sec,
                allow_git_tracked_secrets=allow_git_tracked_secrets, auth_root=root,
                backups=backups, warnings=warnings, dry_run=dry_run,
            )

    if item.category == "manifests":
        if tp != "antigravity":
            return act("manifests", item.name, "deferred", reason=f"antigravity_manifest_not_applicable_to_target ({tp})")
        dst = (workspace / ".agents" / item.name) if is_p else (eff_home / ".gemini/config" / item.name)
        root = target_root(dst)
        if dst.resolve(strict=False) == item.path.resolve(strict=False):
            return act("manifests", item.name, "noop", dst)
        if dst.exists():
            return act("manifests", item.name, "noop" if dst.read_bytes() == item.content else "conflict", dst)
        write_managed_file(dst, item.content, has_secrets=False, auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
        return act("manifests", item.name, "migrated", dst)

    doc_text = item.content.decode("utf-8", errors="surrogateescape")
    if redact_secrets:
        doc_text = _redact_document_text(doc_text)
    doc_content = doc_text.encode("utf-8", errors="surrogateescape")
    doc_has_secrets = _document_text_has_secrets(doc_text)

    if item.category == "scripts":
        if tp == item.source_profile and tp in ("antigravity", "codex"):
            sbase = (eff_home / ".gemini/config/scripts") if tp == "antigravity" else ((tpp.user_mcp.parent if tpp.user_mcp else eff_home / ".codex") / "scripts")
            dst = sbase / name
            root = target_root(dst)
            if dst.resolve(strict=False) == item.path.resolve(strict=False):
                return act("scripts", item.name, "noop", dst)
            if dst.exists():
                same = dst.is_file() and dst.read_bytes() == doc_content
                mode_ok = os.name == "nt" or (bool(dst.stat().st_mode & stat.S_IXUSR) == item.executable)
                return act("scripts", item.name, "noop" if (same and mode_ok) else "conflict", dst)
            write_managed_file(dst, doc_content, has_secrets=doc_has_secrets, executable=item.executable, auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
            return act("scripts", item.name, "migrated", dst, has_secrets=doc_has_secrets)
        return _handoff(
            "scripts", item.name, src_profile=item.source_profile, dst_profile=tp,
            src_path=item.path, intended_target=None,
            reason="cross_profile_helper_script_requires_agent_review",
            guidance=f"Review script '{item.name}' from {item.source_profile} and re-bind to a Skill scripts/ dir or manual workflow on {tp} without silently copying unverified executables.",
            has_secrets=doc_has_secrets,
        )

    if item.category == "sidecars":
        if activate_hooks and tp == "antigravity" and item.source_profile == "antigravity":
            dst = eff_home / ".gemini/config/sidecars" / name
            root = target_root(dst)
            if dst.resolve(strict=False) == item.path.resolve(strict=False):
                return act("sidecars", item.name, "noop", dst)
            if dst.exists():
                same = dst.is_file() and dst.read_bytes() == doc_content
                mode_ok = os.name == "nt" or (bool(dst.stat().st_mode & stat.S_IXUSR) == item.executable)
                return act("sidecars", item.name, "noop" if (same and mode_ok) else "conflict", dst)
            write_managed_file(dst, doc_content, has_secrets=doc_has_secrets, executable=item.executable, auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
            return act("sidecars", item.name, "migrated", dst, note="Activated sidecar via --activate-hooks")
        return _handoff(
            "sidecars", item.name, src_profile=item.source_profile, dst_profile=tp,
            src_path=item.path, intended_target=(eff_home / ".gemini/config/sidecars" / name if tp == "antigravity" else None),
            reason="background_sidecar_requires_explicit_activation",
            guidance="Pass --activate-hooks on same-profile Antigravity restore, or review references/other-context.md before porting background sidecars.",
            has_secrets=doc_has_secrets,
        )

    if item.category == "hooks":
        if item.subkind == "codex_policy_rule":
            if activate_hooks and tp == "codex" and item.source_profile == "codex":
                rbase = (workspace / ".codex/rules") if is_p else ((tpp.user_mcp.parent if tpp.user_mcp else eff_home / ".codex") / "rules")
                dst = rbase / name
                root = target_root(dst)
                if dst.exists():
                    return act("hooks", item.name, "noop" if dst.read_bytes() == doc_content else "conflict", dst)
                write_managed_file(dst, doc_content, has_secrets=doc_has_secrets, auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
                return act("hooks", item.name, "migrated", dst, note="Restored Codex command policy rule via --activate-hooks")
            return _handoff(
                "hooks", item.name, src_profile=item.source_profile, dst_profile=tp,
                src_path=item.path, intended_target=(workspace / ".codex/rules" / name if tp == "codex" else None),
                reason="codex_policy_rule_requires_explicit_activation",
                guidance="Pass --activate-hooks on same-profile Codex restore, or translate allow/prompt/forbid command policies manually using references/other-context.md.",
                has_secrets=doc_has_secrets,
            )

        if activate_hooks:
            if tpp.hooks_in_settings and item.source_profile == tp:
                hd = (workspace / ".claude/settings.local.json") if (tp == "claude-code" and is_p and item.subkind == "claude_local_hooks_json") else (tpp.proj_hooks if is_p else tpp.user_hooks)
                if hd is not None:
                    inc_h = load_jsonc(doc_text)
                    hval = inc_h.get("hooks") if isinstance(inc_h, dict) else None
                    if isinstance(hval, dict):
                        root = target_root(hd)
                        res = _merge_json_settings_file(
                            hd, hval, container_key="hooks", cat="hooks", item_id=item.name,
                            has_secrets=doc_has_secrets, allow_git_tracked_secrets=allow_git_tracked_secrets,
                            auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run,
                            replace_container=True,
                        )
                        if res["outcome"] == "migrated":
                            res["note"] = f"Activated {tp} hooks via --activate-hooks"
                        return res
            hd = tpp.proj_hooks if is_p else tpp.user_hooks
            if hd is not None and not tpp.hooks_in_settings:
                root = target_root(hd)
                directory_hook = (hd.exists() and hd.is_dir()) or not hd.suffix
                dst = (hd / item.name) if directory_hook else hd
                if directory_hook:
                    validate_contained(dst, hd, "live_hook")
                    root = hd
                executable = item.executable and directory_hook and item.source_profile == tp
                if item.executable and not executable:
                    return act("hooks", item.name, "deferred", reason="executable_hook_requires_same_profile_directory")
                if executable and doc_has_secrets:
                    return act("hooks", item.name, "deferred", reason="secret_hook_requires_private_nonexecutable_file")
                if dst.exists():
                    same = dst.is_file() and dst.read_bytes() == doc_content
                    mode_matches = os.name == "nt" or (bool(dst.stat().st_mode & stat.S_IXUSR) == executable)
                    return act("hooks", item.name, "noop" if same and mode_matches else "conflict", dst)
                write_managed_file(dst, doc_content, has_secrets=doc_has_secrets, executable=executable, auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
                return act("hooks", item.name, "migrated", dst, note="Activated hook via --activate-hooks")
        return _handoff(
            "hooks", item.name, src_profile=item.source_profile, dst_profile=tp,
            src_path=item.path, intended_target=(tpp.proj_hooks if is_p else tpp.user_hooks),
            reason="executable_hooks_require_explicit_activation_or_translation",
            guidance=f"Pass --activate-hooks for safe same-schema hooks, or translate lifecycle hook events/matchers manually for {tp} via references/other-context.md.",
            has_secrets=doc_has_secrets,
        )

    dst_dir: Path | None = None
    note_extra: str | None = None
    if item.category == "commands":
        dst_dir = tpp.proj_cmds if is_p else tpp.user_cmds
        if dst_dir is None or (tp == "gemini-cli" and not item.name.endswith(".toml")) or (item.source_profile == "gemini-cli" and tp != "gemini-cli"):
            sdir = tpp.proj_skills if is_p else tpp.user_skills
            if sdir is not None and item.name.endswith(".md"):
                cslug = slugify(Path(name).stem)
                dst = sdir / cslug / "SKILL.md"
                text = doc_text
                src_meta, body = parse_frontmatter(text)
                carry = {k: v for k, v in src_meta.items() if k in COMMAND_ENFORCEABLE_KEYS}
                lost = [k for k in src_meta if k not in carry and k not in ("name", "description")]
                cdesc = str(src_meta.get("description") or "").strip() or _first_summary_line(body, f"Command /{cslug}")
                rnd = render_frontmatter({"name": cslug, "description": cdesc, "disable-model-invocation": True, **carry}, body).encode("utf-8")
                if lost:
                    return _handoff(
                        "commands", item.name, src_profile=item.source_profile, dst_profile=tp,
                        src_path=item.path, intended_target=dst,
                        reason=f"command restrictions not representable as Skill: {', '.join(sorted(lost))}",
                        guidance=f"Read references/other-context.md; adapt command restrictions ({', '.join(sorted(lost))}) semantically for {tp} instead of dropping them.",
                        has_secrets=doc_has_secrets,
                    )
                root = target_root(dst)
                if dst.exists():
                    return act("commands", item.name, "noop" if dst.read_bytes() == rnd else "conflict", dst)
                write_managed_file(dst, rnd, has_secrets=doc_has_secrets, auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
                return act("commands", item.name, "migrated", dst, note="Mapped command to manual-only Skill")
            return _handoff(
                "commands", item.name, src_profile=item.source_profile, dst_profile=tp,
                src_path=item.path, intended_target=dst_dir,
                reason="command_schema_differs_across_source_and_target",
                guidance=f"Convert '{item.name}' manually (e.g. Gemini TOML <-> Markdown Skill/command) using references/other-context.md.",
                has_secrets=doc_has_secrets,
            )
    elif item.category == "agents":
        dst_dir = tpp.proj_agents if is_p else tpp.user_agents
        if item.source_profile == "codex" and tp != "codex" and item.name.endswith(".toml"):
            return _handoff(
                "agents", item.name, src_profile=item.source_profile, dst_profile=tp,
                src_path=item.path, intended_target=dst_dir,
                reason="codex_toml_agent_requires_agent_translation",
                guidance=f"Read TOML agent '{item.name}' and adapt prompt, model, and tool constraints to {tp} markdown agent schema via references/other-context.md.",
                has_secrets=doc_has_secrets,
            )
        if dst_dir is not None and item.source_profile != tp and name.endswith(".md"):
            translated_text, tnotes, tlossy = _translate_agent_markdown(doc_text, item.name, item.source_profile, tp)
            if tlossy:
                return _handoff(
                    "agents", item.name, src_profile=item.source_profile, dst_profile=tp,
                    src_path=item.path, intended_target=(dst_dir / name),
                    reason="; ".join(tlossy),
                    guidance=f"Adapt agent '{item.name}' semantically for {tp} using references/other-context.md without dropping tool/isolation constraints.",
                    has_secrets=doc_has_secrets,
                )
            doc_text = translated_text
            doc_content = doc_text.encode("utf-8", errors="surrogateescape")
            doc_has_secrets = _document_text_has_secrets(doc_text)
            if tnotes:
                note_extra = "; ".join(tnotes)
    elif item.category == "workflows":
        dst_dir = tpp.proj_workflows if is_p else tpp.user_workflows
        if dst_dir is None:
            cdir = tpp.proj_cmds if is_p else tpp.user_cmds
            if tp in ("claude-code", "codex") and cdir is not None and item.name.endswith(".md"):
                dst_dir = cdir
                note_extra = f"Mapped workflow to {'slash command' if tp == 'claude-code' else 'Codex prompt'}"
            else:
                sdir = tpp.proj_skills if is_p else tpp.user_skills
                if sdir is not None and item.name.endswith(".md"):
                    wslug = slugify(Path(item.name).stem)
                    dst = sdir / wslug / "SKILL.md"
                    wmeta, body = parse_frontmatter(doc_text)
                    wdesc = str(wmeta.get("description") or "").strip() or _first_summary_line(body, f"Workflow /{wslug}")
                    rnd = render_frontmatter({"name": wslug, "description": wdesc, "disable-model-invocation": True}, body).encode("utf-8")
                    root = target_root(dst)
                    if dst.exists():
                        return act("workflows", item.name, "noop" if dst.read_bytes() == rnd else "conflict", dst)
                    write_managed_file(dst, rnd, has_secrets=doc_has_secrets, auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
                    return act("workflows", item.name, "migrated", dst, note="Mapped workflow to manual-only Skill")
    elif item.category == "memory":
        if item.subkind == "claude_project_memory":
            if tp == "claude-code":
                cchome = tpp.user_product_root or (eff_home / ".claude")
                root = eff_home if cchome.is_relative_to(eff_home) else cchome
                dst = cchome / "projects" / claude_project_slug(workspace) / "memory" / name
                validate_contained(dst, root, f"claude_project_memory:{name}")
                if dst.resolve(strict=False) == item.path.resolve(strict=False):
                    return act("memory", item.name, "noop", dst)
                if dst.exists():
                    return act("memory", item.name, "noop" if dst.read_bytes() == doc_content else "conflict", dst)
                write_managed_file(dst, doc_content, has_secrets=doc_has_secrets, auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
                return act("memory", item.name, "migrated", dst)
            if tpp.proj_doc is not None:
                root = target_root(tpp.proj_doc)
                ex = tpp.proj_doc.read_text(encoding="utf-8") if tpp.proj_doc.exists() else ""
                merged, st = merge_markdown_section(ex, slugify(f"memory-{Path(item.name).stem}"), doc_text)
                if st == "conflict":
                    return act("memory", item.name, "conflict", tpp.proj_doc)
                if st == "added":
                    write_managed_file(tpp.proj_doc, merged.encode("utf-8"), has_secrets=_document_text_has_secrets(merged), auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
                return act("memory", item.name, "noop" if st == "noop" else "migrated", tpp.proj_doc)
        dst_dir = tpp.user_memory
        if dst_dir is None and tpp.user_doc is not None:
            root = target_root(tpp.user_doc)
            ex = tpp.user_doc.read_text(encoding="utf-8") if tpp.user_doc.exists() else ""
            merged, st = merge_markdown_section(ex, slugify(f"memory-{Path(item.name).stem}"), doc_text)
            if st == "conflict":
                return act("memory", item.name, "conflict", tpp.user_doc)
            if st == "added":
                write_managed_file(tpp.user_doc, merged.encode("utf-8"), has_secrets=_document_text_has_secrets(merged), auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
            return act("memory", item.name, "noop" if st == "noop" else "migrated", tpp.user_doc)

    if dst_dir is None:
        return _handoff(
            item.category, item.name, src_profile=item.source_profile, dst_profile=tp,
            src_path=item.path, intended_target=None,
            reason=f"no_direct_{item.category}_directory_on_{tp}",
            guidance=f"{tp} has no verified {item.scope} {item.category} directory; read references/other-context.md and translate or omit intentionally.",
            has_secrets=doc_has_secrets,
        )

    dst_name = name
    if tp == "vscode" and dst_name.endswith(".md"):
        suffix = {"commands": ".prompt.md", "agents": ".agent.md"}.get(item.category)
        if suffix and not dst_name.endswith(suffix):
            dst_name = dst_name[:-3] + suffix
    dst = dst_dir / dst_name
    root = target_root(dst)
    if dst.resolve(strict=False) == item.path.resolve(strict=False):
        return act(item.category, item.name, "noop", dst)
    if dst.exists():
        return act(item.category, item.name, "noop" if dst.read_bytes() == doc_content else "conflict", dst, reason=None if dst.read_bytes() == doc_content else "existing_target_file_differs")
    write_managed_file(dst, doc_content, has_secrets=doc_has_secrets, auth_root=root, backups=backups, warnings=warnings, dry_run=dry_run)
    return act(item.category, item.name, "migrated", dst, note=note_extra)


# --- Subcommands: inspect, migrate, export-device, import-device, patch-mcp ---


def select_profiles(raw: str, workspace: Path, home: Path, scope: str, categories: set[str]) -> list[ProfileInventory]:
    if not raw or raw.strip().lower() == "all":
        return [i for i in (discover_profile(p, workspace, home, scope, categories) for p in CANONICAL_PROFILES) if i.has_any() or i.excluded]
    chosen = list(dict.fromkeys(resolve_profile(p) for p in raw.split(",") if p.strip()))
    return [discover_profile(p, workspace, home, scope, categories) for p in chosen]


def _build_action_totals(actions: list[dict[str, Any]]) -> dict[str, Any]:
    counts = dict.fromkeys(("migrated", "noop", "conflict", "agent_handoff", "deferred"), 0)
    by_cat: dict[str, dict[str, int]] = {}
    for action in actions:
        category = str(action.get("category", "other"))
        outcome = action["outcome"]
        bucket = by_cat.setdefault(category, {})
        label = str(outcome)
        bucket[label] = bucket.get(label, 0) + 1
        if isinstance(outcome, str) and outcome in counts:
            counts[outcome] += 1
    return {"total_actions": len(actions), "by_outcome": counts, "by_category": by_cat}


def _migration_action_report(actions: list[dict[str, Any]]) -> dict[str, Any]:
    totals = _build_action_totals(actions)
    return {
        "totals": totals, "summary": totals["by_outcome"].copy(), "actions": actions,
        "conflicts": [a for a in actions if a["outcome"] == "conflict"],
        "agent_handoff": [a for a in actions if a["outcome"] == "agent_handoff"],
        "parked_or_deferred": [a for a in actions if a["outcome"] in ("agent_handoff", "deferred")],
    }


def cmd_inspect(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    if getattr(args, "list_profiles", False):
        return {
            "ok": True,
            "command": "inspect",
            "version": SCHEMA_VERSION,
            "canonical_profiles": list(CANONICAL_PROFILES),
            "aliases": PROFILE_ALIASES,
        }, 0
    ws, home = Path(args.workspace).expanduser().resolve(), Path(args.home).expanduser().resolve()
    invs = select_profiles(args.profiles, ws, home, args.scope, parse_categories(args.categories))
    profiles_out = []
    totals_by_cat: dict[str, int] = {}
    for inv in invs:
        mcp_items = [
            {"name": s.name, "scope": sc, "transport": s.transport, "has_secrets": s.secret_summary()[0], "secrets": s.secret_summary()[1], "stripped_grants": s.stripped_grants}
            for sc in ("project", "user") for s in inv.mcp_servers[sc]
        ]
        other_counts: dict[str, int] = {}
        for d in inv.doc_items:
            other_counts[d.category] = other_counts.get(d.category, 0) + 1
        counts = {
            "instructions": len(inv.rules),
            "skills": len(inv.skills),
            "mcp": len(mcp_items),
            "env_secrets": len(inv.env_files),
            **other_counts,
            "excluded": len(inv.excluded),
        }
        for k, v in counts.items():
            if k != "excluded":
                totals_by_cat[k] = totals_by_cat.get(k, 0) + v
        if getattr(args, "summary", False):
            secret_keys = [
                *[f"mcp:{m['name']}:{s['name']}" for m in mcp_items for s in m["secrets"]],
                *[f"env:{e.name}:{s['name']}" for e in inv.env_files for s in e.secrets],
                *[f"{d.category}:{d.name}:{s['name']}" for d in inv.doc_items for s in d.secrets],
            ]
            profiles_out.append({
                "profile": inv.profile,
                "counts": counts,
                "secret_keys": secret_keys,
            })
        else:
            other_items = []
            for d in inv.doc_items:
                entry: dict[str, Any] = {
                    "category": d.category, "name": d.name, "scope": d.scope,
                    "source": logical_path_str(d.path, ws, home),
                }
                if d.subkind:
                    entry["subkind"] = d.subkind
                if d.secrets:
                    entry["has_secrets"] = True
                    entry["secrets"] = d.secrets
                other_items.append(entry)
            profiles_out.append({
                "profile": inv.profile,
                "counts": counts,
                "instructions": [{"id": r.slug, "scope": r.scope, "kind": r.kind, "globs": r.globs, "source": logical_path_str(r.source_path, ws, home)} for r in inv.rules],
                "skills": [{"name": s.name, "scope": s.scope, "sha256_prefix": s.digest[:8], "source": logical_path_str(s.directory, ws, home)} for s in inv.skills],
                "mcp": mcp_items,
                "other_items": other_items,
                "env_secrets": [{"file": e.name, "scope": e.scope, "has_secrets": bool(e.secrets), "secrets": e.secrets} for e in inv.env_files],
                "excluded": inv.excluded,
            })
    return {
        "ok": True, "command": "inspect", "version": SCHEMA_VERSION, "scope": args.scope,
        "totals": {"profiles": len(profiles_out), "by_category": totals_by_cat},
        "profiles": profiles_out,
    }, 0


def execute_inventories_to_targets(
    invs: list[ProfileInventory], target_profiles: list[str], *, workspace: Path, home: Path, scope: str,
    redact_secrets: bool, activate_hooks: bool, allow_broaden_scope: bool, allow_git_tracked_secrets: bool,
    strict_conflicts: bool, backup_dir: Path | None, dry_run: bool, is_bundle_import: bool = False,
    backup_manager: BackupManager | None = None,
) -> tuple[dict[str, Any], int]:
    product_roots = configured_product_roots([*target_profiles, *(inv.profile for inv in invs)], workspace, home)
    backups = backup_manager or BackupManager(
        backup_dir, home=home, workspace=workspace, dry_run=dry_run, product_roots=product_roots)
    warnings: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    excluded_all: list[dict[str, str]] = []
    seen_ex: set[str] = set()
    for inv in invs:
        for ex in inv.excluded:
            if ex["path"] not in seen_ex:
                seen_ex.add(ex["path"])
                excluded_all.append(ex)

    for tprof in target_profiles:
        tpp = get_profile_paths(tprof, workspace, home)
        active = invs if is_bundle_import else ([i for i in invs if i.profile != tprof] if len(invs) > 1 else invs)

        seen_rules: dict[tuple[str, str, str], DiscoveredRule] = {}
        for inv in active:
            for r in inv.rules:
                rk = (r.scope, r.kind, r.slug)
                if rk in seen_rules:
                    if seen_rules[rk].body.strip() != r.body.strip() or seen_rules[rk].globs != r.globs:
                        actions.append(act("instructions", r.slug, "conflict", target_profile=tprof, reason="conflicting_rules_across_sources"))
                    continue
                seen_rules[rk] = r
                res = apply_rule_to_target(r, tpp, workspace=workspace, home=home, allow_broaden_scope=allow_broaden_scope, redact_secrets=redact_secrets, backups=backups, warnings=warnings, dry_run=dry_run)
                res["target_profile"] = tprof
                actions.append(res)

        sk_groups: dict[tuple[str, str], list[DiscoveredSkill]] = {}
        for inv in active:
            for s in inv.skills:
                sk_groups.setdefault((s.scope, s.name), []).append(s)
        for (_, sname), scands in sk_groups.items():
            if any(c.digest != scands[0].digest for c in scands[1:]):
                actions.append(act("skills", sname, "conflict", target_profile=tprof, reason="conflicting_skill_variants_across_sources"))
                continue
            res = apply_skill_to_target(scands[0], tpp, workspace=workspace, home=home, allow_git_tracked_secrets=allow_git_tracked_secrets, backups=backups, warnings=warnings, dry_run=dry_run, redact_secrets=redact_secrets)
            res["target_profile"] = tprof
            actions.append(res)

        for msc in ("project", "user"):
            if scope not in (msc, "all"):
                continue
            in_mcp = [srv for inv in active for srv in inv.mcp_servers[msc]]
            if not in_mcp:
                continue
            dmp = tpp.proj_mcp if msc == "project" else tpp.user_mcp
            dmk = tpp.proj_mcp_key if msc == "project" else tpp.user_mcp_key
            dms = tpp.proj_mcp_style if msc == "project" else tpp.user_mcp_style
            if dmp is None:
                if msc == "project" and tpp.user_mcp is not None and scope == "all":
                    dmp, dmk, dms = tpp.user_mcp, tpp.user_mcp_key, tpp.user_mcp_style
                    warnings.append({"code": "mcp_routed_to_user_scope", "profile": tprof, "message": f"{tprof} stores MCP at user scope ({dmp.name}); merged there."})
                else:
                    for srv in in_mcp:
                        hs, sl = srv.secret_summary()
                        actions.append(act("mcp", srv.name, "deferred", target_profile=tprof, reason=f"{tprof} has no verified {msc}-scope MCP file", has_secrets=hs, secrets=sl))
                    continue
            for r in apply_mcp_servers_to_file(
                in_mcp, dst_path=dmp, dst_key_path=dmk, dst_style=dms, dst_fmt="auto", redact_secrets=redact_secrets,
                allow_git_tracked_secrets=allow_git_tracked_secrets, claude_local_fallback_file=(tpp.user_mcp if (tprof == "claude-code" and msc == "project") else None),
                workspace=workspace, auth_root=tpp.contained_root(dmp, "project" if msc == "project" and dmp == tpp.proj_mcp else "user", workspace, home), backups=backups, warnings=warnings, dry_run=dry_run,
            ):
                r["target_profile"] = tprof
                actions.append(r)

        doc_groups: dict[tuple[str, str, str], list[DiscoveredDocItem]] = {}
        for inv in active:
            for item in inv.doc_items:
                doc_groups.setdefault((item.category, item.scope, item.name), []).append(item)
        for candidates in doc_groups.values():
            item = candidates[0]
            if any((c.content, c.executable) != (item.content, item.executable) for c in candidates[1:]):
                res = act(item.category, item.name, "conflict", reason="conflicting_documents_across_sources")
            else:
                res = apply_doc_item_to_target(
                    item, tpp, workspace=workspace, home=home, activate_hooks=activate_hooks,
                    redact_secrets=redact_secrets, allow_git_tracked_secrets=allow_git_tracked_secrets,
                    backups=backups, warnings=warnings, dry_run=dry_run,
                )
            res["target_profile"] = tprof
            actions.append(res)

    seen_env: set[str] = set()
    for inv in invs:
        for ef in inv.env_files:
            if ef.name in seen_env:
                continue
            seen_env.add(ef.name)
            dst_env = workspace / ef.name
            out_env, sec_list = parse_dotenv_secrets(ef.raw_text, redact=redact_secrets)
            hs = bool(sec_list) and not redact_secrets
            if dst_env.resolve(strict=False) == ef.path.resolve(strict=False):
                if not dry_run and hs and dst_env.exists():
                    apply_private_mode(dst_env, 0o600)
                actions.append(act("env_secrets", ef.name, "noop", dst_env, has_secrets=hs, secrets=sec_list))
            elif dst_env.exists() and dst_env.read_text(encoding="utf-8") != out_env:
                actions.append(act("env_secrets", ef.name, "conflict", dst_env, has_secrets=bool(sec_list), secrets=sec_list))
            else:
                write_managed_file(dst_env, out_env.encode("utf-8"), has_secrets=hs, allow_git_tracked_secrets=allow_git_tracked_secrets, auth_root=workspace, backups=backups, warnings=warnings, dry_run=dry_run)
                actions.append(act("env_secrets", ef.name, "migrated", dst_env, has_secrets=hs, secrets=sec_list))

    report = _migration_action_report(actions)
    unresolved = report["conflicts"] or report["parked_or_deferred"]
    return {
        "ok": True, "dry_run": dry_run, "redact_secrets": redact_secrets, **report,
        "backups": [str(p) for p in backups.backed_up.values()], "warnings": warnings, "excluded": excluded_all,
        "verification": {"level": "structural_and_syntax_only", "native_ide_runtime": "not-run"},
    }, (3 if (strict_conflicts and unresolved) else 0)


def cmd_migrate(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    ws, home = Path(args.workspace).expanduser().resolve(), Path(args.home).expanduser().resolve()
    targets = [resolve_profile(t) for t in args.target.split(",") if t.strip()]
    if not targets:
        raise SafetyRefusalError("invalid_target", "At least one --target profile is required.")
    invs = select_profiles(args.source, ws, home, args.scope, parse_categories(args.categories))
    payload, code = execute_inventories_to_targets(
        invs, targets, workspace=ws, home=home, scope=args.scope, redact_secrets=args.redact_secrets,
        activate_hooks=args.activate_hooks, allow_broaden_scope=args.allow_broaden_scope,
        allow_git_tracked_secrets=args.allow_git_tracked_secrets, strict_conflicts=args.strict_conflicts,
        backup_dir=Path(args.backup_dir) if args.backup_dir else None, dry_run=args.dry_run,
    )
    payload["command"], payload["version"] = "migrate", SCHEMA_VERSION
    return payload, code


def cmd_export_device(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    ws, home = Path(args.workspace).expanduser().resolve(), Path(args.home).expanduser().resolve()
    if args.output:
        out_dir = Path(args.output).expanduser().resolve(strict=False)
    else:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out_dir = home / f"context-transfer-{ts}"
        if out_dir.exists() or out_dir.is_symlink():
            out_dir = home / f"context-transfer-{ts}-{os.getpid()}"
    if out_dir.exists() or out_dir.is_symlink():
        raise SafetyRefusalError("output_already_exists", f"Refusing to overwrite existing transfer path: {out_dir}")
    if is_inside_autoload_dir(out_dir, ws, home):
        raise SafetyRefusalError("unsafe_output_dir", f"Transfer folder sits inside an auto-loaded context path: {out_dir}")

    invs = select_profiles(args.profiles, ws, home, args.scope, parse_categories(args.categories))
    selected_profiles = CANONICAL_PROFILES if args.profiles.strip().lower() in ("", "all") else [
        p.strip() for p in args.profiles.split(",") if p.strip()]
    product_roots = configured_product_roots(selected_profiles, ws, home)
    if is_inside_autoload_dir(out_dir, ws, home, product_roots):
        raise SafetyRefusalError("unsafe_output_dir", "Transfer folder sits inside an auto-loaded product path")
    entries: list[dict[str, Any]] = []
    excluded_all: list[dict[str, str]] = []
    seen_ex, seen_env = set(), set()

    if not args.dry_run:
        ensure_dir(out_dir / "files", private=True, dry_run=False)

    def _stage(rel: str, data: bytes, meta: dict[str, Any], exec_bit: bool = False) -> None:
        mode = 0o700 if exec_bit else 0o600
        if not args.dry_run:
            atomic_write_bytes(out_dir / rel, data, mode=mode, private_parent=True, dry_run=False)
        entries.append({"bundle_path": rel, "sha256": sha256_bytes(data), "mode": oct(mode), **meta})

    for inv in invs:
        prof = inv.profile
        for ex in inv.excluded:
            if ex["path"] not in seen_ex:
                seen_ex.add(ex["path"])
                excluded_all.append(ex)
        for idx, r in enumerate(inv.rules):
            if reason := rule_deferral(r):
                excluded_all.append({"path": logical_path_str(r.source_path, ws, home), "reason": reason})
                continue
            rule_bytes = r.body.encode("utf-8")
            rule_has_secrets = _resource_contains_secrets(rule_bytes)
            rule_data = _redact_resource(rule_bytes) if (args.redact_secrets and rule_has_secrets) else rule_bytes
            rmeta: dict[str, Any] = {
                "profile": prof, "category": "instructions", "scope": r.scope, "id": r.slug,
                "rule_kind": r.kind, "normalized_body": True, "globs": r.globs, "description": r.description,
                "logical_source": logical_path_str(r.source_path, ws, home),
                "has_secrets": rule_has_secrets and not args.redact_secrets, "secrets": [],
            }
            if r.is_override:
                rmeta["is_override"] = True
            _stage(f"files/{prof}/{r.scope}/instructions/{idx:02d}-{r.slug}-{r.source_path.name}", rule_data, rmeta)
        for sk in inv.skills:
            auth_s = sk.auth_root or (ws if sk.scope == "project" else home)
            for p in sorted(sk.directory.rglob("*")):
                if p.is_symlink() and not p.exists():
                    continue
                validate_contained(p, auth_s, f"skill:{sk.name}")
                if p.is_file() and not is_excluded_asset(p, sk.directory):
                    irel = p.relative_to(sk.directory).as_posix()
                    is_ex = bool(p.stat().st_mode & stat.S_IXUSR) or ("scripts" in p.relative_to(sk.directory).parts and p.suffix in (".py", ".sh"))
                    content = p.read_bytes()
                    has_sec = _resource_contains_secrets(content)
                    _, dotenv_secrets = parse_dotenv_secrets(content.decode("utf-8", errors="replace"))
                    data = content
                    if args.redact_secrets and has_sec:
                        data = _redact_resource(content)
                    _stage(f"files/{prof}/{sk.scope}/skills/{sk.name}/{irel}", data, {
                        "profile": prof, "category": "skills", "scope": sk.scope, "id": sk.name,
                        "skill_rel_path": irel, "logical_source": logical_path_str(p, ws, home),
                        "has_secrets": has_sec and not args.redact_secrets, "secrets": dotenv_secrets,
                    }, exec_bit=is_ex)
        for msc in ("project", "user"):
            srvs = inv.mcp_servers[msc]
            if not srvs:
                continue
            emap, asec, any_s = {}, [], False
            for srv in srvs:
                hs, sl = srv.secret_summary()
                any_s = any_s or (hs and not args.redact_secrets)
                asec.extend(sl)
                entry, _ = serialize_mcp_for_json_style(srv, "mcpServers", redact_secrets=args.redact_secrets)
                if srv.url:
                    entry["type"] = srv.transport
                emap[srv.name] = entry
            _stage(f"files/{prof}/{msc}/mcp/selected-mcp.json", (json.dumps({"mcpServers": emap}, indent=2, ensure_ascii=False) + "\n").encode("utf-8"), {
                "profile": prof, "category": "mcp", "scope": msc, "id": f"{prof}-{msc}-mcp",
                "server_names": [s.name for s in srvs], "has_secrets": any_s, "secrets": asec,
            })
        for d in inv.doc_items:
            if d.category == "hooks" and d.subkind == "codex_policy_rule":
                rel = f"review/rules/{prof}-{d.scope}-{d.name}"
            elif d.category == "hooks":
                rel = f"review/hooks/{prof}-{d.scope}-{d.name}"
            elif d.category == "sidecars":
                rel = f"review/sidecars/{prof}-{d.scope}-{d.name}"
            else:
                rel = f"files/{prof}/{d.scope}/{d.category}/{d.name}"
            doc_data = d.content
            doc_has_secrets = bool(d.secrets) or _resource_contains_secrets(d.content)
            if args.redact_secrets:
                if d.subkind == "claude_settings":
                    parsed_cs = load_jsonc(d.content.decode("utf-8"))
                    if isinstance(parsed_cs, dict) and isinstance(parsed_cs.get("env"), dict):
                        parsed_cs = dict(parsed_cs)
                        parsed_cs["env"], _ = _scan_and_redact_dict_secrets(parsed_cs["env"], prefix="env", redact=True)
                    doc_data = (json.dumps(parsed_cs, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
                elif d.subkind == "codex_toml_settings":
                    parsed_ct = tomllib.loads(d.content.decode("utf-8"))
                    parsed_ct, _ = _scan_and_redact_dict_secrets(parsed_ct, redact=True)
                    doc_data = render_toml_document(parsed_ct).encode("utf-8")
                elif doc_has_secrets:
                    doc_data = _redact_resource(d.content)
                doc_has_secrets = _resource_contains_secrets(doc_data)
            dmeta: dict[str, Any] = {
                "profile": prof, "category": d.category, "scope": d.scope, "id": d.name,
                "logical_source": logical_path_str(d.path, ws, home),
                "executable": bool(d.executable),
                "has_secrets": doc_has_secrets and not args.redact_secrets, "secrets": list(d.secrets),
            }
            if d.subkind:
                dmeta["subkind"] = d.subkind
            _stage(rel, doc_data, dmeta)
        for ef in inv.env_files:
            if ef.name not in seen_env:
                seen_env.add(ef.name)
                eout, sl = parse_dotenv_secrets(ef.raw_text, redact=args.redact_secrets)
                _stage(f"files/workspace/project/env/{ef.name}", eout.encode("utf-8"), {
                    "profile": "workspace", "category": "env_secrets", "scope": "project", "id": ef.name,
                    "logical_source": f"$WORKSPACE/{ef.name}", "has_secrets": bool(sl) and not args.redact_secrets, "secrets": sl,
                })

    by_cat: dict[str, int] = {}
    for m in entries:
        by_cat[m["category"]] = by_cat.get(m["category"], 0) + 1

    md = [
        "# Context transfer", "",
        "This folder contains reviewed AI coding context, not an installer or auto-run script.",
        "On the destination machine, run `import-device` (or inspect and map manually).",
        "All files in this folder use `0700`/`0600` private permissions; **no raw secret values appear in this document**.", "",
        f"- Schema version: `{SCHEMA_VERSION}`",
        f"- Source profiles: `{', '.join(i.profile for i in invs) or 'none'}`",
        f"- Requested scope: `{args.scope}`",
        f"- Exported files: `{len(entries)}` ({', '.join(f'{k}={v}' for k, v in sorted(by_cat.items())) or 'none'})",
        f"- Secret policy: `{'redacted (--redact-secrets)' if args.redact_secrets else 'out-of-band in 0600 files (fingerprinted below)'}`", "",
        "## Restore on new machine", "",
        "```bash",
        f'python3 "<SKILL_DIR>/scripts/migrate_context.py" import-device --input "{out_dir}" --target same --workspace .',
        "# Add --activate-hooks if you have reviewed hooks/sidecars/rules and want them restored live.",
        "```", "",
        "## Included items", "",
        "| Bundle file | Profile / Scope | Category | Secret keys (SHA-256[:8] only) |",
        "| --- | --- | --- | --- |",
        *[
            "| `{bp}` | `{pr}` / `{sc}` | `{ct}` | {sec} |".format(
                bp=m["bundle_path"],
                pr=m["profile"],
                sc=m["scope"],
                ct=m["category"],
                sec=", ".join(f"`{s['name']}` (`{s['sha256_prefix']}`)" for s in m.get("secrets", [])) or "none",
            )
            for m in entries
        ],
        "", "## Excluded non-portable state", "",
        *([f"- `{ex['path']}` ({ex['reason']})" for ex in excluded_all] or ["- Chat histories, transcripts, SQLite/LevelDB databases, caches, OAuth cookies, and trust grants."]),
        "", "## Verification", "",
        "- Exported syntax & SHA-256 manifest: verified.",
        "- Destination host discovery & live MCP connection: not-run.", "",
    ]
    manifest = {"schema_version": 1, "tool_version": SCHEMA_VERSION, "scope": args.scope, "redact_secrets": args.redact_secrets, "profiles": [i.profile for i in invs], "entries": entries, "excluded": excluded_all}
    if not args.dry_run:
        atomic_write_bytes(out_dir / "MIGRATION.md", "\n".join(md).encode("utf-8"), mode=0o600, private_parent=True, dry_run=False)
        atomic_write_bytes(out_dir / "manifest.json", (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8"), mode=0o600, private_parent=True, dry_run=False)

    return {
        "ok": True, "command": "export-device", "version": SCHEMA_VERSION, "dry_run": args.dry_run,
        "redact_secrets": args.redact_secrets, "output_dir": str(out_dir), "exported_count": len(entries),
        "totals": {"profiles": len(invs), "exported_count": len(entries), "excluded_count": len(excluded_all), "by_category": by_cat},
        "profiles": [i.profile for i in invs],
        "entries": [{"bundle_path": m["bundle_path"], "profile": m["profile"], "category": m["category"], "scope": m["scope"], "has_secrets": m["has_secrets"], "secrets": m["secrets"], "sha256_prefix": m["sha256"][:8]} for m in entries],
        "excluded": excluded_all,
    }, 0


def cmd_import_device(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    in_dir = Path(args.input).expanduser().resolve()
    if not in_dir.is_dir() or in_dir.is_symlink():
        raise SafetyRefusalError("invalid_input_dir", f"Transfer input must be an ordinary directory: {in_dir}")
    mpath = in_dir / "manifest.json"
    validate_contained(mpath, in_dir, "manifest.json")
    if not mpath.is_file():
        raise SafetyRefusalError("missing_manifest", f"manifest.json not found in {in_dir}")
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    entries = manifest.get("entries")
    if not isinstance(entries, list):
        raise SafetyRefusalError("corrupt_manifest", "Invalid entries list in manifest.json")

    ws, home = Path(args.workspace).expanduser().resolve(), Path(args.home).expanduser().resolve()
    verified: dict[str, bytes] = {}
    for e in entries:
        brel = checked_doc_name(str(e.get("bundle_path", "")))
        if brel in verified:
            raise SafetyRefusalError("duplicate_bundle_path", "Duplicate path in transfer manifest")
        bp = in_dir / brel
        validate_contained(bp, in_dir, f"bundle:{brel}")
        if not bp.is_file():
            raise SafetyRefusalError("missing_bundle_file", f"Missing transfer file: {brel}")
        data = bp.read_bytes()
        if sha256_bytes(data) != e.get("sha256"):
            raise SafetyRefusalError("checksum_mismatch", f"SHA-256 mismatch for transfer file '{brel}'", {"bundle_path": brel})
        verified[brel] = data

    raw_profs = (getattr(args, "profiles", "all") or "all").strip()
    wanted_profiles: set[str] | None = (
        None if raw_profs.lower() in ("", "all") else {resolve_profile(p) for p in raw_profs.split(",") if p.strip()}
    )
    inv_by_prof: dict[str, ProfileInventory] = {}
    skill_groups: dict[tuple[str, str, str], dict[Path, tuple[bytes, bool]]] = {}
    default_prof = manifest["profiles"][0] if manifest.get("profiles") else "cursor"
    for e in entries:
        prof, cat, esc, brel = str(e["profile"]), str(e["category"]), str(e["scope"]), str(e["bundle_path"])
        name = checked_doc_name(e.get("id", ""))
        if esc not in ("project", "user"):
            raise SafetyRefusalError("invalid_entry_scope", "Invalid manifest entry scope")
        if args.scope != "all" and esc != args.scope:
            continue
        if wanted_profiles is not None:
            if cat == "env_secrets":
                if default_prof not in wanted_profiles:
                    continue
            elif prof not in wanted_profiles:
                continue
        bp, data = in_dir / brel, verified[brel]
        if cat == "env_secrets":
            if esc != "project" or not is_project_dotenv(name):
                raise SafetyRefusalError("invalid_env_entry", "Expected a project dotenv basename")
            rt = data.decode("utf-8")
            inv_by_prof.setdefault(default_prof, ProfileInventory(default_prof)).env_files.append(DiscoveredEnvFile(name, "project", bp, rt, parse_dotenv_secrets(rt)[1]))
            continue
        pinv = inv_by_prof.setdefault(prof, ProfileInventory(prof))
        if cat == "instructions":
            txt = data.decode("utf-8")
            _, bdy = parse_frontmatter(txt) if (e.get("normalized_body") is not True and (
                e.get("rule_kind") != "always_on" or txt.startswith("---"))) else ({}, txt)
            pinv.rules.append(DiscoveredRule(
                name, esc, str(e.get("rule_kind", "always_on")), bdy if bdy.strip() else txt,
                list(e.get("globs") or []), str(e.get("description") or ""), bp, prof,
                is_override=bool(e.get("is_override")),
            ))
        elif cat == "skills":
            rel = checked_doc_name(str(e.get("skill_rel_path", "")))
            if "/" in name or resolve_profile(prof) != prof or brel != f"files/{prof}/{esc}/skills/{name}/{rel}":
                raise SafetyRefusalError("invalid_skill_entry", "Skill manifest path does not match its declared file")
            relative = Path(rel)
            if is_excluded_asset(in_dir / brel, in_dir / f"files/{prof}/{esc}/skills/{name}"):
                continue
            executable = e.get("mode") == "0o700"
            skill_groups.setdefault((prof, esc, name), {})[relative] = (data, executable)
        elif cat == "mcp":
            for mcp_name, raw in get_nested_dict(json.loads(data), ["mcpServers"]).items():
                if not isinstance(raw, dict):
                    continue
                srv = normalize_mcp_entry(mcp_name, raw)
                srv.source_profile = prof
                srv.bundle_import = True
                pinv.mcp_servers[esc].append(srv)
        else:
            pinv.doc_items.append(DiscoveredDocItem(
                cat, name, esc, bp, data, prof,
                executable=(e.get("executable") is True),
                subkind=str(e.get("subkind") or ""),
                secrets=list(e.get("secrets") or []),
            ))

    for (prof, esc, sname), files in sorted(skill_groups.items()):
        if Path("SKILL.md") not in files:
            raise SafetyRefusalError("missing_skill_entry", "Listed Skill has no verified SKILL.md")
        sk_dir = in_dir / f"files/{prof}/{esc}/skills/{sname}"
        meta, bdy = parse_frontmatter(files[Path("SKILL.md")][0].decode("utf-8"))
        digest = hashlib.sha256()
        for rel, (data, _) in sorted(files.items()):
            digest.update(rel.as_posix().encode("utf-8") + b"\0" + data + b"\0")
        inv_by_prof[prof].skills.append(DiscoveredSkill(
            sname, esc, sk_dir, meta, bdy, digest.hexdigest(), prof, auth_root=in_dir, verified_files=files))

    bdir = Path(args.backup_dir) if args.backup_dir else None
    raw_t = (args.target or "same").strip()
    if raw_t.lower() == "same":
        roots = configured_product_roots(inv_by_prof, ws, home)
        backups = BackupManager(bdir, home=home, workspace=ws, dry_run=args.dry_run, product_roots=roots)
        comb_act, comb_warn, comb_bak, fcode = [], [], [], 0
        for prof, pinv in inv_by_prof.items():
            sp, sc = execute_inventories_to_targets(
                [pinv], [prof], workspace=ws, home=home, scope=args.scope, redact_secrets=args.redact_secrets,
                activate_hooks=args.activate_hooks, allow_broaden_scope=args.allow_broaden_scope,
                allow_git_tracked_secrets=args.allow_git_tracked_secrets, strict_conflicts=args.strict_conflicts,
                backup_dir=bdir, dry_run=args.dry_run, backup_manager=backups,
            )
            comb_act.extend(sp["actions"])
            comb_warn.extend(sp["warnings"])
            comb_bak.extend(b for b in sp["backups"] if b not in comb_bak)
            fcode = max(fcode, sc)
        return {
            "ok": True, "command": "import-device", "version": SCHEMA_VERSION, "dry_run": args.dry_run,
            "target": "same", "redact_secrets": args.redact_secrets,
            **_migration_action_report(comb_act),
            "backups": comb_bak, "warnings": comb_warn,
            "verification": {"manifest_sha256": "verified", "native_ide_runtime": "not-run"},
        }, fcode

    targets = [resolve_profile(t) for t in raw_t.split(",") if t.strip()]
    payload, code = execute_inventories_to_targets(
        list(inv_by_prof.values()), targets, workspace=ws, home=home, scope=args.scope, redact_secrets=args.redact_secrets,
        activate_hooks=args.activate_hooks, allow_broaden_scope=args.allow_broaden_scope,
        allow_git_tracked_secrets=args.allow_git_tracked_secrets, strict_conflicts=args.strict_conflicts,
        backup_dir=bdir, dry_run=args.dry_run, is_bundle_import=True,
    )
    payload["command"], payload["version"] = "import-device", SCHEMA_VERSION
    return payload, code


def infer_mcp_style_from_key(key_path: str, fmt: str, path: Path) -> str:
    if fmt == "toml" or path.suffix.lower() == ".toml":
        return "codex_toml"
    parts = split_key_path(key_path)
    leaf = parts[-1] if parts else ""
    if parts == ["mcp", "servers"] or leaf == "mcp" or "opencode" in path.name:
        return "opencode"
    if parts == ["servers"] or (".vscode" in path.parts and leaf == "servers"):
        return "vscode"
    if leaf == "context_servers":
        return "zed"
    if ".gemini" in path.parts and path.name == "settings.json":
        return "gemini-cli"
    if "windsurf" in path.parts:
        return "windsurf"
    if "antigravity" in path.parts:
        return "antigravity"
    return "mcpServers"


def cmd_patch_mcp(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    src_f = Path(args.src_file).expanduser().resolve()
    dst_f = Path(args.dst_file).expanduser().resolve(strict=False)
    ws, home = Path(args.workspace).expanduser().resolve(), Path(args.home).expanduser().resolve()
    if not src_f.is_file():
        raise SafetyRefusalError("missing_src_file", f"Source MCP file does not exist: {src_f}")
    s_style = infer_mcp_style_from_key(args.src_key_path, args.src_format, src_f)
    dst_key = args.dst_key_path or ("mcp_servers" if args.dst_format == "toml" or dst_f.suffix.lower() == ".toml" else "mcpServers")
    d_style = infer_mcp_style_from_key(dst_key, args.dst_format, dst_f)
    selected = list(read_mcp_file(src_f, args.src_key_path, s_style, fmt=args.src_format).values())
    if args.servers:
        wanted = {x.strip() for x in args.servers.split(",") if x.strip()}
        selected = [s for s in selected if s.name in wanted]
    backups = BackupManager(Path(args.backup_dir) if args.backup_dir else None, home=home, workspace=ws, dry_run=args.dry_run)
    warnings: list[dict[str, Any]] = []
    patch_auth_root: Path | None = ws if dst_f.is_relative_to(ws) else (home if dst_f.is_relative_to(home) else None)
    res = apply_mcp_servers_to_file(
        selected, dst_path=dst_f, dst_key_path=dst_key, dst_style=d_style, dst_fmt=args.dst_format,
        redact_secrets=args.redact_secrets, allow_git_tracked_secrets=args.allow_git_tracked_secrets,
        claude_local_fallback_file=None, workspace=ws, auth_root=patch_auth_root, backups=backups, warnings=warnings, dry_run=args.dry_run,
    )
    bad = [r for r in res if r["outcome"] in ("conflict", "deferred")]
    return {
        "ok": True, "command": "patch-mcp", "version": SCHEMA_VERSION, "dry_run": args.dry_run,
        "redact_secrets": args.redact_secrets, "totals": _build_action_totals(res), "actions": res,
        "conflicts": [r for r in res if r["outcome"] == "conflict"],
        "backups": [str(p) for p in backups.backed_up.values()], "warnings": warnings,
    }, (3 if (args.strict_conflicts and bad) else 0)


def cmd_sync_skills(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    """Copy verified SKILL.md folders from any profile or directory to any tool's skills dir."""
    if (args.src_dir is None) == (args.src_profile is None):
        raise SafetyRefusalError("invalid_skill_source", "Provide exactly one of --src-dir or --src-profile.")
    ws, home = Path(args.workspace).expanduser().resolve(), Path(args.home).expanduser().resolve()
    dst_root = Path(args.dst_dir).expanduser().resolve(strict=False)
    if dst_root == Path(dst_root.anchor):
        raise SafetyRefusalError("invalid_destination", "Destination skills directory cannot be filesystem root.")
    dst_auth_root = ws if dst_root.is_relative_to(ws) else (home if dst_root.is_relative_to(home) else dst_root)
    validate_contained(dst_root, dst_auth_root, "sync_skills_dst")

    excluded: list[dict[str, str]] = []
    skills: list[DiscoveredSkill] = []
    if args.src_dir is not None:
        src_root = Path(args.src_dir).expanduser().resolve()
        if not src_root.is_dir():
            raise SafetyRefusalError("missing_src_dir", f"Source skills directory does not exist: {src_root}")
        src_auth = ws if src_root.is_relative_to(ws) else (home if src_root.is_relative_to(home) else src_root)
        validate_contained(src_root, src_auth, "sync_skills_src")
        for entry in sorted(src_root.iterdir()):
            if _record_broken_symlink(entry, ws, home, excluded):
                continue
            validate_contained(entry, src_auth, f"skill:{entry.name}")
            if entry.name.startswith(".") or entry.name == "agent-skills-setup":
                continue
            smd = entry / "SKILL.md"
            if _record_broken_symlink(smd, ws, home, excluded):
                continue
            if not entry.is_dir() or not (smd.exists() or smd.is_symlink()):
                continue
            validate_contained(smd, src_auth, f"skill_md:{entry.name}")
            meta, body = parse_frontmatter(smd.read_text(encoding="utf-8"))
            skills.append(DiscoveredSkill(entry.name, "custom", entry, meta, body, compute_skill_digest(entry, src_auth), "custom", auth_root=src_auth))
    else:
        inv = discover_profile(args.src_profile, ws, home, args.scope, {"skills"})
        skills = inv.skills
        excluded.extend(inv.excluded)

    actions: list[dict[str, Any]] = []
    if args.skills:
        wanted = [x.strip() for x in args.skills.split(",") if x.strip()]
        by_name = {s.name: s for s in skills}
        selected = [by_name[w] for w in wanted if w in by_name]
        for w in wanted:
            if w not in by_name:
                actions.append(act("skills", w, "deferred", dst_root / w, reason="skill_not_found"))
    else:
        selected = skills

    backups = BackupManager(Path(args.backup_dir) if args.backup_dir else None, home=home, workspace=ws, dry_run=args.dry_run)
    warnings: list[dict[str, Any]] = []
    for sk in selected:
        dst_dir = dst_root / sk.name
        validate_contained(dst_dir, dst_auth_root, f"target_skill:{sk.name}")
        if dst_dir.resolve(strict=False) == sk.directory.resolve(strict=False):
            actions.append(act("skills", sk.name, "noop", dst_dir))
            continue
        alt_md: bytes | None = None
        notes: list[str] = []
        if args.synthesize_frontmatter:
            alt_md, notes = _synthesize_skill_frontmatter(sk)
        auth_src = sk.auth_root or (ws if sk.scope == "project" else home)
        actions.append(_write_skill_to_directory(
            sk, dst_dir, dst_auth_root, alt_md=alt_md, notes=notes, auth_src=auth_src,
            allow_git_tracked_secrets=args.allow_git_tracked_secrets, backups=backups,
            warnings=warnings, dry_run=args.dry_run, redact_secrets=args.redact_secrets,
        ))

    unresolved = [a for a in actions if a["outcome"] in ("conflict", "deferred")]
    return {
        "ok": True, "command": "sync-skills", "version": SCHEMA_VERSION, "dry_run": args.dry_run,
        "redact_secrets": args.redact_secrets, "totals": _build_action_totals(actions),
        "actions": actions, "conflicts": [a for a in actions if a["outcome"] == "conflict"],
        "deferred": [a for a in actions if a["outcome"] == "deferred"], "excluded": excluded,
        "backups": [str(p) for p in backups.backed_up.values()], "warnings": warnings,
    }, (3 if (args.strict_conflicts and unresolved) else 0)


def cmd_copy_files(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    """Generic out-of-band full-copy primitive (never symlinks) for any file or directory."""
    ws, home = Path(args.workspace).expanduser().resolve(), Path(args.home).expanduser().resolve()
    src_raw = Path(args.src).expanduser()
    if src_raw.is_symlink() and not src_raw.exists():
        raise SafetyRefusalError("broken_symlink", f"Source is a broken symlink: {src_raw}")
    if not src_raw.exists():
        raise SafetyRefusalError("missing_src", f"Source path does not exist: {src_raw}")
    src = src_raw.resolve()
    dst = Path(args.dst).expanduser().resolve(strict=False)
    if dst == Path(dst.anchor):
        raise SafetyRefusalError("invalid_destination", "Destination cannot be filesystem root.")

    src_auth = ws if src.is_relative_to(ws) else (home if src.is_relative_to(home) else (src.parent if src.is_file() else src))
    validate_contained(src, src_auth, "copy_files_src")

    backups = BackupManager(Path(args.backup_dir) if args.backup_dir else None, home=home, workspace=ws, dry_run=args.dry_run)
    warnings: list[dict[str, Any]] = []
    excluded: list[dict[str, str]] = []
    actions: list[dict[str, Any]] = []

    def _copy_one(src_file: Path, dst_file: Path, dst_auth: Path, item_name: str) -> dict[str, Any]:
        validate_contained(dst_file, dst_auth, f"copy_files_dst:{item_name}")
        if src_file.resolve(strict=False) == dst_file.resolve(strict=False):
            return act("files", item_name, "noop", dst_file)
        raw = src_file.read_bytes()
        has_sec = _resource_contains_secrets(raw)
        data = _redact_resource(raw) if args.redact_secrets and has_sec else raw
        exe = os.name != "nt" and bool(src_file.stat().st_mode & stat.S_IXUSR)
        if dst_file.exists():
            if dst_file.is_dir():
                return act("files", item_name, "conflict", dst_file, reason="destination_is_directory")
            if dst_file.read_bytes() == data:
                if os.name == "nt" and has_sec and not args.dry_run:
                    _require_private_windows_path(dst_file)
                return act("files", item_name, "noop", dst_file)
            return act("files", item_name, "conflict", dst_file, reason="existing_target_file_differs")
        write_managed_file(
            dst_file, data, has_secrets=has_sec, executable=exe,
            allow_git_tracked_secrets=args.allow_git_tracked_secrets,
            auth_root=dst_auth, backups=backups, warnings=warnings, dry_run=args.dry_run,
        )
        return act("files", item_name, "migrated", dst_file)

    if src.is_file():
        dst_file = (dst / src.name) if (dst.exists() and dst.is_dir()) else dst
        dst_auth = ws if dst_file.is_relative_to(ws) else (home if dst_file.is_relative_to(home) else dst_file.parent)
        actions.append(_copy_one(src, dst_file, dst_auth, src.name))
    elif src.is_dir():
        dst_auth = ws if dst.is_relative_to(ws) else (home if dst.is_relative_to(home) else dst)
        validate_contained(dst, dst_auth, "copy_files_dst_dir")
        for p in sorted(src.rglob("*")):
            if _record_broken_symlink(p, ws, home, excluded):
                continue
            validate_contained(p, src_auth, f"copy_files_src:{p.name}")
            if not p.is_file():
                continue
            if is_excluded_asset(p, src):
                excluded.append({"path": logical_path_str(p, ws, home), "reason": "excluded_history_or_db_file"})
                continue
            rel = p.relative_to(src)
            actions.append(_copy_one(p, dst / rel, dst_auth, rel.as_posix()))

    bad = [a for a in actions if a["outcome"] in ("conflict", "deferred")]
    return {
        "ok": True, "command": "copy-files", "version": SCHEMA_VERSION, "dry_run": args.dry_run,
        "redact_secrets": args.redact_secrets, "totals": _build_action_totals(actions),
        "actions": actions, "conflicts": [a for a in actions if a["outcome"] == "conflict"],
        "excluded": excluded, "backups": [str(p) for p in backups.backed_up.values()], "warnings": warnings,
    }, (3 if (args.strict_conflicts and bad) else 0)


EPILOG_COMMON = """Exit codes:
  0  Success (isolated conflicts or agent_handoff items are reported in stdout JSON).
  2  Invalid CLI usage or safety refusal (symlink escape, existing output path,
     unsafe backup path, or Git-tracked secret target refusal).
  3  Unresolved conflicts, agent_handoff, or deferred items when --strict-conflicts is passed.
"""


def build_parser() -> argparse.ArgumentParser:
    fmt_cls = argparse.RawDescriptionHelpFormatter
    p = argparse.ArgumentParser(
        prog="migrate_context.py", description=__doc__, formatter_class=fmt_cls,
        epilog=(
            "Examples:\n"
            "  python3 scripts/migrate_context.py inspect --workspace . --scope all\n"
            "  python3 scripts/migrate_context.py migrate --source cursor --target claude-code --workspace .\n"
            "  python3 scripts/migrate_context.py migrate --source cursor --target codex --redact-secrets --dry-run\n"
            "  python3 scripts/migrate_context.py export-device --output ~/context-transfer --profiles all\n"
            "  python3 scripts/migrate_context.py import-device --input ~/context-transfer --target same\n"
            "  python3 scripts/migrate_context.py sync-skills --src-profile claude --dst-dir ~/.trae-cn/skills\n"
            "  python3 scripts/migrate_context.py patch-mcp --src-file ~/.junie/mcp/mcp.json --src-key-path mcpServers --dst-file .vscode/mcp.json --dst-key-path servers\n"
            "  python3 scripts/migrate_context.py copy-files --src .forge/commands --dst .qoder/commands\n\n"
            + EPILOG_COMMON
        ),
    )
    sub = p.add_subparsers(dest="subcommand", required=True)


    pi = sub.add_parser("inspect", help="Bounded discovery of profiles, context objects, secret key fingerprints, and exclusions.", epilog="Example:\n  python3 scripts/migrate_context.py inspect --workspace . --profiles antigravity,claude-code,codex --summary\n\n" + EPILOG_COMMON, formatter_class=fmt_cls)
    pi.add_argument("--workspace", default=".", help="Workspace project directory (default: .).")
    pi.add_argument("--home", default=str(Path.home()), help="User home directory (default: ~).")
    pi.add_argument("--profiles", default="all", help="Comma-separated profile names or 'all' (run inspect --list-profiles to view all 40).")
    pi.add_argument("--scope", choices=("project", "user", "all"), default="all", help="Scope filter.")
    pi.add_argument("--categories", default="all", help="Comma-separated categories or 'all'.")
    pi.add_argument("--summary", action="store_true", help="Return compact category counts and secret key names instead of every item.")
    pi.add_argument("--list-profiles", action="store_true", help="Return all supported canonical profile IDs and aliases as JSON without scanning.")
    pi.set_defaults(func=cmd_inspect)

    pm = sub.add_parser("migrate", help="Migrate context (and secrets out-of-band in 0600 mode by default) between profiles.", epilog="Example:\n  python3 scripts/migrate_context.py migrate --source cursor --target claude-code --scope project\n\n" + EPILOG_COMMON, formatter_class=fmt_cls)
    pm.add_argument("--source", required=True, help="Source profile name or 'all'.")
    pm.add_argument("--target", required=True, help="Comma-separated target profile name(s).")
    pm.add_argument("--workspace", default=".", help="Workspace project directory.")
    pm.add_argument("--home", default=str(Path.home()), help="User home directory.")
    pm.add_argument("--scope", choices=("project", "user", "all"), default="all", help="Scope to migrate.")
    pm.add_argument("--categories", default="all", help="Comma-separated categories or 'all'.")
    pm.add_argument("--redact-secrets", action="store_true", help="Replace secrets with env placeholders instead of copying out-of-band.")
    pm.add_argument("--activate-hooks", action="store_true", help="Activate compatible hooks instead of returning agent_handoff.")
    pm.add_argument("--allow-broaden-scope", action="store_true", help="Merge glob rules into root instructions when target lacks file-glob rules.")
    pm.add_argument("--allow-git-tracked-secrets", action="store_true", help="Allow writing literal secrets into Git-tracked files.")
    pm.add_argument("--strict-conflicts", action="store_true", help="Exit with code 3 when conflicts, deferred, or agent_handoff items remain.")
    pm.add_argument("--backup-dir", default=None, help="Opt-in private 0700 backup directory before overwriting existing files (none created by default).")
    pm.add_argument("--dry-run", action="store_true", help="Preview actions with zero filesystem writes.")
    pm.set_defaults(func=cmd_migrate)

    pe = sub.add_parser("export-device", help="Prepare a 0700/0600 plain-folder device-transfer bundle plus redacted MIGRATION.md.", epilog="Example:\n  python3 scripts/migrate_context.py export-device --profiles antigravity,claude-code,codex\n\n" + EPILOG_COMMON, formatter_class=fmt_cls)
    pe.add_argument("--output", default=None, help="New output folder path (default: ~/context-transfer-<UTC>; refuses overwrite).")
    pe.add_argument("--workspace", default=".", help="Workspace project directory.")
    pe.add_argument("--home", default=str(Path.home()), help="User home directory.")
    pe.add_argument("--profiles", default="all", help="Comma-separated profile names or 'all'.")
    pe.add_argument("--scope", choices=("project", "user", "all"), default="all", help="Scope to export.")
    pe.add_argument("--categories", default="all", help="Comma-separated categories or 'all'.")
    pe.add_argument("--redact-secrets", action="store_true", help="Redact secrets into env placeholders inside the bundle.")
    pe.add_argument("--dry-run", action="store_true", help="Preview bundle as JSON with zero filesystem writes.")
    pe.set_defaults(func=cmd_export_device)

    pimp = sub.add_parser("import-device", help="Verify SHA-256 checksums and restore or cross-migrate a device-transfer folder.", epilog="Example:\n  python3 scripts/migrate_context.py import-device --input ~/context-transfer --target same\n\n" + EPILOG_COMMON, formatter_class=fmt_cls)
    pimp.add_argument("--input", required=True, help="Transfer folder created by export-device.")
    pimp.add_argument("--target", default="same", help="'same' (default) or comma-separated target profile(s).")
    pimp.add_argument("--profiles", default="all", help="Comma-separated source profiles from the bundle to restore, or 'all'.")
    pimp.add_argument("--workspace", default=".", help="Destination workspace directory.")
    pimp.add_argument("--home", default=str(Path.home()), help="Destination home directory.")
    pimp.add_argument("--scope", choices=("project", "user", "all"), default="all", help="Scope filter.")
    pimp.add_argument("--redact-secrets", action="store_true", help="Redact secrets during import.")
    pimp.add_argument("--activate-hooks", action="store_true", help="Activate compatible hooks instead of returning agent_handoff.")
    pimp.add_argument("--allow-broaden-scope", action="store_true", help="Allow broadening glob rules on cross-product import.")
    pimp.add_argument("--allow-git-tracked-secrets", action="store_true", help="Allow writing literal secrets into Git-tracked files.")
    pimp.add_argument("--strict-conflicts", action="store_true", help="Exit with code 3 when conflicts or agent_handoff items remain.")
    pimp.add_argument("--backup-dir", default=None, help="Opt-in private 0700 backup directory (none created by default).")
    pimp.add_argument("--dry-run", action="store_true", help="Preview restore actions with zero writes.")
    pimp.set_defaults(func=cmd_import_device)

    pp = sub.add_parser("patch-mcp", help="Composable out-of-band MCP server + secret patcher for any JSON/JSONC/TOML client.", epilog="Example:\n  python3 scripts/migrate_context.py patch-mcp --src-file ~/.bob/settings/mcp.json --src-key-path mcpServers --dst-file .codex/config.toml --dst-key-path mcp_servers\n\n" + EPILOG_COMMON, formatter_class=fmt_cls)
    pp.add_argument("--src-file", required=True, help="Source MCP config file.")
    pp.add_argument("--src-key-path", default="mcpServers", help="Dotpath or '/json/pointer' to source MCP map.")
    pp.add_argument("--dst-file", required=True, help="Destination MCP config file.")
    pp.add_argument("--dst-key-path", help="Dotpath or '/json/pointer' to destination MCP map.")
    pp.add_argument("--src-format", choices=("auto", "json", "jsonc", "toml"), default="auto", help="Source format.")
    pp.add_argument("--dst-format", choices=("auto", "json", "toml"), default="auto", help="Destination format.")
    pp.add_argument("--servers", default=None, help="Optional comma-separated server names.")
    pp.add_argument("--workspace", default=".", help="Workspace directory for Git-tracked check.")
    pp.add_argument("--home", default=str(Path.home()), help="User home directory for backups.")
    pp.add_argument("--redact-secrets", action="store_true", help="Replace secrets with env placeholders.")
    pp.add_argument("--allow-git-tracked-secrets", action="store_true", help="Allow writing literal secrets into Git-tracked files.")
    pp.add_argument("--strict-conflicts", action="store_true", help="Exit with code 3 on server conflicts.")
    pp.add_argument("--backup-dir", default=None, help="Private 0700 backup directory.")
    pp.add_argument("--dry-run", action="store_true", help="Preview patch actions with zero writes.")
    pp.set_defaults(func=cmd_patch_mcp)

    ps = sub.add_parser("sync-skills", help="Composable SKILL.md folder copier from any profile or directory to any tool's skills dir.", epilog="Example:\n  python3 scripts/migrate_context.py sync-skills --src-profile claude-code --dst-dir ~/.trae-cn/skills\n\n" + EPILOG_COMMON, formatter_class=fmt_cls)
    ps.add_argument("--src-dir", default=None, help="Source directory containing <skill>/SKILL.md folders.")
    ps.add_argument("--src-profile", default=None, help="Alternative: discover skills from a built-in profile (e.g. claude-code, antigravity, codex, trae-cn).")
    ps.add_argument("--scope", choices=("project", "user", "all"), default="user", help="Scope filter when --src-profile is used (default: user).")
    ps.add_argument("--dst-dir", required=True, help="Destination skills directory for any cataloged tool.")
    ps.add_argument("--skills", default=None, help="Optional comma-separated skill names to sync.")
    ps.add_argument("--synthesize-frontmatter", action="store_true", help="Synthesize name/description frontmatter when missing in SKILL.md.")
    ps.add_argument("--workspace", default=".", help="Workspace project directory (default: .).")
    ps.add_argument("--home", default=str(Path.home()), help="User home directory (default: ~).")
    ps.add_argument("--redact-secrets", action="store_true", help="Replace secret values inside skill assets with env placeholders.")
    ps.add_argument("--allow-git-tracked-secrets", action="store_true", help="Allow writing literal secrets into Git-tracked files.")
    ps.add_argument("--strict-conflicts", action="store_true", help="Exit with code 3 when conflicts or deferred skills remain.")
    ps.add_argument("--backup-dir", default=None, help="Private 0700 backup directory.")
    ps.add_argument("--dry-run", action="store_true", help="Preview skill sync actions with zero writes.")
    ps.set_defaults(func=cmd_sync_skills)

    pc = sub.add_parser("copy-files", help="Generic out-of-band full-copy primitive (never symlinks) for any file or directory.", epilog="Example:\n  python3 scripts/migrate_context.py copy-files --src .forge/commands --dst .qoder/commands\n\n" + EPILOG_COMMON, formatter_class=fmt_cls)
    pc.add_argument("--src", required=True, help="Source file or directory to full-copy.")
    pc.add_argument("--dst", required=True, help="Destination file or directory.")
    pc.add_argument("--workspace", default=".", help="Workspace project directory (default: .).")
    pc.add_argument("--home", default=str(Path.home()), help="User home directory (default: ~).")
    pc.add_argument("--redact-secrets", action="store_true", help="Replace credential literals with env placeholders before writing.")
    pc.add_argument("--allow-git-tracked-secrets", action="store_true", help="Allow writing literal secrets into Git-tracked files.")
    pc.add_argument("--strict-conflicts", action="store_true", help="Exit with code 3 when conflicts remain.")
    pc.add_argument("--backup-dir", default=None, help="Private 0700 backup directory.")
    pc.add_argument("--dry-run", action="store_true", help="Preview copy actions with zero writes.")
    pc.set_defaults(func=cmd_copy_files)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        payload, code = args.func(args)
    except SafetyRefusalError as exc:
        warn_err(f"ERROR [{exc.code}]: {exc}")
        print(json.dumps({"ok": False, "error": exc.code, "message": str(exc), "details": exc.details}, indent=2, ensure_ascii=False))
        return 2
    except (json.JSONDecodeError, tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        loc = f" (line {getattr(exc, 'lineno', '?')}, col {getattr(exc, 'colno', '?')})" if hasattr(exc, "lineno") else ""
        warn_err(f"PARSE ERROR: {exc.__class__.__name__}{loc}")
        print(json.dumps({"ok": False, "error": "parse_error", "message": f"Configuration syntax error{loc}; inspect structure without printing secret values."}, indent=2))
        return 2
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
