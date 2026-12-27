from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    ALL_CATEGORIES = BEARER_ENV_RE = ENV_PLACEHOLDER_RE = EXCLUDED_DIR_NAMES = EXCLUDED_FILE_NAMES = EXCLUDED_SUFFIXES = None
    INPUT_PLACEHOLDER_RE = PROFILE_ALIASES = SECTION_RE = SafetyRefusalError = _fs_secret_fingerprint = _fs_sha256_prefix = None
    atomic_write_bytes = None

import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from functools import cache
from pathlib import Path
from typing import Any

def is_excluded_asset(p: Path, root: Path) -> bool:
    try:
        rel = p.relative_to(root)
    except ValueError:
        rel = p
    return any(part in EXCLUDED_DIR_NAMES for part in rel.parts[:-1]) or p.name in EXCLUDED_FILE_NAMES or p.name.endswith(EXCLUDED_SUFFIXES)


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




def warn_err(msg: str) -> None:
    print(f"[migrate_context] {msg}", file=sys.stderr)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_prefix(val: str) -> str:
    return _fs_sha256_prefix(val)


def secret_fingerprint(val: str) -> str:
    """Return an 8-hex ephemeral per-run keyed HMAC-SHA256 fingerprint for secret values."""
    return _fs_secret_fingerprint(val)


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
    return act(
        cat, item_id, "agent_handoff", source_profile=src_profile, target_profile=dst_profile,
        reason=reason, guidance=guidance,
        source_path=str(src_path) if src_path is not None else None,
        intended_target=str(intended_target) if intended_target is not None else None,
        has_secrets=True if has_secrets else None,
    )


def resolve_profile(name: str) -> str:
    key = name.strip().lower()
    if key not in PROFILE_ALIASES:
        raise SafetyRefusalError("unknown_profile", f"Unknown profile '{name}'. Supported: {', '.join(sorted(PROFILE_ALIASES))}")
    return PROFILE_ALIASES[key]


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
    if subprocess.run(["git", "-C", str(probe), "ls-files", "--error-unmatch", "--", rel], capture_output=True, text=True, check=False, timeout=5).returncode == 0:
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


# --- JSONC, Frontmatter, Markdown Section Merge, Secret Inspection ---


def _consume_json_string(text: str, start: int) -> int:
    i, n, esc = start + 1, len(text), False
    while i < n:
        ch = text[i]
        i += 1
        if esc:
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == '"':
            break
    return i


def strip_jsonc(text: str) -> str:
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            end = _consume_json_string(text, i)
            out.append(text[i:end])
            i = end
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
    i, m = 0, len(cleaned)
    while i < m:
        ch = cleaned[i]
        if ch == '"':
            end = _consume_json_string(cleaned, i)
            res.append(cleaned[i:end])
            i = end
        elif ch == ",":
            j = i + 1
            while j < m and cleaned[j] in " \t\r\n":
                j += 1
            if j >= m or cleaned[j] not in "]}":
                res.append(ch)
            i += 1
        else:
            res.append(ch)
            i += 1
    return "".join(res)


def load_jsonc(text: str) -> Any:
    s = strip_jsonc(text).strip()
    return json.loads(s) if s else {}


def _load_json_dict(raw: Path | bytes | str) -> dict[str, Any]:
    text = raw.read_text(encoding="utf-8") if isinstance(raw, Path) else (raw.decode("utf-8") if isinstance(raw, bytes) else raw)
    loaded = load_jsonc(text)
    return loaded if isinstance(loaded, dict) else {}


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
            if tok := "".join(buf).strip():
                parts.append(tok)
            buf = []
        else:
            buf.append(ch)
    if tail := "".join(buf).strip():
        parts.append(tail)
    return parts


def strip_yaml_comment(value: str) -> str:
    quote, escaped = None, False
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
    if v.startswith('"') and v.endswith('"'):
        return re.sub(r'\\(["\\])', r'\1', v[1:-1])
    if v.startswith("'") and v.endswith("'"):
        return v[1:-1]
    return int(v) if re.fullmatch(r"-?\d+", v) else v


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    # A UTF-8 signature is outside the document, not part of its first
    # delimiter. Keep an unrecognized/plain document byte-for-byte as before.
    document = text.removeprefix("\ufeff")
    if not document.startswith("---"):
        return {}, text
    lines = document.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, text
    # A literal or folded YAML field can contain an indented "---" as data.
    # Only a closing marker at column zero ends the frontmatter.
    end_idx = next((i for i in range(1, len(lines)) if lines[i].rstrip(" \t\r\n") == "---"), None)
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
        # A block sequence used as a mapping value may start at the same
        # column as its key. Recognize it only for a pending list, not
        # after an unrelated scalar field.
        if stripped.startswith("- ") and cur_key is not None and (indent > 0 or cur_list is not None):
            if cur_list is None:
                cur_list = meta[cur_key] = []
            cur_list.append(parse_scalar_yaml(stripped[2:]))
            continue
        if ":" in raw_line and indent == 0:
            key, rest = raw_line.split(":", 1)
            cur_key, cur_list = key.strip(), None
            rs = strip_yaml_comment(rest).strip()
            if rs in (">", ">-", "|", "|-"):
                cur_folded, meta[cur_key] = [], ""
            elif rs == "":
                cur_list = meta[cur_key] = []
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


def _double_newline_sep(existing: str) -> str:
    return "" if existing.endswith("\n\n") else ("\n" if existing.endswith("\n") else "\n\n")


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
    return (block if not existing else existing + _double_newline_sep(existing) + block), "added"


BENIGN_ENV_KEYS = frozenset({
    "NODE_ENV", "ENVIRONMENT", "ENV", "PATH", "PORT", "HOST", "HOSTNAME",
    "LOG_LEVEL", "DEBUG", "RUST_LOG", "PYTHONPATH", "PYTHONUNBUFFERED",
    "NODE_OPTIONS", "LANG", "LC_ALL", "TZ", "NO_COLOR", "FORCE_COLOR",
    "CI", "TMPDIR", "TMP", "TEMP",
})


def _env_var_token(raw: str) -> str:
    return slugify(raw).upper().replace("-", "_")


def _is_env_or_input_placeholder(value: str) -> bool:
    return bool(ENV_PLACEHOLDER_RE.match(value) or INPUT_PLACEHOLDER_RE.match(value))


def _looks_like_placeholder(v: Any) -> bool:
    return isinstance(v, str) and bool(_is_env_or_input_placeholder(v) or BEARER_ENV_RE.match(v))
