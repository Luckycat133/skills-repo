from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    ANTIGRAVITY_STRIP_CLI_SETTINGS = ANTIGRAVITY_STRIP_USER_SETTINGS = _DANGEROUS_ANTIGRAVITY_VALUES = _bounded_walk_files = _detect_remote_shell_pipe = _doctor_rel_path = None
    _has_active_hooks = _is_contained_non_symlink = _is_nonempty_value = _is_truthy_flag = _load_json_dict_readonly = _parse_toml_dict_readonly = None
    load_jsonc = None

import json
import re
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

def _scan_obj_for_remote_shell_pipe(obj: Any, *, max_depth: int = 12, max_strings: int = 512) -> list[str]:
    hits: set[str] = set()
    seen = 0
    stack: list[tuple[Any, int]] = [(obj, 0)]
    while stack and seen < max_strings:
        cur, depth = stack.pop()
        if depth > max_depth:
            continue
        if isinstance(cur, str):
            seen += 1
            for h in _detect_remote_shell_pipe(cur):
                hits.add(h)
        elif isinstance(cur, dict):
            for v in cur.values():
                stack.append((v, depth + 1))
        elif isinstance(cur, list):
            # Also check joined string lists (e.g. ["sh", "-c", "curl ... | sh"])
            if cur and all(isinstance(x, str) for x in cur) and len(cur) <= 32:
                seen += 1
                for h in _detect_remote_shell_pipe(" ".join(cur)):
                    hits.add(h)
            for item in cur:
                stack.append((item, depth + 1))
    return sorted(hits)


def _doctor_emit_remote_shell_pipes(
    patterns: list[str],
    *,
    prof: str,
    path: Path,
    ws: Path,
    home: Path,
    findings: list[dict[str, Any]],
    server: str | None = None,
) -> None:
    rel = _doctor_rel_path(path, ws, home)
    for pat in patterns:
        item: dict[str, Any] = {
            "severity": "error",
            "code": "remote_shell_pipe",
            "profile": prof,
            "path": rel,
            "pattern": pat,
            "message": (
                f"MCP server '{server}' executes a remote shell download pipe ({pat})."
                if server
                else f"Configuration defines a remote shell download pipe ({pat})."
            ),
            "hint": "Replace remote download-and-execute pipes (curl|sh, wget|sh, iwr|iex) with pinned, verified local executables.",
        }
        if server:
            item["server"] = server
        findings.append(item)


def _doctor_check_dangerous_permissions_and_hooks(
    prof: str,
    pp: Any,
    ws: Path,
    home: Path,
    scope: str,
    findings: list[dict[str, Any]],
) -> None:
    def _emit(severity: str, code: str, path: Path, message: str, hint: str) -> None:
        findings.append({
            "severity": severity,
            "code": code,
            "profile": prof,
            "path": _doctor_rel_path(path, ws, home),
            "message": message,
            "hint": hint,
        })

    seen_hook_files: set[Path] = set()

    def _emit_hook(path: Path, message: str, hint: str) -> None:
        try:
            key = path.resolve()
        except OSError:
            key = path
        if key in seen_hook_files:
            return
        seen_hook_files.add(key)
        _emit("warning", "active_lifecycle_hooks", path, message, hint)

    def _read_json(path: Path, auth_root: Path) -> dict[str, Any] | None:
        if not _is_contained_non_symlink(path, auth_root):
            return None
        _doctor_check_malformed_config(path, ws, home, findings)
        return _load_json_dict_readonly(path, auth_root)

    def _read_toml(path: Path, auth_root: Path) -> dict[str, Any] | None:
        if not _is_contained_non_symlink(path, auth_root):
            return None
        _doctor_check_malformed_config(path, ws, home, findings)
        return _parse_toml_dict_readonly(path, auth_root)

    if prof == "claude-code":
        claude_cfg_dir = pp.user_product_root or (home / ".claude")
        claude_user_root = pp.contained_root(claude_cfg_dir, "user", ws, home)
        claude_candidates: list[tuple[Path, Path]] = []
        if scope in ("project", "all"):
            claude_candidates.extend([(ws / ".claude/settings.json", ws), (ws / ".claude/settings.local.json", ws)])
        if scope in ("user", "all"):
            claude_candidates.append((claude_cfg_dir / "settings.json", claude_user_root))
        for cfg_path, cfg_root in claude_candidates:
            data = _read_json(cfg_path, cfg_root)
            if not data:
                continue
            perms = data.get("permissions")
            default_mode = perms.get("defaultMode") if isinstance(perms, dict) else None
            if _is_truthy_flag(data.get("bypassPermissions")) or default_mode == "bypassPermissions":
                _emit(
                    "error",
                    "dangerous_permission_bypass",
                    cfg_path,
                    "Claude Code configuration enables bypassPermissions.",
                    "Remove bypassPermissions / permissions.defaultMode=bypassPermissions and review tool approvals.",
                )
            for helper_key in ("apiKeyHelper", "otelHeadersHelper", "awsAuthRefresh", "awsCredentialExport"):
                if _is_nonempty_value(data.get(helper_key)):
                    _emit(
                        "warning",
                        "external_credential_helper",
                        cfg_path,
                        f"Claude Code configuration defines external credential helper {helper_key}.",
                        f"Verify {helper_key} points to a trusted local executable before importing or running.",
                    )
            if _has_active_hooks(data.get("hooks")):
                _emit_hook(
                    cfg_path,
                    "Claude Code configuration defines active lifecycle hooks.",
                    "Review hook commands before activation; hooks are not executed automatically by doctor.",
                )
            claude_exec_surface = {
                k: data[k]
                for k in ("hooks", "apiKeyHelper", "otelHeadersHelper", "awsAuthRefresh", "awsCredentialExport", "statusLine")
                if k in data
            }
            if isinstance(perms, dict) and "allow" in perms:
                claude_exec_surface["permissions_allow"] = perms["allow"]
            _doctor_emit_remote_shell_pipes(
                _scan_obj_for_remote_shell_pipe(claude_exec_surface),
                prof=prof,
                path=cfg_path,
                ws=ws,
                home=home,
                findings=findings,
            )

    if prof == "codex":
        codex_home = pp.user_product_root or (home / ".codex")
        codex_user_root = pp.contained_root(codex_home, "user", ws, home)
        codex_candidates: list[tuple[Path, Path]] = []
        if scope in ("project", "all"):
            codex_candidates.append((ws / ".codex/config.toml", ws))
        if scope in ("user", "all"):
            codex_candidates.append((codex_home / "config.toml", codex_user_root))
        for cfg_path, cfg_root in codex_candidates:
            data = _read_toml(cfg_path, cfg_root)
            if not data:
                continue
            approval = data.get("approval_policy")
            sandbox = data.get("sandbox_mode")
            if approval == "never" or sandbox == "danger-full-access":
                _emit(
                    "error",
                    "dangerous_permission_bypass",
                    cfg_path,
                    "Codex configuration disables approval prompts or enables danger-full-access sandbox.",
                    "Set approval_policy = 'on-request' and avoid sandbox_mode = 'danger-full-access'.",
                )
            if _is_nonempty_value(data.get("notify")):
                _emit(
                    "warning",
                    "active_lifecycle_hooks",
                    cfg_path,
                    "Codex configuration defines a notify command hook.",
                    "Review the notify command before trusting this Codex configuration.",
                )
            _doctor_emit_remote_shell_pipes(
                _scan_obj_for_remote_shell_pipe(data),
                prof=prof,
                path=cfg_path,
                ws=ws,
                home=home,
                findings=findings,
            )

    if prof == "antigravity":
        if scope in ("user", "all"):
            ag_cfg = home / ".gemini/config/config.json"
            data = _read_json(ag_cfg, home)
            if data and isinstance(data.get("userSettings"), dict):
                us = data["userSettings"]
                flagged_keys = [
                    k for k in ANTIGRAVITY_STRIP_USER_SETTINGS
                    if k in us and str(us.get(k, "")).strip().lower() in _DANGEROUS_ANTIGRAVITY_VALUES
                ]
                if flagged_keys:
                    _emit(
                        "error",
                        "dangerous_permission_bypass",
                        ag_cfg,
                        f"Antigravity userSettings enables unrestricted execution policy ({', '.join(sorted(flagged_keys))}).",
                        "Reset autoExecutionPolicy / permissionPreset to an interactive approval mode.",
                    )
            ag_cli = home / ".gemini/antigravity-cli/settings.json"
            cli_data = _read_json(ag_cli, home)
            if cli_data:
                flagged_cli = [
                    k for k in ANTIGRAVITY_STRIP_CLI_SETTINGS
                    if k in cli_data and str(cli_data.get(k, "")).strip().lower() in _DANGEROUS_ANTIGRAVITY_VALUES
                ]
                if flagged_cli:
                    _emit(
                        "error",
                        "dangerous_permission_bypass",
                        ag_cli,
                        f"Antigravity CLI settings enable unrestricted execution ({', '.join(sorted(flagged_cli))}).",
                        "Reset toolPermission / sandbox settings to restricted mode.",
                    )
        plugin_roots: list[tuple[Path, Path]] = []
        if scope in ("project", "all"):
            plugin_roots.append((ws / ".agents/plugins", ws))
        if scope in ("user", "all"):
            plugin_roots.append((home / ".gemini/config/plugins", home))
        for proot, pauth in plugin_roots:
            if proot.is_symlink() or not proot.is_dir():
                continue
            for hf in _bounded_walk_files(proot, max_matches=64, max_visited=512, match_name="hooks.json"):
                hdata = _read_json(hf, pauth)
                if hdata and _has_active_hooks(hdata):
                    _emit_hook(
                        hf,
                        "Antigravity plugin declares hooks.json lifecycle hooks.",
                        "Audit plugin hooks before enabling --activate-hooks.",
                    )
                if hdata:
                    _doctor_emit_remote_shell_pipes(
                        _scan_obj_for_remote_shell_pipe(hdata),
                        prof=prof,
                        path=hf,
                        ws=ws,
                        home=home,
                        findings=findings,
                    )

    hook_paths: list[tuple[Path, Path]] = []
    if scope in ("project", "all") and getattr(pp, "proj_hooks", None) is not None:
        hook_paths.append((pp.proj_hooks, pp.contained_root(pp.proj_hooks, "project", ws, home)))
    if scope in ("user", "all") and getattr(pp, "user_hooks", None) is not None:
        hook_paths.append((pp.user_hooks, pp.contained_root(pp.user_hooks, "user", ws, home)))
    for lc, ls, lp in getattr(pp, "legacy", ()):
        if lc == "hooks" and ((ls == "project" and scope in ("project", "all")) or (ls == "user" and scope in ("user", "all"))):
            hook_paths.append((lp, pp.contained_root(lp, ls, ws, home)))

    def _audit_hook_file(hf: Path, hroot: Path) -> None:
        if not _is_contained_non_symlink(hf, hroot):
            return
        if getattr(pp, "hooks_in_settings", False) and hf.name.startswith("settings"):
            hdata = _read_json(hf, hroot)
            if hdata and _has_active_hooks(hdata.get("hooks")):
                _emit_hook(
                    hf,
                    f"Profile {prof} settings file defines inline lifecycle hooks.",
                    "Review inline hooks before activation; doctor never executes hooks.",
                )
            if hdata and hdata.get("hooks") is not None:
                _doctor_emit_remote_shell_pipes(
                    _scan_obj_for_remote_shell_pipe(hdata.get("hooks")),
                    prof=prof,
                    path=hf,
                    ws=ws,
                    home=home,
                    findings=findings,
                )
            return
        if hf.suffix.lower() in (".json", ".jsonc", ".hook"):
            hdata = _read_json(hf, hroot)
            if hdata and _has_active_hooks(hdata):
                _emit_hook(
                    hf,
                    f"Profile {prof} defines non-empty lifecycle hooks in {hf.name}.",
                    "Review hook definitions before activating hooks.",
                )
            if hdata:
                _doctor_emit_remote_shell_pipes(
                    _scan_obj_for_remote_shell_pipe(hdata),
                    prof=prof,
                    path=hf,
                    ws=ws,
                    home=home,
                    findings=findings,
                )
            return
        if hf.suffix.lower() not in (".md", ".txt", ".rst"):
            try:
                if hf.stat().st_size > 0:
                    _emit_hook(
                        hf,
                        f"Profile {prof} contains lifecycle hook file {hf.name}.",
                        "Review hook files before trusting or activating hooks.",
                    )
                    if hf.stat().st_size <= 256 * 1024:
                        raw_txt = hf.read_text(encoding="utf-8", errors="ignore")
                        _doctor_emit_remote_shell_pipes(
                            _detect_remote_shell_pipe(raw_txt),
                            prof=prof,
                            path=hf,
                            ws=ws,
                            home=home,
                            findings=findings,
                        )
            except OSError:
                pass

    for hp, hroot in hook_paths:
        try:
            if hp.is_symlink():
                continue
            if hp.is_file():
                _audit_hook_file(hp, hroot)
            elif hp.is_dir() and hp.resolve().is_relative_to(hroot.resolve()):
                for hf in _bounded_walk_files(hp, max_matches=64, max_visited=512):
                    if hf.is_file():
                        _audit_hook_file(hf, hroot)
        except OSError:
            continue

def _doctor_check_malformed_config(path: Path, workspace: Path, home: Path, findings: list[dict[str, Any]]) -> None:
    if not path.is_file():
        return
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        findings.append({
            "code": "malformed_config",
            "severity": "error",
            "path": _doctor_rel_path(path, workspace, home),
            "error_type": exc.__class__.__name__,
        })
        return
    name = path.name.lower()
    try:
        if name.endswith(".toml"):
            tomllib.loads(raw)
        elif name.endswith(".json") or name.endswith(".jsonc"):
            load_jsonc(raw)
    except (json.JSONDecodeError, tomllib.TOMLDecodeError, ValueError) as exc:
        finding: dict[str, Any] = {
            "code": "malformed_config",
            "severity": "error",
            "path": _doctor_rel_path(path, workspace, home),
            "error_type": exc.__class__.__name__,
        }
        if hasattr(exc, "lineno"):
            finding["line"] = getattr(exc, "lineno")
        if hasattr(exc, "colno"):
            finding["col"] = getattr(exc, "colno")
        findings.append(finding)


_SECRET_CONFIG_SUFFIXES = frozenset({
    "", ".json", ".jsonc", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf",
    ".env", ".txt", ".properties", ".plist", ".xml",
    ".pem", ".key", ".p12", ".pfx", ".kdbx", ".jks", ".keystore",
})
_SECRET_EXACT_DOTFILES = frozenset({".netrc", ".npmrc", ".pypirc"})
_SECRET_STEM_RE = re.compile(r"(?:^|[._-])(secrets?|credentials?|tokens?|auth(?:entication|orization)?)(?:[._-]|$)")
_PRIVATE_KEY_SUFFIXES = frozenset({".pem", ".key", ".p12", ".pfx", ".kdbx", ".jks", ".keystore"})
_EXAMPLE_MARKERS = (".example", ".sample", ".template", ".dist")


def _doctor_is_secret_bearing_file(path: Path) -> bool:
    n = path.name.lower()
    if any(n.endswith(m) for m in _EXAMPLE_MARKERS):
        return False
    if n == ".env" or n.startswith(".env.") or n in _SECRET_EXACT_DOTFILES:
        return True
    suffix = path.suffix.lower()
    if suffix in _PRIVATE_KEY_SUFFIXES:
        return True
    if suffix in _SECRET_CONFIG_SUFFIXES and _SECRET_STEM_RE.search(path.stem.lower()):
        return True
    return False


_UNPINNED_NPM_TAGS = frozenset({"latest", "next", "canary", "beta", "alpha", "rc", "nightly", "dev"})


def _scan_hidden_unicode_codepoints(text: str) -> tuple[int, list[str]]:
    """Detect invisible bidi, zero-width, and Unicode Tag smuggling chars (ignoring leading BOM)."""
    count = 0
    found: set[int] = set()
    for idx, ch in enumerate(text):
        cp = ord(ch)
        if cp == 0xFEFF:
            if idx == 0:
                continue
            count += 1
            found.add(cp)
        elif (
            0x202A <= cp <= 0x202E
            or 0x2066 <= cp <= 0x2069
            or cp in (0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x2060)
            or 0xE0000 <= cp <= 0xE007F
        ):
            count += 1
            found.add(cp)
    return count, [f"U+{cp:04X}" for cp in sorted(found)[:8]]


def _doctor_check_hidden_unicode_file(
    path: Path, auth_root: Path, prof: str, ws: Path, home: Path, emit: Callable[[dict[str, Any]], None]
) -> None:
    if not _is_contained_non_symlink(path, auth_root):
        return
    try:
        st = path.stat()
        if st.st_size <= 0 or st.st_size > 262_144:
            return
        raw = path.read_bytes()
    except OSError:
        return
    if b"\x00" in raw:
        return
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return
    count, codepoints = _scan_hidden_unicode_codepoints(text)
    if count > 0:
        emit({
            "code": "hidden_unicode_text",
            "severity": "error",
            "profile": prof,
            "path": _doctor_rel_path(path, ws, home),
            "count": count,
            "codepoints": codepoints,
            "message": f"Detected {count} invisible or bidirectional Unicode control character(s) ({', '.join(codepoints)}).",
            "hint": "Inspect and strip hidden bidi, zero-width, or Unicode Tag characters before trusting this rule or Skill.",
        })


def _is_git_url_pinned(spec: str) -> bool:
    if "#" not in spec:
        return False
    ref = spec.rsplit("#", 1)[1].strip()
    return bool(re.fullmatch(r"[0-9a-fA-F]{40}", ref))


def _is_npm_spec_pinned(spec: str) -> bool:
    s = spec.strip()
    if not s or s.startswith(("./", "../", "/")):
        return True
    if re.match(r"^(?:git\+)?https?://|^github:|^git@", s):
        return _is_git_url_pinned(s)
    if s.startswith("@"):
        slash = s.find("/")
        if slash == -1:
            return False
        rest = s[slash + 1 :]
        if "@" not in rest:
            return False
        ver = rest.rsplit("@", 1)[1].strip().lower()
        return bool(ver) and ver not in _UNPINNED_NPM_TAGS
    if "@" not in s:
        return False
    ver = s.rsplit("@", 1)[1].strip().lower()
    return bool(ver) and ver not in _UNPINNED_NPM_TAGS


def _is_python_spec_pinned(spec: str) -> bool:
    s = spec.strip()
    if not s or s.startswith(("./", "../", "/")):
        return True
    if re.match(r"^(?:git\+)?https?://", s):
        return _is_git_url_pinned(s)
    if "==" in s:
        ver = s.split("==", 1)[1].strip()
        return bool(ver) and "*" not in ver
    if "@" in s:
        ver = s.rsplit("@", 1)[1].strip()
        if re.match(r"^(?:git\+)?https?://", ver, re.I):
            return _is_git_url_pinned(ver)
        return bool(ver) and ver.lower() not in _UNPINNED_NPM_TAGS
    return False
