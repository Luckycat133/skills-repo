#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Migrate AI coding context and secrets without exposing values in reports or logs."""
from __future__ import annotations

import argparse
from datetime import date, time
from functools import partial
import contextlib
import hashlib
import tempfile
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from typing import Any, Iterable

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
import tomllib  # noqa: E402

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from mc_fs_safety import (  # noqa: E402, F401

    AUTOLOAD_PARTS,
    SafetyRefusalError,
    _GIT_WORKTREE_ROOT_CACHE,
    _find_git_worktree_root,
    _lexical_abs,
    _resolve_cli_endpoint,
    _windows_user_sid,
    git_path_status,
    is_inside_autoload_dir,
    sha256_bytes,
    sha256_prefix,
    slugify,

)  # noqa: E402, F401


def apply_private_mode(path: Path, mode: int) -> None:
    if os.name == "nt":
        _require_private_windows_path(path)
    else:
        os.chmod(path, mode)


def _ensure_private_if_needed(path: Path, *, has_secrets: bool, executable: bool = False, dry_run: bool = False) -> None:
    if not dry_run and has_secrets and path.exists():
        apply_private_mode(path, 0o700 if executable else 0o600)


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
        if self.root is None or not target.exists() or target.is_dir():
            return None
        resolved = target.resolve(strict=False)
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
        if bpath.resolve(strict=False) == resolved:
            raise SafetyRefusalError(
                "backup_target_collision",
                "Rollback backup would point to the destination itself. Choose a different --backup-dir.",
                {"path": str(bpath)},
            )
        conflict = "An earlier rollback backup already exists. Choose a new --backup-dir."
        if bpath.exists():
            raise SafetyRefusalError("backup_already_exists", conflict, {"path": str(bpath)})
        if not self.dry_run:
            ensure_dir(self.root, private=True, dry_run=False)
            try:
                atomic_write_bytes(bpath, target.read_bytes(), mode=0o600, private_parent=True, dry_run=False, no_replace=True)
            except FileExistsError as exc:
                raise SafetyRefusalError("backup_already_exists", conflict, {"path": str(bpath)}) from exc
        self.backed_up[resolved] = bpath
        return str(bpath)
from mc_parsers import (  # noqa: E402, F401

    ARG_SECRET_FLAG_RE,
    ARG_SECRET_RE,
    BEARER_ENV_RE,
    BEARER_LITERAL_RE,
    BENIGN_ENV_KEYS,
    D,
    ENV_PLACEHOLDER_RE,
    GRANT_KEYS,
    HEADER_LITERAL_RE,
    HEADER_SECRET_KEYS,
    INLINE_SECRET_RE,
    INPUT_PLACEHOLDER_RE,
    NormalizedMcp,
    PY_ENV_LOOKUP_RE,
    SECRET_VALUE_RE,
    SECTION_RE,
    SENSITIVE_KEY_RE,
    URL_QUERY_SECRET_RE,
    URL_USERINFO_RE,
    UnrepresentableMcpServer,
    _consume_json_string,
    _double_newline_sep,
    _env_var_token,
    _find_unescaped_quote,
    _format_env_ref,
    _is_env_or_input_placeholder,
    _is_placeholder_arg_value,
    _load_json_dict,
    _looks_like_placeholder,
    _normalize_placeholder_ref,
    _serialize_opencode_mcp_entry,
    _serialize_zed_mcp_entry,
    _str_dict,
    get_nested_dict,
    inspect_args_secrets,
    inspect_url_secrets,
    is_project_dotenv,
    is_secret_kv,
    load_jsonc,
    merge_markdown_section,
    normalize_mcp_entry,
    parse_dotenv_secrets,
    parse_frontmatter,
    parse_scalar_yaml,
    render_codex_toml_server_block,
    render_frontmatter,
    serialize_mcp_for_json_style,
    set_nested_dict,
    split_globs,
    split_key_path,
    strip_jsonc,
    strip_yaml_comment,
    toml_key,
    toml_str,
    vscode_env,
    yaml_quote,

)  # noqa: E402, F401
from mc_discovery import (  # noqa: E402, F401

    CANONICAL_PROFILES,
    DiscoveredDocItem,
    DiscoveredEnvFile,
    DiscoveredRule,
    DiscoveredSkill,
    EXCLUDED_DIR_NAMES,
    EXCLUDED_FILE_NAMES,
    EXCLUDED_SUFFIXES,
    PROFILE_ALIASES,
    ProfileInventory,
    ProfilePaths,
    _PRODUCT_ROOT_ENV_VARS,
    _STATIC_PROFILE_SPECS,
    _ZED_PROJECT_INSTRUCTIONS,
    _make_profile_paths,
    _resolve_env_override_path,
    _subpath,
    _trae_excluded_user_paths,
    _trae_user_mcp_path,
    configured_product_roots,
    get_profile_paths,
    resolve_profile,
    rule_deferral,

)  # noqa: E402, F401

SCHEMA_VERSION = "0.13.0"

ALL_CATEGORIES = (
    "instructions", "skills", "mcp", "commands", "agents", "hooks", "workflows",
    "plugins", "settings", "scripts", "manifests", "sidecars", "env_secrets", "memory",
)

COMMAND_ENFORCEABLE_KEYS = frozenset({"allowed-tools"})
_VSCODE_DOC_SUFFIXES: dict[str, str] = {"commands": ".prompt.md", "agents": ".agent.md"}

def is_excluded_asset(p: Path, root: Path) -> bool:
    try:
        rel = p.relative_to(root)
    except ValueError:
        rel = p
    return any(part in EXCLUDED_DIR_NAMES for part in rel.parts[:-1]) or p.name in EXCLUDED_FILE_NAMES or p.name.endswith(EXCLUDED_SUFFIXES)

def warn_err(msg: str) -> None:
    print(f"[migrate_context] {msg}", file=sys.stderr)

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
    return act(
        cat, item_id, "agent_handoff", source_profile=src_profile, target_profile=dst_profile,
        reason=reason, guidance=guidance,
        source_path=str(src_path) if src_path is not None else None,
        intended_target=str(intended_target) if intended_target is not None else None,
        has_secrets=True if has_secrets else None,
    )

def parse_categories(raw: str) -> set[str]:
    if not raw or raw.strip().lower() == "all":
        return set(ALL_CATEGORIES)
    alias_map = {"rules": "instructions", "env": "env_secrets", "secrets": "env_secrets", "config": "settings"}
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

def _require_private_windows_path(path: Path) -> None:
    """Accept only an owner, SYSTEM and administrators DACL. Never rewrite shared ACLs."""
    import ctypes

    descriptor = ctypes.c_void_p()
    sddl = ctypes.c_wchar_p()
    security = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    info = 0x1 | 0x4
    try:
        error = security.GetNamedSecurityInfoW(str(path), 1, info, None, None, None, None, ctypes.byref(descriptor))
        if error:
            raise ctypes.WinError(error)
        if not security.ConvertSecurityDescriptorToStringSecurityDescriptorW(descriptor, 1, info, ctypes.byref(sddl), None):
            raise ctypes.WinError(ctypes.get_last_error())
        user = _windows_user_sid()
        owner, separator, dacl = (sddl.value or "").removeprefix("O:").partition("D:")
        approved = {user, "SY", "BA"}
        entries = re.fullmatch(r"[A-Z]*((?:\([^()]+\))+)", dacl)
        if separator and owner in approved and entries:
            for ace in re.findall(r"\(([^()]+)\)", entries[1]):
                kind, *fields = ace.split(";")
                if len(fields) != 5 or kind not in {"A", "D"} or (kind == "A" and fields[-1] not in approved | {"OW"}):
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

@contextlib.contextmanager
def _locked_target_file(dst_path: Path, *, dry_run: bool = False):
    """Serialize read-modify-write config merges across processes via OS file locks."""
    if dry_run:
        yield
        return
    key = hashlib.sha256(str(dst_path.resolve()).encode("utf-8")).hexdigest()[:16]
    lock_path = Path(tempfile.gettempdir()) / f"agent-skills-setup-{key}.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as lock_stream:
        if os.name == "nt":
            import msvcrt
            lock_stream.seek(0)
            msvcrt.locking(lock_stream.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                lock_stream.seek(0)
                msvcrt.locking(lock_stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock_stream.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_stream.fileno(), fcntl.LOCK_UN)

def atomic_write_bytes(
    dst: Path, data: bytes, *, mode: int = 0o644, private_parent: bool = False,
    dry_run: bool = False, no_replace: bool = False,
) -> None:
    if dry_run:
        return
    ensure_dir(dst.parent, private=private_parent, dry_run=False)
    if dst.is_symlink():
        raise SafetyRefusalError("symlink_escape", f"Refusing to write through symlink destination: {dst}")
    tmp = dst.parent / f".{dst.name}.tmp-{os.getpid()}-{os.urandom(4).hex()}"
    o_nofollow = getattr(os, "O_NOFOLLOW", 0)
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | o_nofollow | getattr(os, "O_BINARY", 0)
    fd = os.open(str(tmp), flags, mode)
    try:
        try:
            if os.name == "nt" and mode & 0o077 == 0:
                _require_private_windows_path(tmp)
            if os.name != "nt" and hasattr(os, "fchmod"):
                os.fchmod(fd, mode)
            remaining = memoryview(data)
            while remaining:
                written = os.write(fd, remaining)
                if written <= 0:
                    raise OSError("atomic write made no progress")
                remaining = remaining[written:]
            os.fsync(fd)
        finally:
            os.close(fd)
        if os.name != "nt" and not hasattr(os, "fchmod"):
            os.chmod(tmp, mode)
        if dst.is_symlink():
            raise SafetyRefusalError("symlink_escape", f"Refusing to replace symlink destination: {dst}")
        if no_replace:
            # Publish the complete private backup without replacing a concurrent winner.
            os.link(tmp, dst)
        else:
            os.replace(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)

# --- JSONC, Frontmatter, Markdown Section Merge, Secret Inspection ---

# --- Normalized MCP & Surgical Readers/Writers ---

# --- Declarative Profile Layout & Bounded Discovery ---

def logical_path_str(path: Path, workspace: Path, home: Path) -> str:
    r, w, h = path.resolve(strict=False), workspace.resolve(strict=False), home.resolve(strict=False)
    for root, label in ((w, "$WORKSPACE"), (h, "$HOME")):
        if r.is_relative_to(root):
            rel = r.relative_to(root).as_posix()
            return f"{label}/{rel}" if rel != "." else label
    return path.name

def _append_excluded(out: list[dict[str, str]], path: Path, workspace: Path, home: Path, reason: str) -> None:
    lp = logical_path_str(path, workspace, home)
    if not any(x.get("path") == lp and x.get("reason") == reason for x in out):
        out.append({"path": lp, "reason": reason})

def _record_existing_exclusions(pairs: Iterable[tuple[Path, str]], workspace: Path, home: Path, out: list[dict[str, str]]) -> None:
    for ex_p, ex_r in pairs:
        if ex_p.exists():
            _append_excluded(out, ex_p, workspace, home, ex_r)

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

_ROOT_INSTRUCTION_NAMES = frozenset({
    "AGENTS.md", "AGENTS.override.md", "CLAUDE.md", "CLAUDE.local.md", "GEMINI.md",
    "QWEN.md", "CODEBUDDY.md", "guidelines.md", "copilot-instructions.md",
    ".cursorrules", ".windsurfrules", ".augment-guidelines", "global_rules.md",
    "user_rules.md", "user_rules", ".goosehints", "WARP.md", "CONVENTIONS.md",
    "CRUSH.md", "CODELY.md",
})

def parse_rule_files(path: Path, scope: str, profile: str, *, native_rule: bool = False) -> list[DiscoveredRule]:
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return []
    bname = next((path.name[:-len(s)] for s in (".instructions.md", ".mdc", ".md") if path.name.endswith(s) and len(path.name) > len(s)), path.name)
    slug = slugify(bname)
    is_override = path.name == "AGENTS.override.md"
    claude_rule = profile == "claude-code" and native_rule
    if not claude_rule and (
        path.name in _ROOT_INSTRUCTION_NAMES
        or (profile == "zed" and path.name in {".rules", "AGENT.md"})
        or (path.name == ".clinerules" and path.is_file())
    ):
        base_id = slugify(f"{scope}-{path.name}")
        sections, outside_parts, end = [], [], 0
        for match in SECTION_RE.finditer(text):
            outside_parts.append(text[end:match.start()])
            sections.append(DiscoveredRule(match.group(1), scope, "always_on", match.group(3).strip() + "\n", source_path=path, source_profile=profile, is_override=is_override))
            end = match.end()
        if not sections:
            return [DiscoveredRule(base_id, scope, "always_on", text, source_path=path, source_profile=profile, is_override=is_override)]
        outside_parts.append(text[end:])
        if outside := "".join(outside_parts).strip():
            sections.insert(0, DiscoveredRule(base_id, scope, "always_on", outside + "\n", source_path=path, source_profile=profile, is_override=is_override))
        return sections

    meta, body = parse_frontmatter(text)
    if not meta and not text.removeprefix("\ufeff").startswith("---"):
        return [DiscoveredRule(slug, scope, "always_on", text, source_path=path, source_profile=profile)]
    eff_body = body if body.strip() else text
    def mk(kind: str, globs: list[str] | None = None, desc: str = "") -> list[DiscoveredRule]:
        return [DiscoveredRule(slug, scope, kind, eff_body, globs=globs or [], description=desc, source_path=path, source_profile=profile)]

    if claude_rule:
        globs = split_globs(meta.get("paths"))
        return mk("glob_scoped" if globs else "always_on", globs)
    if profile == "kiro" and native_rule:
        inc = str(meta.get("inclusion") or "").strip().lower()
        fpat = split_globs(meta.get("fileMatchPattern"))
        kdesc = str(meta.get("description") or "").strip()
        if inc == "filematch" and fpat:
            return mk("glob_scoped", fpat, kdesc)
        if inc in ("auto", "manual", "always"):
            return mk({"auto": "model_selected", "manual": "manual", "always": "always_on"}[inc], desc=kdesc)
    trigger = str(meta.get("trigger", "")).lower()
    always = meta.get("alwaysApply") is True or trigger == "always_on"
    globs = split_globs(meta.get("globs") or meta.get("glob") or meta.get("paths") or meta.get("applyTo"))
    desc = str(meta.get("description") or "").strip()
    if profile == "antigravity" and native_rule and trigger in ("always_on", "glob", "model_decision", "manual"):
        kind = "always_on" if trigger == "always_on" else (("glob_scoped" if globs else "manual") if trigger == "glob" else ("model_selected" if trigger == "model_decision" else "manual"))
        return mk(kind, globs, desc)
    kind = (
        "always_on" if always else
        "glob_scoped" if globs else
        "manual" if trigger == "manual" else
        "model_selected" if (desc or trigger == "model_decision") else
        "manual" if path.suffix == ".mdc" else "always_on"
    )
    return mk(kind, globs, desc)

def _record_broken_symlink(p: Path, workspace: Path, home: Path, excluded: list[dict[str, str]]) -> bool:
    if p.is_symlink() and not p.exists():
        lp = logical_path_str(p, workspace, home)
        if not any(x.get("path") == lp for x in excluded):
            excluded.append({"path": lp, "reason": "broken_symlink"})
        return True
    return False

def _probe_contained_path(
    path: Path | None, auth_root: Path, label: str, *, workspace: Path, home: Path, excluded: list[dict[str, str]],
) -> Path | None:
    if path is None or not (path.exists() or path.is_symlink()) or _record_broken_symlink(path, workspace, home, excluded):
        return None
    validate_contained(path, auth_root, label)
    return path

def _iter_contained_files(
    base_dir: Path, auth_root: Path, label_prefix: str, *, workspace: Path, home: Path,
    excluded: list[dict[str, str]], record_excluded_assets: bool = False,
) -> Iterable[Path]:
    for f in sorted(base_dir.rglob("*")):
        if _record_broken_symlink(f, workspace, home, excluded):
            continue
        validate_contained(f, auth_root, f"{label_prefix}:{f.name}")
        if not f.is_file():
            continue
        if is_excluded_asset(f, base_dir):
            if record_excluded_assets:
                _append_excluded(excluded, f, workspace, home, "excluded_history_or_db_file")
            continue
        yield f

def _iter_skill_files(skill_dir: Path, auth_root: Path, skill_name: str | None = None) -> Iterable[tuple[Path, Path, bool]]:
    label = f"skill:{skill_name or skill_dir.name}"
    for p in sorted(skill_dir.rglob("*")):
        if p.is_symlink() and not p.exists():
            continue
        validate_contained(p, auth_root, label)
        if p.is_file() and not is_excluded_asset(p, skill_dir):
            rel = p.relative_to(skill_dir)
            is_exec = bool(p.stat().st_mode & stat.S_IXUSR) or ("scripts" in rel.parts and p.suffix in (".py", ".sh"))
            yield p, rel, is_exec

def compute_skill_digest(skill_dir: Path, auth_root: Path) -> str:
    h = hashlib.sha256()
    for p, rel, _ in _iter_skill_files(skill_dir, auth_root):
        h.update(rel.as_posix().encode("utf-8") + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()

def _discover_skills_in_dir(
    sroot: Path, auth_root: Path, *, scope: str, profile: str, skip_hidden: bool,
    workspace: Path, home: Path, excluded: list[dict[str, str]],
    seen: set[tuple[str, str]] | None = None, dir_label: str = "skills_dir",
) -> list[DiscoveredSkill]:
    probed = _probe_contained_path(sroot, auth_root, dir_label, workspace=workspace, home=home, excluded=excluded)
    if probed is None or not probed.is_dir():
        return []
    found: list[DiscoveredSkill] = []
    for entry in sorted(probed.iterdir()):
        if _probe_contained_path(entry, auth_root, f"skill:{entry.name}", workspace=workspace, home=home, excluded=excluded) is None:
            continue
        if (skip_hidden and entry.name.startswith(".")) or entry.name == "agent-skills-setup":
            continue
        smd = entry / "SKILL.md"
        if _record_broken_symlink(smd, workspace, home, excluded) or not entry.is_dir() or not (smd.exists() or smd.is_symlink()):
            continue
        validate_contained(smd, auth_root, f"skill_md:{entry.name}")
        if seen is not None:
            if (scope, entry.name) in seen:
                continue
            seen.add((scope, entry.name))
        meta, body = parse_frontmatter(smd.read_text(encoding="utf-8"))
        found.append(DiscoveredSkill(entry.name, scope, entry, meta, body, compute_skill_digest(entry, auth_root), profile, auth_root=auth_root))
    return found

def read_mcp_file(path: Path, key_path: str, style: str, fmt: str = "auto") -> dict[str, NormalizedMcp]:
    if not path.exists() or not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return {}
    afmt = ("toml" if path.suffix.lower() == ".toml" else "jsonc") if fmt == "auto" else fmt
    if afmt == "toml":
        raw_s = get_nested_dict(tomllib.loads(text), split_key_path(key_path or "mcp_servers"))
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
ANTIGRAVITY_STRIP_CLI_SETTINGS = frozenset({"toolPermission", "agentMode", "enableTerminalSandbox", "allowNonWorkspaceAccess"})
CODEX_STRIP_SETTINGS_KEYS = frozenset({"approval_policy", "approvals_reviewer", "sandbox_mode", "projects", "notify", "mcp_servers"})

def claude_project_slug(path: Path) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", str(path.resolve()))

def _strip_settings_keys(
    mapping: dict[str, Any], strip_keys: frozenset[str], *, src_path: Path,
    workspace: Path, home: Path, excluded: list[dict[str, str]], record_stripped: bool = True,
) -> dict[str, Any]:
    if record_stripped and (stripped := [k for k in mapping if k in strip_keys]):
        _append_excluded(excluded, src_path, workspace, home, f"stripped_non_portable_settings:{','.join(sorted(stripped))}")
    return {k: v for k, v in mapping.items() if k not in strip_keys}

def _strip_secret_keys_from_dict(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _strip_secret_keys_from_dict(v) for k, v in obj.items() if not SENSITIVE_KEY_RE.search(str(k))}
    return [_strip_secret_keys_from_dict(v) for v in obj] if isinstance(obj, list) else obj

def _toml_inline_value(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        return repr(val)
    if isinstance(val, (date, time)):
        # tomllib returns datetime (a date subclass), date, or time for native
        # temporal literals. Quoting them would silently change their TOML type.
        return val.isoformat()
    if isinstance(val, str):
        return toml_str(val)
    if isinstance(val, list):
        return "[" + ", ".join(_toml_inline_value(x) for x in val if x is not None) + "]"
    if isinstance(val, dict):
        return "{ " + ", ".join(f"{toml_key(str(k))} = {_toml_inline_value(v)}" for k, v in val.items() if v is not None) + " }"
    return toml_str(str(val))

def render_toml_document(doc: dict[str, Any]) -> str:
    lines: list[str] = []

    def _emit_table(tbl: dict[str, Any], prefix: list[str]) -> None:
        scalars, subtables, arrays_of_tables = [], [], []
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
        lines.extend(f"{toml_key(k)} = {_toml_inline_value(v)}" for k, v in scalars)
        if (prefix and scalars) or (not prefix and scalars and (subtables or arrays_of_tables)):
            lines.append("")
        for k, aot in arrays_of_tables:
            for item in aot:
                lines.append("[[" + ".".join(toml_key(p) for p in [*prefix, k]) + "]]")
                lines.extend(f"{toml_key(str(ik))} = {_toml_inline_value(iv)}" for ik, iv in item.items() if iv is not None and not isinstance(iv, dict))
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
                out[k] = f"${{{_env_var_token(str(k))}}}" if redact else v
            elif isinstance(v, (dict, list)):
                out[k], ns = _scan_and_redact_dict_secrets(v, prefix=sk, redact=redact)
                secrets.extend(ns)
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

def _json_utf8_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")

def _collect_dir_doc_items(
    base_dir: Path, *, category: str, scope: str, profile: str, auth_root: Path,
    workspace: Path, home: Path, inv: ProfileInventory, prefix: str = "", subkind: str = "",
) -> None:
    probed = _probe_contained_path(base_dir, auth_root, f"{category}_dir", workspace=workspace, home=home, excluded=inv.excluded)
    if probed is None or not probed.is_dir():
        return
    for root, dirs, files in os.walk(probed, followlinks=False):
        rpath = Path(root)
        kept_dirs: list[str] = []
        for d in sorted(dirs):
            dp = rpath / d
            if d in EXCLUDED_DIR_NAMES:
                _append_excluded(inv.excluded, dp, workspace, home, "excluded_state_or_history_dir")
            elif _probe_contained_path(dp, auth_root, f"{category}:{d}", workspace=workspace, home=home, excluded=inv.excluded) is not None:
                kept_dirs.append(d)
        dirs[:] = kept_dirs
        for fname in sorted(files):
            fp = _probe_contained_path(rpath / fname, auth_root, f"{category}:{fname}", workspace=workspace, home=home, excluded=inv.excluded)
            if fp is None:
                continue
            if is_excluded_asset(fp, probed):
                _append_excluded(inv.excluded, fp, workspace, home, "excluded_history_or_db_file")
                continue
            rel = fp.relative_to(probed).as_posix()
            is_exec = os.name != "nt" and bool(fp.stat().st_mode & stat.S_IXUSR)
            inv.doc_items.append(DiscoveredDocItem(category, f"{prefix}/{rel}" if prefix else rel, scope, fp, fp.read_bytes(), profile, executable=is_exec, subkind=subkind))

def _discover_antigravity_extras(workspace: Path, home: Path, wp: bool, wu: bool, categories: set[str], inv: ProfileInventory) -> None:
    probe = partial(_probe_contained_path, workspace=workspace, home=home, excluded=inv.excluded)
    if wu:
        _record_existing_exclusions((
            (home / ".gemini/antigravity/conversations", "excluded_state_or_history_dir"),
            (home / ".gemini/antigravity/brain", "excluded_state_or_history_dir"),
            (home / ".gemini/config/.subagent_sessions", "excluded_state_or_history_dir"),
            (home / ".gemini/config/projects", "excluded_state_or_history_dir"),
            (home / ".gemini/jetski-standalone-oauth-token", "excluded_oauth_or_session_state"),
        ), workspace, home, inv.excluded)
        scan_excluded_nearby(home / ".gemini/antigravity", workspace, home, inv.excluded)

    cfg = probe(home / ".gemini/config/config.json", home, "antigravity_config_json") if wu else None
    cfg_doc = load_jsonc(cfg.read_text(encoding="utf-8")) if (cfg is not None and cfg.is_file()) else None

    if "plugins" in categories:
        for psc, pdir, proot in (("project", workspace / ".agents/plugins" if wp else None, workspace), ("user", home / ".gemini/config/plugins" if wu else None, home)):
            if (checked_dir := probe(pdir, proot, "plugins_dir")) is not None and checked_dir.is_dir():
                for entry in sorted(checked_dir.iterdir()):
                    if (checked_entry := probe(entry, proot, f"plugin:{entry.name}")) is not None and checked_entry.is_dir():
                        _collect_dir_doc_items(checked_entry, category="plugins", scope=psc, profile="antigravity", auth_root=proot, workspace=workspace, home=home, inv=inv, prefix=checked_entry.name, subkind="plugin_file")
        if cfg is not None and isinstance(cfg_doc, dict) and isinstance(cfg_doc.get("plugins"), dict) and cfg_doc["plugins"]:
            inv.doc_items.append(DiscoveredDocItem("plugins", "antigravity-plugins-registry.json", "user", cfg, _json_utf8_bytes({"plugins": _strip_secret_keys_from_dict(cfg_doc["plugins"])}), "antigravity", subkind="antigravity_plugins_registry"))

    if "manifests" in categories:
        for msc, mdir, mroot in (("project", workspace / ".agents" if wp else None, workspace), ("user", home / ".gemini/config" if wu else None, home)):
            if mdir is not None and mdir.is_dir():
                for mname in ("skills.json", "rules.json", "agents.json", "plugins.json"):
                    if (mp := probe(mdir / mname, mroot, f"manifest:{mname}")) is not None and mp.is_file():
                        inv.doc_items.append(DiscoveredDocItem("manifests", mname, msc, mp, mp.read_bytes(), "antigravity"))

    for extra_cat in ("scripts", "sidecars"):
        if extra_cat in categories and wu:
            _collect_dir_doc_items(home / ".gemini/config" / extra_cat, category=extra_cat, scope="user", profile="antigravity", auth_root=home, workspace=workspace, home=home, inv=inv)

    if "settings" in categories and wu:
        if cfg is not None and isinstance(cfg_doc, dict) and isinstance(us := cfg_doc.get("userSettings"), dict) and us:
            if kept := _strip_settings_keys(us, ANTIGRAVITY_STRIP_USER_SETTINGS, src_path=cfg, workspace=workspace, home=home, excluded=inv.excluded):
                _, sec_list = _scan_and_redact_dict_secrets(kept, prefix="userSettings", redact=False)
                inv.doc_items.append(DiscoveredDocItem("settings", "config-user-settings.json", "user", cfg, _json_utf8_bytes({"userSettings": kept}), "antigravity", subkind="antigravity_config_settings", secrets=sec_list))
        if (cli_st := probe(home / ".gemini/antigravity-cli/settings.json", home, "antigravity_cli_settings")) is not None and cli_st.is_file():
            if isinstance(sdoc := load_jsonc(cli_st.read_text(encoding="utf-8")), dict) and sdoc:
                if kept := _strip_settings_keys(sdoc, ANTIGRAVITY_STRIP_CLI_SETTINGS, src_path=cli_st, workspace=workspace, home=home, excluded=inv.excluded, record_stripped=False):
                    _, sec_list = _scan_and_redact_dict_secrets(kept, redact=False)
                    inv.doc_items.append(DiscoveredDocItem("settings", "cli-settings.json", "user", cli_st, _json_utf8_bytes(kept), "antigravity", subkind="antigravity_cli_settings", secrets=sec_list))
        if (cli_kb := probe(home / ".gemini/antigravity-cli/keybindings.json", home, "antigravity_cli_keybindings")) is not None and cli_kb.is_file() and cli_kb.read_text(encoding="utf-8").strip():
            inv.doc_items.append(DiscoveredDocItem("settings", "cli-keybindings.json", "user", cli_kb, cli_kb.read_bytes(), "antigravity", subkind="antigravity_cli_keybindings"))

def _discover_claude_extras(pp: ProfilePaths, workspace: Path, home: Path, wp: bool, wu: bool, categories: set[str], inv: ProfileInventory) -> None:
    probe = partial(_probe_contained_path, workspace=workspace, home=home, excluded=inv.excluded)
    cchome = pp.user_product_root or (home / ".claude")
    croot = pp.contained_root(cchome, "user", workspace, home)
    if wu:
        _record_existing_exclusions((
            (cchome / "plugins/cache", "excluded_state_or_history_dir"),
            (cchome / "plugins/store", "excluded_state_or_history_dir"),
            (cchome / "plugins/plugin-directory-cache-v2.json", "excluded_cache_file"),
        ), workspace, home, inv.excluded)

    if "hooks" in categories and wp and (local_st := probe(workspace / ".claude/settings.local.json", workspace, "claude_local_hooks")) is not None and local_st.is_file():
        if isinstance(doc := load_jsonc(local_st.read_text(encoding="utf-8")), dict) and doc.get("hooks"):
            inv.doc_items.append(DiscoveredDocItem("hooks", "claude-hooks.local.json", "project", local_st, _json_utf8_bytes({"hooks": doc["hooks"]}), "claude-code", subkind="claude_local_hooks_json"))

    if "settings" in categories:
        for ssc, spth, sroot in (("project", workspace / ".claude/settings.json" if wp else None, workspace), ("project", workspace / ".claude/settings.local.json" if wp else None, workspace), ("user", cchome / "settings.json" if wu else None, croot)):
            if (checked_st := probe(spth, sroot, f"claude_settings:{spth.name}" if spth else "claude_settings")) is not None and checked_st.is_file():
                if isinstance(sdoc := load_jsonc(checked_st.read_text(encoding="utf-8")), dict) and (kept := _strip_settings_keys(sdoc, CLAUDE_STRIP_SETTINGS_KEYS, src_path=checked_st, workspace=workspace, home=home, excluded=inv.excluded)):
                    _, sec_list = _scan_and_redact_dict_secrets(kept.get("env", {}), prefix="env", redact=False)
                    inv.doc_items.append(DiscoveredDocItem("settings", checked_st.name, ssc, checked_st, _json_utf8_bytes(kept), "claude-code", subkind="claude_settings", secrets=sec_list))

    if "plugins" in categories and wu:
        for fname in ("installed_plugins.json", "known_marketplaces.json"):
            if (plug_p := probe(cchome / "plugins" / fname, croot, f"claude_plugin:{fname}")) is not None and plug_p.is_file():
                inv.doc_items.append(DiscoveredDocItem("plugins", fname, "user", plug_p, plug_p.read_bytes(), "claude-code", subkind="claude_plugin_registry"))

    if "memory" in categories and wp and (mem_dir := probe(cchome / "projects" / claude_project_slug(workspace) / "memory", croot, "claude_project_memory")) is not None and mem_dir.is_dir():
        for f in _iter_contained_files(mem_dir, croot, "claude_memory", workspace=workspace, home=home, excluded=inv.excluded):
            if f.suffix == ".md":
                inv.doc_items.append(DiscoveredDocItem("memory", f.relative_to(mem_dir).as_posix(), "project", f, f.read_bytes(), "claude-code", subkind="claude_project_memory"))

def _discover_codex_extras(pp: ProfilePaths, workspace: Path, home: Path, wp: bool, wu: bool, categories: set[str], inv: ProfileInventory) -> None:
    probe = partial(_probe_contained_path, workspace=workspace, home=home, excluded=inv.excluded)
    chome = pp.user_mcp.parent if pp.user_mcp else (home / ".codex")
    croot = pp.contained_root(chome, "user", workspace, home)
    if wu:
        _record_existing_exclusions((
            (chome / "memories", "excluded_generated_memory"),
            (chome / "memories_v2", "excluded_generated_memory"),
            (chome / "auth.json", "excluded_oauth_or_session_state"),
            (chome / "archived_sessions", "excluded_state_or_history_dir"),
        ), workspace, home, inv.excluded)

    if "scripts" in categories and wu:
        _collect_dir_doc_items(chome / "scripts", category="scripts", scope="user", profile="codex", auth_root=croot, workspace=workspace, home=home, inv=inv)

    if "hooks" in categories:
        for rsc, rdir, rroot in (("project", workspace / ".codex/rules" if wp else None, workspace), ("user", chome / "rules" if wu else None, croot)):
            if (checked_rdir := probe(rdir, rroot, "codex_rules_dir")) is not None and checked_rdir.is_dir():
                for f in _iter_contained_files(checked_rdir, rroot, "codex_rule", workspace=workspace, home=home, excluded=inv.excluded):
                    if f.suffix == ".rules":
                        inv.doc_items.append(DiscoveredDocItem("hooks", f.relative_to(checked_rdir).as_posix(), rsc, f, f.read_bytes(), "codex", subkind="codex_policy_rule"))

    if "settings" in categories:
        for ssc, cpth, sroot in (("project", pp.proj_mcp if wp else None, workspace), ("user", pp.user_mcp if wu else None, croot)):
            if (checked_cfg := probe(cpth, sroot, f"codex_settings:{cpth.name}" if cpth else "codex_settings")) is not None and checked_cfg.is_file() and (text := checked_cfg.read_text(encoding="utf-8")).strip():
                if kept := _strip_settings_keys(tomllib.loads(text), CODEX_STRIP_SETTINGS_KEYS, src_path=checked_cfg, workspace=workspace, home=home, excluded=inv.excluded):
                    _, sec_list = _scan_and_redact_dict_secrets(kept, redact=False)
                    if rendered := render_toml_document(kept):
                        inv.doc_items.append(DiscoveredDocItem("settings", "config.toml", ssc, checked_cfg, rendered.encode("utf-8"), "codex", subkind="codex_toml_settings", secrets=sec_list))

def _scan_declared_exclusions(pp: ProfilePaths, workspace: Path, home: Path, wp: bool, wu: bool, inv: ProfileInventory) -> None:
    seen = {x["path"] for x in inv.excluded}
    scan_dirs = [workspace / f".{pp.profile.split('-')[0]}", home / f".{pp.profile.split('-')[0]}"]
    for cand_path in (
        pp.proj_doc, pp.proj_rules, pp.proj_skills, pp.proj_cmds, pp.proj_agents, pp.proj_workflows, pp.proj_hooks, pp.proj_mcp,
        pp.user_doc, pp.user_rules, pp.user_skills, pp.user_cmds, pp.user_agents, pp.user_workflows, pp.user_hooks, pp.user_mcp, pp.user_memory,
    ):
        if cand_path is not None:
            pdir = cand_path.parent if cand_path.suffix else cand_path
            if pdir not in scan_dirs and pdir not in (workspace, home):
                scan_dirs.append(pdir)
    if pp.user_product_root is not None and pp.user_product_root not in scan_dirs:
        scan_dirs.append(pp.user_product_root)
    if pp.profile == "antigravity":
        scan_dirs.extend(d for d in (home / ".gemini/antigravity", home / ".gemini/config") if d not in scan_dirs)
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

# Leave room under the 255-byte component limit for atomic_write_bytes' temporary suffix.
_RULE_LEAF_BYTES = 224
_GENERATED_RULE_ID_BYTES = _RULE_LEAF_BYTES - len(".instructions.md")

def _discover_profile_instructions(pp: ProfilePaths, workspace: Path, home: Path, wp: bool, wu: bool, inv: ProfileInventory) -> None:
    seen_rp: set[Path] = set()
    cands: list[tuple[str, Path, Path]] = []

    def _collect_rule_path(sc: str, pth: Path | None, root: Path) -> None:
        probed = _probe_contained_path(pth, root, f"rule:{pth.name}" if pth else "rule", workspace=workspace, home=home, excluded=inv.excluded)
        if probed is None:
            return
        if probed.is_file():
            cands.append((sc, probed, root))
        elif probed.is_dir():
            for f in _iter_contained_files(probed, root, "rule", workspace=workspace, home=home, excluded=inv.excluded, record_excluded_assets=True):
                if f.suffix in (".mdc", ".md"):
                    cands.append((sc, f, root))

    if wp:
        project_doc = next((workspace / n for n in _ZED_PROJECT_INSTRUCTIONS if (workspace / n).is_file()), None) if pp.profile == "zed" else pp.proj_doc
        _collect_rule_path("project", project_doc, workspace)
        _collect_rule_path("project", pp.proj_rules, workspace)
        if pp.profile == "codex":
            _collect_rule_path("project", workspace / "AGENTS.override.md", workspace)
            for root, dirs, files in os.walk(workspace):
                dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in EXCLUDED_DIR_NAMES)
                if (folder := Path(root)) != workspace:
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

    ex_slugs = {(x.scope, x.kind, x.slug) for x in inv.rules}
    siblings: dict[tuple[str, str, str], set[tuple[str, tuple[str, ...], str]]] = {}
    collisions: list[tuple[DiscoveredRule, Path]] = []
    for rsc, rpath, aroot in cands:
        validate_contained(rpath, aroot, f"rule:{rpath.name}")
        if (rp := rpath.resolve()) in seen_rp:
            continue
        seen_rp.add(rp)
        rel = rpath.relative_to(aroot)
        rules_root = pp.proj_rules if rsc == "project" else pp.user_rules
        scoped = pp.profile == "codex" and rsc == "project" and len(rel.parts) > 1
        native_rule = rules_root is not None and rpath.is_relative_to(rules_root)
        nested = native_rule and rules_root is not None and rpath.parent != rules_root
        for pr in parse_rule_files(rpath, rsc, pp.profile, native_rule=native_rule):
            pr.directory_scoped = scoped
            if scoped or nested:
                pr.slug = f"{pr.slug}-{sha256_bytes(rel.as_posix().encode())[:12]}"
            key = (pr.scope, pr.kind, pr.slug)
            # Explicit section IDs and directory-qualified rules keep their existing precedence.
            sibling = native_rule and not (scoped or nested) and (
                pp.profile == "claude-code" or rpath.name not in _ROOT_INSTRUCTION_NAMES
            )
            if sibling:
                signature = (pr.body.strip(), tuple(pr.globs), pr.description)
                if key in ex_slugs:
                    if key not in siblings or signature in siblings[key]:
                        continue
                    collisions.append((pr, rel))
                siblings.setdefault(key, set()).add(signature)
            elif key in ex_slugs:
                continue
            inv.rules.append(pr)
            ex_slugs.add(key)

    # Reserve all original names first, even those sorted after a colliding pair.
    if collisions:
        occupied = {(r.scope, r.slug) for r in inv.rules}
        for rule, rel in collisions:
            digest = sha256_bytes(rel.as_posix().encode())[:12]
            number = 1
            while True:
                suffix = f"-{digest}" + (f"-{number}" if number > 1 else "")
                # slugify emits ASCII. Shorten only a generated ID, never an explicit ID.
                candidate = rule.slug[:_GENERATED_RULE_ID_BYTES - len(suffix)] + suffix
                if (rule.scope, candidate) not in occupied:
                    rule.slug = candidate
                    occupied.add((rule.scope, candidate))
                    break
                number += 1

def _discover_profile_skills(pp: ProfilePaths, workspace: Path, home: Path, wp: bool, wu: bool, inv: ProfileInventory) -> None:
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
        inv.skills.extend(_discover_skills_in_dir(sroot, aroot, scope=ssc, profile=pp.profile, skip_hidden=pp.skip_hidden_skills, workspace=workspace, home=home, excluded=inv.excluded, seen=seen_sk))

def _discover_profile_mcp(pp: ProfilePaths, workspace: Path, home: Path, wp: bool, wu: bool, inv: ProfileInventory) -> None:
    probe = partial(_probe_contained_path, workspace=workspace, home=home, excluded=inv.excluded)

    def _collect_mcp(scope_name: str, servers: Iterable[NormalizedMcp], *, dedupe: bool = False) -> None:
        existing_names = {s.name for s in inv.mcp_servers[scope_name]} if dedupe else set()
        for srv in servers:
            if not (dedupe and srv.name in existing_names):
                srv.source_profile = pp.profile
                inv.mcp_servers[scope_name].append(srv)
                existing_names.add(srv.name)

    if wp and (pmcp := probe(pp.proj_mcp, workspace, "project_mcp")) is not None:
        _collect_mcp("project", read_mcp_file(pmcp, pp.proj_mcp_key, pp.proj_mcp_style).values())
    if wp and pp.profile == "claude-code" and pp.user_mcp and pp.user_mcp.is_file():
        validate_contained(pp.user_mcp, pp.contained_root(pp.user_mcp, "user", workspace, home), "claude_local_mcp")
        for ws_cand in dict.fromkeys((str(workspace.resolve()), str(workspace))):
            ptr = f"/projects/{ws_cand.replace('~', '~0').replace('/', '~1')}/mcpServers"
            _collect_mcp("project", read_mcp_file(pp.user_mcp, ptr, "claude-code").values(), dedupe=True)
    if wu and pp.user_mcp and (umcp := probe(pp.user_mcp, pp.contained_root(pp.user_mcp, "user", workspace, home), "user_mcp")) is not None:
        _collect_mcp("user", read_mcp_file(umcp, pp.user_mcp_key, pp.user_mcp_style).values())
    for lc, ls, lp in pp.legacy:
        if lc == "mcp" and ((ls == "project" and wp) or (ls == "user" and wu)):
            if (lmcp := probe(lp, workspace if ls == "project" else home, "legacy_mcp")) is not None:
                _collect_mcp(ls, read_mcp_file(lmcp, "mcpServers", pp.profile).values(), dedupe=True)

def _discover_profile_documents(pp: ProfilePaths, workspace: Path, home: Path, wp: bool, wu: bool, categories: set[str], inv: ProfileInventory) -> None:
    document_roots: list[tuple[str, str, Path | None]] = [
        ("commands", "project", pp.proj_cmds if wp else None), ("commands", "user", pp.user_cmds if wu else None),
        ("agents", "project", pp.proj_agents if wp else None), ("agents", "user", pp.user_agents if wu else None),
        ("workflows", "project", pp.proj_workflows if wp else None), ("workflows", "user", pp.user_workflows if wu else None),
        ("memory", "user", pp.user_memory if wu else None),
        *((lc, ls, lroot) for lc, ls, lroot in pp.legacy if lc == "workflows" and ((ls == "project" and wp) or (ls == "user" and wu))),
    ]
    for cat, dsc, dpth in document_roots:
        if cat not in categories or dpth is None:
            continue
        aroot = pp.contained_root(dpth, dsc, workspace, home)
        if (probed := _probe_contained_path(dpth, aroot, f"{cat}_dir", workspace=workspace, home=home, excluded=inv.excluded)) is None or not probed.is_dir():
            continue
        for f in _iter_contained_files(probed, aroot, cat, workspace=workspace, home=home, excluded=inv.excluded, record_excluded_assets=True):
            rel_name = f.relative_to(probed).as_posix()
            sk_tag = "agent_nested" if (pp.profile == "antigravity" and cat == "agents" and f.name == "agent.md" and "/" in rel_name) else ""
            inv.doc_items.append(DiscoveredDocItem(cat, rel_name, dsc, f, f.read_bytes(), pp.profile, subkind=sk_tag))

def _discover_profile_hooks(pp: ProfilePaths, workspace: Path, home: Path, wp: bool, wu: bool, inv: ProfileInventory) -> None:
    hook_sources: list[tuple[str, Path | None, Path]] = [
        ("project", pp.proj_hooks if wp else None, workspace),
        ("user", pp.user_hooks if wu else None, pp.contained_root(pp.user_hooks, "user", workspace, home)),
        *((ls, lp, pp.contained_root(lp, ls, workspace, home)) for lc, ls, lp in pp.legacy if lc == "hooks" and ((ls == "project" and wp) or (ls == "user" and wu))),
    ]
    found_hook_scopes: set[str] = set()
    for idx, (hsc, hpth, aroot) in enumerate(hook_sources):
        if (idx >= 2 and hsc in found_hook_scopes) or (probed := _probe_contained_path(hpth, aroot, "hooks", workspace=workspace, home=home, excluded=inv.excluded)) is None:
            continue
        if probed.is_file():
            found_hook_scopes.add(hsc)
            if pp.hooks_in_settings and probed.name.startswith("settings"):
                if isinstance(doc := load_jsonc(probed.read_text(encoding="utf-8")), dict) and doc.get("hooks"):
                    prefix = pp.profile.split("-")[0]
                    inv.doc_items.append(DiscoveredDocItem("hooks", f"{prefix}-hooks.json", hsc, probed, _json_utf8_bytes({"hooks": doc["hooks"]}), pp.profile, subkind=f"{prefix}_hooks_json"))
            else:
                inv.doc_items.append(DiscoveredDocItem("hooks", probed.name, hsc, probed, probed.read_bytes(), pp.profile))
        elif probed.is_dir():
            found_hook_scopes.add(hsc)
            for f in _iter_contained_files(probed, aroot, "hook", workspace=workspace, home=home, excluded=inv.excluded):
                inv.doc_items.append(DiscoveredDocItem("hooks", f.relative_to(probed).as_posix(), hsc, f, f.read_bytes(), pp.profile, executable=(os.name != "nt" and bool(f.stat().st_mode & stat.S_IXUSR))))

def discover_profile(profile: str, workspace: Path, home: Path, scope: str, categories: set[str]) -> ProfileInventory:
    pp = get_profile_paths(profile, workspace, home)
    inv = ProfileInventory(profile=pp.profile)
    wp, wu = scope in ("project", "all"), scope in ("user", "all")

    _scan_declared_exclusions(pp, workspace, home, wp, wu, inv)
    if "instructions" in categories:
        _discover_profile_instructions(pp, workspace, home, wp, wu, inv)
    if "skills" in categories:
        _discover_profile_skills(pp, workspace, home, wp, wu, inv)
    if "mcp" in categories:
        _discover_profile_mcp(pp, workspace, home, wp, wu, inv)
    _discover_profile_documents(pp, workspace, home, wp, wu, categories, inv)
    if "hooks" in categories:
        _discover_profile_hooks(pp, workspace, home, wp, wu, inv)

    if pp.profile == "antigravity":
        _discover_antigravity_extras(workspace, home, wp, wu, categories, inv)
    elif pp.profile == "claude-code":
        _discover_claude_extras(pp, workspace, home, wp, wu, categories, inv)
    elif pp.profile == "codex":
        _discover_codex_extras(pp, workspace, home, wp, wu, categories, inv)

    if "env_secrets" in categories and wp and workspace.is_dir():
        for entry in sorted(workspace.iterdir()):
            if (entry.is_file() or entry.is_symlink()) and is_project_dotenv(entry.name):
                if (checked_env := _probe_contained_path(entry, workspace, f"dotenv:{entry.name}", workspace=workspace, home=home, excluded=inv.excluded)) is not None:
                    raw_env = checked_env.read_text(encoding="utf-8")
                    inv.env_files.append(DiscoveredEnvFile(checked_env.name, "project", checked_env, raw_env, parse_dotenv_secrets(raw_env)[1]))
    return inv

from mc_writers import (  # noqa: E402, F401
    AGENT_UNREPRESENTABLE_KEYS,
    ANTIGRAVITY_BUILTIN_AGENTS,
    _WriteCtx,
    _apply_hook_doc_item,
    _apply_mcp_servers_json,
    _apply_mcp_servers_toml,
    _apply_plugin_or_settings_item,
    _apply_portable_doc_category,
    _build_glob_rule_meta,
    _build_model_rule_meta,
    _compare_existing_mcp_server,
    _document_has_secrets,
    _document_text_has_secrets,
    _first_summary_line,
    _insert_toml_scalars_and_tables,
    _load_claude_settings_payload,
    _load_codex_settings_payload,
    _map_agent_tools,
    _merge_json_settings_file,
    _merge_section_into_target_doc,
    _merge_toml_settings_file,
    _payload_has_secrets,
    _prepare_resource_bytes,
    _redact_document_text,
    _redact_resource,
    _resource_contains_secrets,
    _settings_merge_result,
    _synthesize_skill_frontmatter,
    _translate_agent_markdown,
    _write_manual_skill_from_markdown,
    _write_or_compare_target_bytes,
    _write_or_compare_text_rule,
    _write_skill_to_directory,
    apply_doc_item_to_target,
    apply_mcp_servers_to_file,
    apply_rule_to_target,
    apply_skill_to_target,
    checked_doc_name,
    write_managed_file,
)

# --- Subcommands: inspect, migrate, export-device, import-device, patch-mcp ---

from mc_workflows import (  # noqa: E402, F401
    _CANONICAL_HOOK_EVENT_MAP,
    _HOOK_PROFILES_WITH_PREVIEW,
    _apply_grouped_candidates,
    _build_action_totals,
    _collect_unique_exclusions,
    _extract_hook_event_keys,
    _fingerprint_value,
    _inventory_comparable_entries,
    _load_and_verify_bundle,
    _migration_action_report,
    _pending_transfer,
    _preview_cross_ide_hook_mapping,
    _render_transfer_markdown,
    _require_new_transfer_path,
    _require_nonempty_csv,
    _resolve_ws_home,
    _rule_transfer_leaf,
    _stage_inventory_for_export,
    _subcommand_outcome_payload,
    cmd_copy_files,
    cmd_diff,
    cmd_export_device,
    cmd_import_device,
    cmd_inspect,
    cmd_migrate,
    cmd_patch_mcp,
    cmd_sync_skills,
    execute_inventories_to_targets,
    infer_mcp_style_from_key,
    select_profiles,
)


EPILOG_COMMON = """Exit codes:
  0  Success (isolated conflicts or agent_handoff items are reported in stdout JSON).
  2  Invalid CLI usage or safety refusal (symlink escape, existing output path,
     unsafe backup path, or Git-tracked secret target refusal).
  3  Unresolved conflicts, agent_handoff, or deferred items when --strict-conflicts is passed.
"""

def _add_workspace_home_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--workspace", default=".", help="Workspace project directory (default: .).")
    parser.add_argument("--home", default=str(Path.home()), help="User home directory (default: ~).")

def _add_scope_and_categories_args(parser: argparse.ArgumentParser, scope_help: str = "Scope filter.") -> None:
    parser.add_argument("--scope", choices=("project", "user", "all"), default="all", help=scope_help)
    parser.add_argument("--categories", default="all", help="Comma-separated categories or 'all'.")

def _add_write_safety_args(parser: argparse.ArgumentParser, *, include_hooks_and_scope: bool = False) -> None:
    parser.add_argument("--redact-secrets", action="store_true", help="Replace secrets with env placeholders instead of copying out-of-band.")
    if include_hooks_and_scope:
        parser.add_argument("--activate-hooks", action="store_true", help="Activate compatible hooks instead of returning agent_handoff.")
        parser.add_argument("--allow-broaden-scope", action="store_true", help="Merge glob rules into root instructions when target lacks file-glob rules.")
    parser.add_argument("--allow-git-tracked-secrets", action="store_true", help="Allow writing literal secrets into Git-tracked files.")
    parser.add_argument("--strict-conflicts", action="store_true", help="Exit with code 3 when conflicts, deferred, or agent_handoff items remain.")
    parser.add_argument("--backup-dir", default=None, help="Opt-in private 0700 backup directory before overwriting existing files (none created by default).")
    parser.add_argument("--dry-run", action="store_true", help="Preview actions with zero filesystem writes.")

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

    def _sub(name: str, help_text: str, example: str, handler: Any) -> argparse.ArgumentParser:
        sp = sub.add_parser(name, help=help_text, epilog=f"Example:\n  {example}\n\n" + EPILOG_COMMON, formatter_class=fmt_cls)
        sp.set_defaults(func=handler)
        return sp

    pi = _sub("inspect", "Bounded discovery of profiles, context objects, secret key fingerprints, and exclusions.", "python3 scripts/migrate_context.py inspect --workspace . --profiles antigravity,claude-code,codex --summary", cmd_inspect)
    _add_workspace_home_args(pi)
    pi.add_argument("--profiles", default="all", help="Comma-separated profile names or 'all' (run inspect --list-profiles to view all 55).")
    _add_scope_and_categories_args(pi)
    pi.add_argument("--summary", action="store_true", help="Return compact category counts and secret key names instead of every item.")
    pi.add_argument("--list-profiles", action="store_true", help="Return all supported canonical profile IDs and aliases as JSON without scanning.")

    pd = _sub("diff", "Read-only, zero-secret-leak drift comparison between a source profile and target profile(s).", "python3 scripts/migrate_context.py diff --source cursor --target claude-code --scope all", cmd_diff)
    pd.add_argument("--source", required=True, help="Source profile name.")
    pd.add_argument("--target", required=True, help="Comma-separated target profile name(s).")
    _add_workspace_home_args(pd)
    _add_scope_and_categories_args(pd, "Scope to compare.")
    pd.add_argument("--summary", action="store_true", help="Return compact drift counts per target without item lists.")
    pd.add_argument("--fail-on-drift", action="store_true", help="Exit with code 3 when drift is detected.")

    pm = _sub("migrate", "Migrate context (and secrets out-of-band in 0600 mode by default) between profiles.", "python3 scripts/migrate_context.py migrate --source cursor --target claude-code --scope project", cmd_migrate)
    pm.add_argument("--source", required=True, help="Source profile name or 'all'.")
    pm.add_argument("--target", required=True, help="Comma-separated target profile name(s).")
    _add_workspace_home_args(pm)
    _add_scope_and_categories_args(pm, "Scope to migrate.")
    _add_write_safety_args(pm, include_hooks_and_scope=True)

    pe = _sub("export-device", "Prepare a 0700/0600 plain-folder device-transfer bundle plus redacted MIGRATION.md.", "python3 scripts/migrate_context.py export-device --profiles antigravity,claude-code,codex", cmd_export_device)
    pe.add_argument("--output", default=None, help="New output folder path (default: ~/context-transfer-<UTC>; refuses overwrite).")
    _add_workspace_home_args(pe)
    pe.add_argument("--profiles", default="all", help="Comma-separated profile names or 'all'.")
    _add_scope_and_categories_args(pe, "Scope to export.")
    pe.add_argument("--redact-secrets", action="store_true", help="Redact secrets into env placeholders inside the bundle.")
    pe.add_argument("--dry-run", action="store_true", help="Preview bundle as JSON with zero filesystem writes.")

    pimp = _sub("import-device", "Verify SHA-256 checksums and restore or cross-migrate a device-transfer folder.", "python3 scripts/migrate_context.py import-device --input ~/context-transfer --target same", cmd_import_device)
    pimp.add_argument("--input", required=True, help="Transfer folder created by export-device.")
    pimp.add_argument("--target", default="same", help="'same' (default) or comma-separated target profile(s).")
    pimp.add_argument("--profiles", default="all", help="Comma-separated source profiles from the bundle to restore, or 'all'.")
    _add_workspace_home_args(pimp)
    _add_scope_and_categories_args(pimp, "Scope filter.")
    _add_write_safety_args(pimp, include_hooks_and_scope=True)

    pp = _sub("patch-mcp", "Composable out-of-band MCP server + secret patcher for any JSON/JSONC/TOML client.", "python3 scripts/migrate_context.py patch-mcp --src-file ~/.bob/settings/mcp.json --src-key-path mcpServers --dst-file .codex/config.toml --dst-key-path mcp_servers", cmd_patch_mcp)
    pp.add_argument("--src-file", required=True, help="Source MCP config file.")
    pp.add_argument("--src-key-path", default="mcpServers", help="Dotpath or '/json/pointer' to source MCP map.")
    pp.add_argument("--dst-file", required=True, help="Destination MCP config file.")
    pp.add_argument("--dst-key-path", help="Dotpath or '/json/pointer' to destination MCP map.")
    pp.add_argument("--src-format", choices=("auto", "json", "jsonc", "toml"), default="auto", help="Source format.")
    pp.add_argument("--dst-format", choices=("auto", "json", "toml"), default="auto", help="Destination format.")
    pp.add_argument("--servers", default=None, help="Optional comma-separated server names.")
    _add_workspace_home_args(pp)
    _add_write_safety_args(pp)

    ps = _sub("sync-skills", "Composable SKILL.md folder copier from any profile or directory to any tool's skills dir.", "python3 scripts/migrate_context.py sync-skills --src-profile claude-code --dst-dir ~/.trae-cn/skills", cmd_sync_skills)
    ps.add_argument("--src-dir", default=None, help="Source directory containing <skill>/SKILL.md folders.")
    ps.add_argument("--src-profile", default=None, help="Alternative: discover skills from a built-in profile (e.g. claude-code, antigravity, codex, trae-cn).")
    ps.add_argument("--scope", choices=("project", "user", "all"), default="user", help="Scope filter when --src-profile is used (default: user).")
    ps.add_argument("--dst-dir", required=True, help="Destination skills directory for any cataloged tool.")
    ps.add_argument("--skills", default=None, help="Optional comma-separated skill names to sync.")
    ps.add_argument("--synthesize-frontmatter", action="store_true", help="Synthesize name/description frontmatter when missing in SKILL.md.")
    _add_workspace_home_args(ps)
    _add_write_safety_args(ps)

    pc = _sub("copy-files", "Generic out-of-band full-copy primitive (never symlinks) for any file or directory.", "python3 scripts/migrate_context.py copy-files --src .forge/commands --dst .qoder/commands", cmd_copy_files)
    pc.add_argument("--src", required=True, help="Source file or directory to full-copy.")
    pc.add_argument("--dst", required=True, help="Destination file or directory.")
    _add_workspace_home_args(pc)
    _add_write_safety_args(pc)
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
