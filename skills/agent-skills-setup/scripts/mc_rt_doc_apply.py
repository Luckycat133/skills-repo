from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    ALL_CATEGORIES = CANONICAL_PROFILES = INLINE_SECRET_RE = SCHEMA_VERSION = SECRET_VALUE_RE = SafetyRefusalError = None
    _detect_remote_shell_pipe = _doctor_check_dangerous_permissions_and_hooks = _doctor_check_hidden_unicode_file = _doctor_check_malformed_config = _doctor_emit_remote_shell_pipes = _doctor_has_frontmatter_name_desc = None
    _doctor_is_secret_bearing_file = _doctor_rel_path = _doctor_scan_broken_symlinks = _is_contained_non_symlink = _is_npm_spec_pinned = _is_python_spec_pinned = None
    _list_profiles_payload = _load_json_dict_readonly = _require_nonempty_csv = _resolve_ws_home = _scan_obj_for_remote_shell_pipe = atomic_write_bytes = None
    discover_profile = get_profile_paths = logical_path_str = parse_categories = resolve_profile = select_profiles = None
    sha256_bytes = sha256_prefix = None

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import tomllib
from pathlib import Path
from typing import Any

def _extract_unpinned_mcp_packages(command: str | None, args: list[str]) -> list[str]:
    if not command:
        return []
    base = Path(command.strip()).name.lower()
    for ext in (".cmd", ".exe", ".bat", ".ps1"):
        if base.endswith(ext):
            base = base[: -len(ext)]
    rest = [str(a) for a in args]
    runner: str | None = None
    if base in ("npx", "pnpx", "bunx"):
        runner = "npm"
    elif base == "pnpm" and rest and rest[0] == "dlx":
        runner = "npm"
        rest = rest[1:]
    elif base == "uvx":
        runner = "python"
    elif base == "pipx" and rest and rest[0] == "run":
        runner = "python"
        rest = rest[1:]
    else:
        return []

    check_fn = _is_npm_spec_pinned if runner == "npm" else _is_python_spec_pinned
    pkg_specs: list[str] = []
    skip_next = False
    value_flags = {"-c", "--call", "--python", "--index-url", "--extra-index-url", "--registry", "--cache"}
    pkg_flags = {"-p", "--package", "--from", "--with"}
    take_pkg_next = False
    found_positional = False
    for tok in rest:
        if skip_next:
            skip_next = False
            continue
        if take_pkg_next:
            take_pkg_next = False
            pkg_specs.append(tok)
            continue
        if tok == "--":
            break
        if tok in pkg_flags:
            take_pkg_next = True
            continue
        if any(tok.startswith(f + "=") for f in pkg_flags):
            pkg_specs.append(tok.split("=", 1)[1])
            continue
        if tok in value_flags:
            skip_next = True
            continue
        if tok.startswith("-"):
            continue
        if not found_positional:
            found_positional = True
            pkg_specs.append(tok)
            break
    return [spec for spec in pkg_specs if spec and not check_fn(spec)]


def _doctor_add_finding_key(finding: dict[str, Any]) -> tuple[str, str, str, str, str]:
    return (
        str(finding.get("code", "")),
        str(finding.get("path", "")),
        str(finding.get("server", "")),
        str(finding.get("package", "")),
        str(finding.get("pattern", "")),
    )


def _doctor_finding_fingerprint(finding: dict[str, Any]) -> str:
    """Compute a deterministic, zero-secret SHA-256 fingerprint for a doctor finding."""
    norm_path = str(finding.get("path", "")).replace("\\", "/")
    canonical = json.dumps(
        [
            str(finding.get("code", "")),
            str(finding.get("severity", "")),
            str(finding.get("profile", "")),
            norm_path,
            str(finding.get("server", "")),
            str(finding.get("package", "")),
            str(finding.get("pattern", "")),
        ],
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
_MAX_BASELINE_BYTES = 5 * 1024 * 1024


def _resolve_baseline_path(raw: str, ws: Path, *, for_write: bool) -> Path:
    if "\x00" in raw or "\n" in raw or "\r" in raw or not raw.strip():
        raise SafetyRefusalError("unsafe_baseline_path", "Baseline path must be a non-empty single-line path without NUL bytes.")
    p = Path(raw).expanduser()
    if ".." in p.parts:
        raise SafetyRefusalError("unsafe_baseline_path", "Baseline path must not contain '..' traversal segments.")
    if not p.is_absolute() and (p.drive or p.root):
        raise SafetyRefusalError("unsafe_baseline_path", "Drive-relative or rooted-non-absolute baseline paths are not allowed.")
    is_rel = not p.is_absolute()
    target = (ws / p) if is_rel else p
    if target.is_symlink():
        raise SafetyRefusalError("unsafe_baseline_path", "Baseline path must not be a symlink.")
    ws_res = ws.resolve()
    if is_rel:
        cur = ws
        for part in p.parts:
            cur = cur / part
            if cur.is_symlink():
                raise SafetyRefusalError("unsafe_baseline_path", "Baseline path traverses a symlink inside workspace.")
        try:
            target.resolve(strict=False).relative_to(ws_res)
        except ValueError as exc:
            raise SafetyRefusalError("unsafe_baseline_path", "Relative baseline path must stay inside the workspace.") from exc
    else:
        probe = target
        while probe != Path(probe.anchor):
            if probe.is_symlink() and probe.parent != Path(probe.anchor):
                raise SafetyRefusalError("unsafe_baseline_path", "Absolute baseline path must not traverse a symlink.")
            probe = probe.parent
        # If targeting inside workspace, also enforce every workspace-relative segment has no symlink.
        for ws_cand in (ws, ws_res):
            if target.is_relative_to(ws_cand):
                cur = ws_cand
                for part in target.relative_to(ws_cand).parts:
                    cur = cur / part
                    if cur.is_symlink():
                        raise SafetyRefusalError("unsafe_baseline_path", "Baseline path traverses a symlink inside workspace.")
    if for_write:
        if target.exists() and target.is_dir():
            raise SafetyRefusalError("unsafe_baseline_path", "Baseline output path cannot be a directory.")
    else:
        if not target.is_file():
            raise SafetyRefusalError("invalid_baseline", f"Baseline file not found: {raw}")
    return target


def _load_doctor_baseline(path: Path) -> set[str]:
    try:
        st = path.stat()
        if st.st_size > _MAX_BASELINE_BYTES:
            raise SafetyRefusalError("invalid_baseline", "Doctor baseline file exceeds maximum allowed size.")
        raw = json.loads(path.read_text(encoding="utf-8"))
    except SafetyRefusalError:
        raise
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise SafetyRefusalError("invalid_baseline", "Failed to read or parse doctor baseline JSON.") from exc
    if not isinstance(raw, dict) or not isinstance(raw.get("fingerprints"), list):
        raise SafetyRefusalError("invalid_baseline", "Doctor baseline JSON must contain a 'fingerprints' list.")
    fps: set[str] = set()
    for entry in raw["fingerprints"]:
        if isinstance(entry, str) and _SHA256_HEX_RE.fullmatch(entry):
            fps.add(entry)
        elif isinstance(entry, dict) and isinstance(entry.get("fingerprint"), str) and _SHA256_HEX_RE.fullmatch(entry["fingerprint"]):
            fps.add(entry["fingerprint"])
        else:
            raise SafetyRefusalError("invalid_baseline", "Doctor baseline contains an invalid SHA-256 fingerprint entry.")
    return fps


def _write_doctor_baseline(path: Path, findings: list[dict[str, Any]]) -> int:
    entries: dict[str, dict[str, str]] = {}
    for f in findings:
        fp = _doctor_finding_fingerprint(f)
        entries[fp] = {
            "fingerprint": fp,
            "code": str(f.get("code", "")),
            "severity": str(f.get("severity", "")),
            "path": str(f.get("path", "")).replace("\\", "/"),
        }
    ordered = sorted(entries.values(), key=lambda e: (e["code"], e["path"], e["fingerprint"]))
    doc = {
        "schema_version": SCHEMA_VERSION,
        "tool": "agent-skills-setup",
        "fingerprints": ordered,
    }
    data = (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    atomic_write_bytes(path, data, mode=0o644)
    return len(ordered)


def _parse_ignore_codes(raw_values: list[str] | None) -> set[str]:
    codes: set[str] = set()
    for raw in raw_values or []:
        for tok in raw.split(","):
            t = tok.strip()
            if t:
                codes.add(t)
    return codes


def cmd_doctor(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    _require_nonempty_csv(args.profiles, code="invalid_profiles", message="Specify one or more profile names or 'all' for --profiles.")
    ws, home = _resolve_ws_home(args)
    scope = args.scope
    raw_p = (args.profiles or "all").strip()
    target_profiles = list(CANONICAL_PROFILES) if raw_p.lower() == "all" else list(dict.fromkeys(resolve_profile(x) for x in raw_p.split(",") if x.strip()))
    findings: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, str, str, str]] = set()

    def _add(finding: dict[str, Any]) -> None:
        key = _doctor_add_finding_key(finding)
        if key not in seen_keys:
            seen_keys.add(key)
            findings.append(finding)

    # (a) git_tracked_secret
    tracked_files: list[Path] = []
    if (ws / ".git").exists():
        try:
            proc = subprocess.run(
                ["git", "ls-files", "-z"],
                cwd=str(ws),
                capture_output=True,
                text=False,
                timeout=10,
                check=False,
            )
            if proc.returncode == 0:
                for raw_p in proc.stdout.split(b"\x00"):
                    if not raw_p:
                        continue
                    rel_s = raw_p.decode("utf-8", errors="surrogateescape")
                    cand = ws / rel_s
                    if cand.is_file():
                        tracked_files.append(cand)
        except OSError:
            pass
    for tf in tracked_files[:512]:
        is_sec = _doctor_is_secret_bearing_file(tf)
        if not is_sec and tf.suffix.lower() in (".json", ".jsonc", ".toml", ".yaml", ".yml"):
            try:
                txt = tf.read_text(encoding="utf-8", errors="ignore")[:4096]
                is_sec = bool(SECRET_VALUE_RE.search(txt) or INLINE_SECRET_RE.search(txt))
            except OSError:
                is_sec = False
        if is_sec:
            try:
                dig = sha256_bytes(tf.read_bytes())[:8]
            except OSError:
                dig = sha256_prefix(str(tf))
            _add({
                "code": "git_tracked_secret",
                "severity": "error",
                "path": _doctor_rel_path(tf, ws, home),
                "digest_prefix": dig,
            })

    # (b) broken_symlink, (c) malformed_config, (d) invalid_skill, (e) permissive_secret_file
    active_profiles: list[str] = []
    for prof in target_profiles:
        pp = get_profile_paths(prof, ws, home)
        dirs_to_scan: list[Path] = []
        files_to_check: list[Path] = []
        skill_dirs: list[Path] = []
        if scope in ("project", "all"):
            for d in (pp.proj_skills, pp.proj_rules, pp.proj_cmds, pp.proj_agents, pp.proj_hooks):
                if d is not None:
                    dirs_to_scan.append(d)
            if pp.proj_skills is not None:
                skill_dirs.append(pp.proj_skills)
            if pp.proj_mcp is not None:
                files_to_check.append(pp.proj_mcp)
            if pp.proj_hooks is not None:
                files_to_check.append(pp.proj_hooks)
        if scope in ("user", "all"):
            for d in (pp.user_skills, pp.user_rules, pp.user_cmds, pp.user_agents, pp.user_hooks):
                if d is not None:
                    dirs_to_scan.append(d)
            if pp.user_skills is not None:
                skill_dirs.append(pp.user_skills)
            if pp.user_mcp is not None:
                files_to_check.append(pp.user_mcp)
            if pp.user_hooks is not None:
                files_to_check.append(pp.user_hooks)
        local_findings: list[dict[str, Any]] = []
        for d in dirs_to_scan:
            _doctor_scan_broken_symlinks(d, ws, home, local_findings)
        for f in files_to_check:
            _doctor_check_malformed_config(f, ws, home, local_findings)
        _doctor_check_dangerous_permissions_and_hooks(prof, pp, ws, home, scope, local_findings)
        for lf in local_findings:
            _add(lf)
        for sdir in skill_dirs:
            if not sdir.is_dir():
                continue
            try:
                subdirs = sorted(sdir.iterdir())
            except OSError:
                continue
            for sub in subdirs[:128]:
                if sub.name.startswith(".") or not sub.is_dir():
                    continue
                skill_md = sub / "SKILL.md"
                if not skill_md.is_file() or not _doctor_has_frontmatter_name_desc(skill_md):
                    _add({
                        "code": "invalid_skill",
                        "severity": "warning",
                        "profile": prof,
                        "path": _doctor_rel_path(sub, ws, home),
                    })
        try:
            inv = discover_profile(prof, ws, home, scope, set(ALL_CATEGORIES))
        except (json.JSONDecodeError, tomllib.TOMLDecodeError, UnicodeDecodeError, ValueError, SafetyRefusalError):
            inv = None
        if inv is not None:
            if inv.has_any():
                active_profiles.append(inv.profile)
            for rule in inv.rules:
                if rule.source_path and rule.source_path.is_file():
                    rroot = pp.contained_root(rule.source_path, rule.scope, ws, home)
                    _doctor_check_hidden_unicode_file(rule.source_path, rroot, inv.profile, ws, home, _add)
            for skill in inv.skills:
                sk_md = skill.directory / "SKILL.md"
                if sk_md.is_file():
                    sroot = skill.auth_root or pp.contained_root(sk_md, skill.scope, ws, home)
                    _doctor_check_hidden_unicode_file(sk_md, sroot, inv.profile, ws, home, _add)
            for mcp_scope in ("project", "user"):
                mcp_path = pp.proj_mcp if mcp_scope == "project" else pp.user_mcp
                if mcp_path is None or not mcp_path.is_file():
                    continue
                rel_mcp = _doctor_rel_path(mcp_path, ws, home)
                for srv in inv.mcp_servers.get(mcp_scope, []):
                    if srv.transport != "stdio":
                        continue
                    cmd_str = " ".join([srv.command, *srv.args]).strip()
                    mcp_pipe_hits: list[dict[str, Any]] = []
                    _doctor_emit_remote_shell_pipes(
                        _detect_remote_shell_pipe(cmd_str),
                        prof=inv.profile,
                        path=mcp_path,
                        ws=ws,
                        home=home,
                        findings=mcp_pipe_hits,
                        server=srv.name,
                    )
                    for mph in mcp_pipe_hits:
                        _add(mph)
                    for unpinned in _extract_unpinned_mcp_packages(srv.command, srv.args):
                        _add({
                            "code": "unpinned_package_exec",
                            "severity": "warning",
                            "profile": inv.profile,
                            "path": rel_mcp,
                            "server": srv.name,
                            "package": unpinned,
                            "message": f"MCP server '{srv.name}' invokes unpinned dynamic package '{unpinned}'.",
                            "hint": "Pin an exact version (e.g. pkg@1.2.3 or pkg==1.2.3) to avoid supply-chain rug pulls.",
                        })
            for ef in inv.env_files:
                if os.name != "nt" and ef.path.is_file() and _doctor_is_secret_bearing_file(ef.path):
                    try:
                        mode = stat.S_IMODE(ef.path.stat().st_mode)
                    except OSError:
                        continue
                    if mode & 0o077:
                        _add({
                            "code": "permissive_secret_file",
                            "severity": "warning",
                            "profile": inv.profile,
                            "path": _doctor_rel_path(ef.path, ws, home),
                            "mode": oct(mode),
                        })
        elif any(p.exists() for p in files_to_check):
            active_profiles.append(prof)

    # Also check workspace root .env* for permissive_secret_file
    if os.name != "nt" and ws.is_dir():
        try:
            ws_entries = sorted(ws.iterdir())
        except OSError:
            ws_entries = []
        for entry in ws_entries[:128]:
            if entry.is_file() and _doctor_is_secret_bearing_file(entry):
                try:
                    mode = stat.S_IMODE(entry.stat().st_mode)
                except OSError:
                    continue
                if mode & 0o077:
                    _add({
                        "code": "permissive_secret_file",
                        "severity": "warning",
                        "path": _doctor_rel_path(entry, ws, home),
                        "mode": oct(mode),
                    })

    # Check workspace .vscode/tasks.json for remote download-and-execute shell pipes
    if scope in ("project", "all"):
        vscode_tasks = ws / ".vscode" / "tasks.json"
        if _is_contained_non_symlink(vscode_tasks, ws):
            tasks_data = _load_json_dict_readonly(vscode_tasks, ws)
            if tasks_data:
                task_hits: list[dict[str, Any]] = []
                _doctor_emit_remote_shell_pipes(
                    _scan_obj_for_remote_shell_pipe(tasks_data),
                    prof="vscode",
                    path=vscode_tasks,
                    ws=ws,
                    home=home,
                    findings=task_hits,
                )
                for th in task_hits:
                    _add(th)

    # (f) multi_ide_drift_hint
    unique_active = sorted(dict.fromkeys(active_profiles))
    if len(unique_active) >= 2:
        p1, p2 = unique_active[0], unique_active[1]
        _add({
            "code": "multi_ide_drift_hint",
            "severity": "info",
            "profiles": unique_active,
            "suggestion": f"diff --source {p1} --target {p2}",
        })

    # Apply --ignore-code and --baseline filters (and optional --write-baseline)
    ignore_codes = _parse_ignore_codes(getattr(args, "ignore_code", None))
    suppressed_count = 0
    if ignore_codes:
        filtered: list[dict[str, Any]] = []
        for f in findings:
            if str(f.get("code", "")) in ignore_codes:
                suppressed_count += 1
            else:
                filtered.append(f)
        findings = filtered

    write_baseline_raw = getattr(args, "write_baseline", None)
    baseline_written: str | None = None
    if write_baseline_raw:
        wb_path = _resolve_baseline_path(write_baseline_raw, ws, for_write=True)
        _write_doctor_baseline(wb_path, findings)
        baseline_written = _doctor_rel_path(wb_path, ws, home)

    baseline_raw = getattr(args, "baseline", None)
    baselined_count = 0
    if baseline_raw:
        bl_path = _resolve_baseline_path(baseline_raw, ws, for_write=False)
        baseline_fps = _load_doctor_baseline(bl_path)
        remaining: list[dict[str, Any]] = []
        for f in findings:
            if _doctor_finding_fingerprint(f) in baseline_fps:
                baselined_count += 1
            else:
                remaining.append(f)
        findings = remaining

    counts = {
        "error": sum(1 for f in findings if f.get("severity") == "error"),
        "warning": sum(1 for f in findings if f.get("severity") == "warning"),
        "info": sum(1 for f in findings if f.get("severity") == "info"),
    }
    fail_on = getattr(args, "fail_on", None)
    fail_on_issues = bool(getattr(args, "fail_on_issues", False))
    if fail_on == "warning":
        should_fail = (counts["error"] + counts["warning"]) > 0
    elif fail_on == "error" or fail_on_issues:
        should_fail = counts["error"] > 0
    else:
        should_fail = False

    healthy = (counts["error"] + counts["warning"]) == 0 if fail_on == "warning" else counts["error"] == 0
    payload: dict[str, Any] = {
        "ok": True,
        "subcommand": "doctor",
        "schema_version": SCHEMA_VERSION,
        "workspace": str(ws),
        "home": str(home),
        "scope": scope,
        "profiles_checked": len(target_profiles),
        "active_profiles": unique_active,
        "healthy": healthy,
        "counts": counts,
        "suppressed_count": suppressed_count,
        "baselined_count": baselined_count,
        "findings": ([] if getattr(args, "summary", False) else findings),
        "findings_total": len(findings),
    }
    if baseline_written is not None:
        payload["baseline_written"] = baseline_written
    code = 4 if should_fail else 0
    return payload, code


def cmd_inspect(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    if getattr(args, "list_profiles", False):
        return _list_profiles_payload("inspect"), 0
    _require_nonempty_csv(args.profiles, code="invalid_profiles", message="Specify one or more profile names or 'all' for --profiles.")
    _require_nonempty_csv(args.categories, code="invalid_categories", message="Specify one or more category names or 'all' for --categories.")
    ws, home = _resolve_ws_home(args)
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
        counts = {"instructions": len(inv.rules), "skills": len(inv.skills), "mcp": len(mcp_items), "env_secrets": len(inv.env_files), **other_counts, "excluded": len(inv.excluded)}
        for k, v in counts.items():
            if k != "excluded":
                totals_by_cat[k] = totals_by_cat.get(k, 0) + v
        if getattr(args, "summary", False):
            secret_keys = [
                *[f"mcp:{m['name']}:{s['name']}" for m in mcp_items for s in m["secrets"]],
                *[f"env:{e.name}:{s['name']}" for e in inv.env_files for s in e.secrets],
                *[f"{d.category}:{d.name}:{s['name']}" for d in inv.doc_items for s in d.secrets],
            ]
            profiles_out.append({"profile": inv.profile, "counts": counts, "secret_keys": secret_keys})
            continue
        other_items = [
            {
                "category": d.category, "name": d.name, "scope": d.scope, "source": logical_path_str(d.path, ws, home),
                **({"subkind": d.subkind} if d.subkind else {}),
                **({"has_secrets": True, "secrets": d.secrets} if d.secrets else {}),
            }
            for d in inv.doc_items
        ]
        profiles_out.append({
            "profile": inv.profile, "counts": counts,
            "instructions": [{"id": r.slug, "scope": r.scope, "kind": r.kind, "globs": r.globs, "source": logical_path_str(r.source_path, ws, home)} for r in inv.rules],
            "skills": [{"name": s.name, "scope": s.scope, "sha256_prefix": s.digest[:8], "source": logical_path_str(s.directory, ws, home)} for s in inv.skills],
            "mcp": mcp_items, "other_items": other_items,
            "env_secrets": [{"file": e.name, "scope": e.scope, "has_secrets": bool(e.secrets), "secrets": e.secrets} for e in inv.env_files],
            "excluded": inv.excluded,
        })
    return {"ok": True, "command": "inspect", "version": SCHEMA_VERSION, "scope": args.scope, "totals": {"profiles": len(profiles_out), "by_category": totals_by_cat}, "profiles": profiles_out}, 0


_CANONICAL_HOOK_EVENT_MAP: dict[str, list[str]] = {
    "PreToolUse": ["beforeShellExecution", "beforeMCPExecution", "PreToolUse"],
    "PostToolUse": ["afterFileEdit", "afterShellExecution", "PostToolUse"],
    "Stop": ["stop", "Stop"],
    "SessionStart": ["SessionStart", "sessionStart"],
    "UserPromptSubmit": ["beforeSubmitPrompt", "UserPromptSubmit"],
}
_HOOK_PROFILES_WITH_PREVIEW = frozenset({"claude-code", "cursor", "antigravity", "kiro"})
