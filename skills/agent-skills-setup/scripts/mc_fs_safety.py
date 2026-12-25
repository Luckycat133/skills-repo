from __future__ import annotations
from collections import OrderedDict
import contextlib
import errno
import hashlib
import hmac
import os
import re
import secrets
import subprocess
import tempfile
from functools import cache
from pathlib import Path
from typing import Any

AUTOLOAD_PARTS = (
    (".cursor", "rules"), (".cursor", "skills"), (".cursor", "commands"), (".cursor", "agents"),
    (".claude", "rules"), (".claude", "skills"), (".claude", "commands"), (".claude", "agents"),
    (".codex", "prompts"), (".codex", "agents"), (".codex", "rules"), (".codex", "skills"),
    (".agents", "skills"), (".agents", "rules"), (".agents", "workflows"), (".agents", "agents"), (".agents", "plugins"),
    (".github", "instructions"), (".github", "skills"), (".github", "prompts"), (".github", "agents"), (".github", "hooks"),
    (".windsurf", "rules"), (".windsurf", "skills"), (".windsurf", "workflows"), (".copilot", "agents"),
    (".gemini", "skills"), (".gemini", "commands"), (".gemini", "agents"),
    (".gemini", "config", "rules"), (".gemini", "config", "skills"), (".gemini", "config", "agents"),
    (".gemini", "config", "workflows"), (".gemini", "config", "plugins"), (".gemini", "config", "sidecars"),
    (".gemini", "antigravity", "skills"), (".qwen", "skills"), (".qwen", "commands"), (".qwen", "agents"),
    (".kilo", "skills"), (".kilo", "agents"), (".kilo", "workflows"), (".opencode", "commands"), (".opencode", "agents"),
    (".cline", "workflows"), (".pi", "prompts"),
    (".trae", "rules"), (".trae", "skills"), (".trae", "commands"), (".trae", "agents"),
    (".trae-cn", "rules"), (".trae-cn", "skills"), (".trae-cn", "commands"), (".trae-cn", "agents"),
    (".kiro", "steering"), (".kiro", "skills"), (".kiro", "agents"), (".kiro", "hooks"),
    (".junie", "rules"), (".junie", "skills"), (".junie", "agents"),
    (".codebuddy", "rules"), (".codebuddy", "skills"), (".codebuddy", "commands"), (".codebuddy", "agents"),
    (".qoder", "rules"), (".qoder", "skills"), (".qoder", "commands"), (".qoder", "agents"),
    (".lingma", "rules"), (".lingma", "skills"), (".roo", "rules"), (".roo", "skills"),
    (".augment", "rules"), (".augment", "skills"), (".augment", "commands"), (".augment", "agents"),
    (".factory", "skills"), (".factory", "commands"), (".factory", "droids"),
    (".continue", "rules"), (".continue", "prompts"), (".goose", "skills"),
    (".devin", "rules"), (".devin", "skills"), (".openhands", "skills"),
    (".comate", "rules"), (".comate", "skills"), (".comate", "agents"),
    (".minimax", "skills"), (".vibe", "skills"), (".vibe", "agents"),
    (".crush", "skills"), (".forge", "skills"), (".codely-cli", "skills"),
    (".zcode", "rules"), (".zcode", "skills"),
)

_HEAVY_NON_CONTEXT_DIRS = frozenset({
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".nox",
    "target",
    "dist",
    "build",
    "_site",
})


class SafetyRefusalError(Exception):
    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.details = details or {}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_prefix(val: str) -> str:
    return hashlib.sha256(val.encode("utf-8")).hexdigest()[:8]


_SECRET_FINGERPRINT_KEY = secrets.token_bytes(32)


def hmac_sha256_hex(raw: bytes, length: int = 8) -> str:
    """Return a truncated ephemeral per-run CSPRNG-keyed HMAC-SHA256 digest."""
    return hmac.new(_SECRET_FINGERPRINT_KEY, raw, hashlib.sha256).hexdigest()[:length]


def secret_fingerprint(val: str) -> str:
    """Return an 8-hex ephemeral per-run keyed HMAC-SHA256 fingerprint for secret values."""
    return hmac_sha256_hex(val.encode("utf-8"), 8)


def slugify(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", name.strip()).strip("-").lower() or "item"


def _lexical_abs(raw: str | Path) -> Path:
    return Path(os.path.abspath(Path(raw).expanduser()))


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


def _resolve_cli_endpoint(
    raw: str | Path, *, ws_lex: Path, ws: Path, home_lex: Path, home: Path, label: str, forbid_root: bool = False,
) -> tuple[Path, Path]:
    path = _lexical_abs(raw)
    if forbid_root and path == Path(path.anchor):
        raise SafetyRefusalError("invalid_destination", f"Destination cannot be filesystem root: {path}")
    for cand_root in (ws_lex, ws, home_lex, home):
        if path.is_relative_to(cand_root):
            validate_contained(path, cand_root, label)
            return path, cand_root.resolve()
    anc = path.parent if path != Path(path.anchor) else path
    while anc != Path(anc.anchor) and not anc.exists():
        anc = anc.parent
    probe = path
    while probe != Path(probe.anchor):
        if probe.is_symlink() and probe.parent != Path(probe.anchor):
            raise SafetyRefusalError("symlink_escape", f"Symlink not permitted on external endpoint {label}: {probe.name}", {"entry": str(probe)})
        probe = probe.parent
    validate_contained(path, anc, label)
    return path, anc.resolve()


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
    system_root = os.environ.get("SystemRoot")
    if not system_root:
        raise ValueError("SystemRoot environment variable is missing")
    whoami = Path(system_root) / "System32" / "whoami.exe"
    result = subprocess.check_output([str(whoami), "/user", "/fo", "csv", "/nh"], timeout=10)
    match = re.search(rb'"(S-1-[0-9-]+)"\s*$', result)
    if not match:
        raise ValueError("Windows account SID unavailable")
    return match.group(1).decode("ascii")


def _require_private_windows_path(path: Path) -> None:
    """Accept only an owner, SYSTEM and administrators DACL. Never rewrite shared ACLs."""
    try:
        import ctypes
    except ImportError as error:
        raise SafetyRefusalError("unsafe_windows_acl", f"Cannot verify private access to {path.name}") from error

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
    except (ImportError, OSError, ValueError, subprocess.SubprocessError) as error:
        raise SafetyRefusalError("unsafe_windows_acl", f"Cannot verify private access to {path.name}") from error
    finally:
        if sddl:
            kernel.LocalFree(ctypes.cast(sddl, ctypes.c_void_p))
        if descriptor:
            kernel.LocalFree(descriptor)
    raise SafetyRefusalError("unsafe_windows_acl", f"Private Windows ACL required for {path.name}")


_HOST_GLOBALS: dict[str, Any] | None = None


def bind_host_module(host_globals: dict[str, Any] | None) -> None:
    global _HOST_GLOBALS
    _HOST_GLOBALS = host_globals


def apply_private_mode(path: Path, mode: int) -> None:
    os_mod = _HOST_GLOBALS.get("os", os) if _HOST_GLOBALS is not None else os
    if os_mod.name == "nt":
        req_fn = (
            _HOST_GLOBALS.get("_require_private_windows_path", _require_private_windows_path)
            if _HOST_GLOBALS is not None
            else _require_private_windows_path
        )
        req_fn(path)
    else:
        os_mod.chmod(path, mode)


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
            try:
                os.link(tmp, dst)
            except OSError as exc:
                if dst.is_symlink():
                    raise SafetyRefusalError("symlink_escape", f"Refusing to replace symlink destination: {dst}") from exc
                if exc.errno in (errno.EEXIST, errno.ELOOP):
                    raise FileExistsError(f"Destination already exists: {dst}") from exc
                raise
        else:
            os.replace(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)

_GIT_WORKTREE_ROOT_CACHE: dict[Path, tuple[Path, tuple[Any, ...]]] = {}
_GIT_STATUS_CACHE: OrderedDict[tuple[Path, str, tuple[tuple[str, int, int], ...]], str] = OrderedDict()
_GIT_STATUS_CACHE_MAX = 4096


def _git_marker_signature(candidate: Path) -> tuple[Any, ...] | None:
    """Return a content/stat signature for candidate's .git marker, or None if absent."""
    marker = candidate / ".git"
    try:
        st = marker.lstat()
    except OSError:
        return None
    if marker.is_symlink():
        try:
            target = os.readlink(marker)
        except OSError:
            target = ""
        return ("symlink", st.st_mtime_ns, st.st_size, target)
    if marker.is_file():
        raw = ""
        with contextlib.suppress(OSError):
            raw = marker.read_text(encoding="utf-8", errors="replace").strip()
        return ("file", st.st_mtime_ns, st.st_size, raw)
    if marker.is_dir():
        return ("dir", st.st_mtime_ns, st.st_size, "")
    return ("other", st.st_mtime_ns, st.st_size, "")


def _git_state_fingerprint(root: Path) -> tuple[tuple[str, int, int], ...]:
    """Cheap mtime/size fingerprint for git index, worktree excludes, and ignore files."""
    entries: list[tuple[str, int, int]] = []
    git_dir = root / ".git"
    common_git_dir: Path | None = None
    if git_dir.is_file():
        with contextlib.suppress(OSError):
            raw = git_dir.read_text(encoding="utf-8").strip()
            if raw.startswith("gitdir:"):
                resolved_git_dir = (root / raw.removeprefix("gitdir:").strip()).resolve(strict=False)
                git_dir = resolved_git_dir
                commondir_file = git_dir / "commondir"
                if commondir_file.is_file():
                    with contextlib.suppress(OSError):
                        c_raw = commondir_file.read_text(encoding="utf-8").strip()
                        if c_raw:
                            common_git_dir = (git_dir / c_raw).resolve(strict=False)
    candidates: list[Path] = [
        git_dir / "index",
        git_dir / "HEAD",
        git_dir / "info",
        git_dir / "info" / "exclude",
        root / ".gitignore",
    ]
    if common_git_dir is not None and common_git_dir != git_dir:
        candidates.extend([
            common_git_dir / "info",
            common_git_dir / "info" / "exclude",
        ])
    seen_paths: set[Path] = set()
    for cand in candidates:
        if cand in seen_paths:
            continue
        seen_paths.add(cand)
        try:
            st = cand.stat()
        except OSError:
            entries.append((str(cand), 0, 0))
        else:
            entries.append((str(cand), st.st_mtime_ns, st.st_size))

    gitignore_files: list[Path] = []
    stack: list[tuple[Path, int]] = [(root, 0)]
    max_depth = 6
    max_dirs = 512
    visited_dirs = 0
    while stack:
        cur, depth = stack.pop()
        visited_dirs += 1
        if visited_dirs > max_dirs:
            break
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    name = entry.name
                    if name in _HEAVY_NON_CONTEXT_DIRS:
                        continue
                    try:
                        is_symlink = entry.is_symlink()
                        is_dir = entry.is_dir(follow_symlinks=False)
                    except OSError:
                        continue
                    if is_symlink:
                        continue
                    if is_dir and depth < max_depth:
                        stack.append((Path(entry.path), depth + 1))
                    elif name == ".gitignore":
                        p = Path(entry.path)
                        if p != root / ".gitignore":
                            gitignore_files.append(p)
        except OSError:
            continue
    gitignore_files.sort()
    for gi in gitignore_files:
        try:
            st = gi.stat()
        except OSError:
            entries.append((str(gi), 0, 0))
        else:
            entries.append((str(gi), st.st_mtime_ns, st.st_size))
    return tuple(entries)


def _record_git_status_cache(key: tuple[Path, str, tuple[tuple[str, int, int], ...]], status: str) -> None:
    if key in _GIT_STATUS_CACHE:
        _GIT_STATUS_CACHE[key] = status
        _GIT_STATUS_CACHE.move_to_end(key, last=True)
        return
    while len(_GIT_STATUS_CACHE) >= _GIT_STATUS_CACHE_MAX:
        _GIT_STATUS_CACHE.popitem(last=False)
    _GIT_STATUS_CACHE[key] = status


def _find_git_worktree_root(probe: Path) -> Path | None:
    for candidate in (probe, *probe.parents):
        marker_sig = _git_marker_signature(candidate)
        cached = _GIT_WORKTREE_ROOT_CACHE.get(candidate)
        if cached is not None:
            cached_root, cached_sig = cached
            if cached_sig == marker_sig and cached_root.exists():
                return cached_root
            _GIT_WORKTREE_ROOT_CACHE.pop(candidate, None)
        if marker_sig is not None:
            try:
                res = subprocess.run(
                    ["git", "-C", str(candidate), "rev-parse", "--show-toplevel"],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=5,
                )
            except (OSError, subprocess.SubprocessError):
                return None
            if res.returncode == 0 and res.stdout.strip():
                root = Path(res.stdout.strip()).resolve(strict=False)
                root_sig = _git_marker_signature(root) or marker_sig
                _GIT_WORKTREE_ROOT_CACHE[candidate] = (root, marker_sig)
                _GIT_WORKTREE_ROOT_CACHE[root] = (root, root_sig)
                return root
    try:
        res = subprocess.run(
            ["git", "-C", str(probe), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0 or not res.stdout.strip():
        return None
    root = Path(res.stdout.strip()).resolve(strict=False)
    probe_sig = _git_marker_signature(probe) or ()
    root_sig = _git_marker_signature(root) or probe_sig
    _GIT_WORKTREE_ROOT_CACHE[probe] = (root, probe_sig)
    _GIT_WORKTREE_ROOT_CACHE[root] = (root, root_sig)
    return root


def _resolve_git_target(target: Path) -> tuple[Path, Path | None, str | None]:
    abs_target = _lexical_abs(target)
    resolved_target = target.resolve(strict=False)
    probe_candidates: list[Path] = []
    for base in (abs_target.parent, resolved_target.parent):
        cur = base
        while not cur.exists() and cur.parent != cur:
            cur = cur.parent
        if cur not in probe_candidates:
            probe_candidates.append(cur)
    root: Path | None = None
    used_probe: Path | None = None
    for probe in probe_candidates:
        root = _find_git_worktree_root(probe)
        if root is not None:
            used_probe = probe
            break
    if root is None or used_probe is None:
        return resolved_target, None, None
    for cand_target in (resolved_target, abs_target):
        try:
            rel = cand_target.relative_to(root).as_posix()
            return resolved_target, root, rel
        except ValueError:
            continue
    rel = resolved_target.relative_to(used_probe).as_posix()
    return resolved_target, root, rel


def git_path_status_batch(targets: list[Path] | tuple[Path, ...]) -> dict[Path, str]:
    """Batch git tracked/ignored status probes per worktree root with fingerprint memoization."""
    results: dict[Path, str] = {}
    grouped: dict[tuple[Path, tuple[tuple[str, int, int], ...]], list[tuple[Path, str]]] = {}

    for target in targets:
        resolved_target, root, rel = _resolve_git_target(target)
        if root is None or rel is None:
            results[target] = "not-git"
            continue
        fp = _git_state_fingerprint(root)
        cache_key = (root, rel, fp)
        cached = _GIT_STATUS_CACHE.get(cache_key)
        if cached is not None:
            _GIT_STATUS_CACHE.move_to_end(cache_key, last=True)
            results[target] = cached
            continue
        grouped.setdefault((root, fp), []).append((target, rel))

    for (root, fp), items in grouped.items():
        rels = list({rel for _, rel in items})
        tracked_rels: set[str] = set()
        try:
            ls_res = subprocess.run(
                ["git", "-C", str(root), "ls-files", "-z", "--", *rels],
                capture_output=True,
                check=False,
                timeout=5,
            )
            if ls_res.returncode == 0 and ls_res.stdout:
                tracked_rels = {
                    entry.decode("utf-8", errors="surrogateescape")
                    for entry in ls_res.stdout.split(b"\x00")
                    if entry
                }
        except (OSError, subprocess.SubprocessError):
            tracked_rels = set()

        remaining_rels = [r for r in rels if r not in tracked_rels]
        ignored_rels: set[str] = set()
        if remaining_rels:
            try:
                ig_res = subprocess.run(
                    ["git", "-C", str(root), "check-ignore", "-z", "--stdin"],
                    input="\0".join(remaining_rels) + "\0",
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=5,
                )
                if ig_res.returncode in (0, 1) and ig_res.stdout:
                    ignored_rels = {entry for entry in ig_res.stdout.split("\0") if entry}
            except (OSError, subprocess.SubprocessError):
                ignored_rels = set()

        for target, rel in items:
            if rel in tracked_rels:
                status = "tracked"
            elif rel in ignored_rels:
                status = "ignored"
            else:
                status = "untracked-unignored"
            _record_git_status_cache((root, rel, fp), status)
            results[target] = status

    return results


def git_path_status(target: Path) -> str:
    resolved_target, root, rel = _resolve_git_target(target)
    if root is None or rel is None:
        return "not-git"
    fp = _git_state_fingerprint(root)
    cache_key = (root, rel, fp)
    cached = _GIT_STATUS_CACHE.get(cache_key)
    if cached is not None:
        _GIT_STATUS_CACHE.move_to_end(cache_key, last=True)
        return cached
    if subprocess.run(["git", "-C", str(root), "ls-files", "--error-unmatch", "--", rel], capture_output=True, text=True, check=False, timeout=5).returncode == 0:
        status = "tracked"
    else:
        ig = subprocess.run(["git", "-C", str(root), "check-ignore", "-q", "--", rel], capture_output=True, text=True, check=False, timeout=5)
        status = "ignored" if ig.returncode == 0 else "untracked-unignored"
    _record_git_status_cache(cache_key, status)
    return status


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
        validate_fn = validate_contained
        if _HOST_GLOBALS is not None:
            bound_validate = _HOST_GLOBALS.get("validate_contained")
            if callable(bound_validate):
                validate_fn = bound_validate
        validate_fn(bpath, self.root, "backup_file")
        if not self.dry_run:
            ensure_dir(self.root, private=True, dry_run=False)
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
            write_fn = (
                _HOST_GLOBALS.get("atomic_write_bytes", atomic_write_bytes)
                if _HOST_GLOBALS is not None and "atomic_write_bytes" in _HOST_GLOBALS
                else atomic_write_bytes
            )
            try:
                write_fn(bpath, target.read_bytes(), mode=0o600, private_parent=True, dry_run=False, no_replace=True)
            except FileExistsError as exc:
                raise SafetyRefusalError("backup_already_exists", conflict, {"path": str(bpath)}) from exc
        self.backed_up[resolved] = bpath
        return str(bpath)
