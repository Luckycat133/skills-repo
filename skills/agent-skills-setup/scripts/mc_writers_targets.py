from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    BEARER_LITERAL_RE = BackupManager = CLAUDE_STRIP_SETTINGS_KEYS = CODEX_STRIP_SETTINGS_KEYS = D = DiscoveredRule = None
    DiscoveredSkill = HEADER_LITERAL_RE = HEADER_SECRET_KEYS = IMPORT_NON_PORTABLE_SETTINGS_KEYS = INLINE_SECRET_RE = NormalizedMcp = None
    PY_ENV_LOOKUP_RE = ProfilePaths = SCRIPT_SECRET_ASSIGN_RE = SECRET_VALUE_RE = SENSITIVE_KEY_RE = SafetyRefusalError = None
    UnrepresentableMcpServer = _ZED_PROJECT_INSTRUCTIONS = _double_newline_sep = _ensure_private_if_needed = _handoff = _iter_skill_files = None
    _json_utf8_bytes = _locked_target_file = _looks_like_placeholder = _mc = _scan_and_redact_dict_secrets = act = None
    atomic_write_bytes = get_nested_dict = git_path_status = load_jsonc = merge_markdown_section = normalize_mcp_entry = None
    parse_dotenv_secrets = parse_frontmatter = render_codex_toml_server_block = render_frontmatter = rule_deferral = serialize_mcp_for_json_style = None
    set_nested_dict = slugify = split_key_path = validate_contained = warn_err = None

import json
import os
import re
import stat
import tomllib
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

def _w():
    import mc_writers as w
    return w

def _vscode_doc_suffixes() -> dict[str, str]:
    mc = _mc()
    if mc is not None and hasattr(mc, "_VSCODE_DOC_SUFFIXES"):
        val = getattr(mc, "_VSCODE_DOC_SUFFIXES")
        if isinstance(val, dict):
            return val
    return {"commands": ".prompt.md", "agents": ".agent.md", "workflows": ".md"}


@dataclass
class _WriteCtx:
    backups: BackupManager
    warnings: list[dict[str, Any]]
    dry_run: bool
    allow_git_tracked_secrets: bool = False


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
        _ensure_private_if_needed(dst, has_secrets=has_secrets, executable=executable, dry_run=dry_run)
        return None
    bpath = backups.backup_if_exists(dst)
    mode = (0o700 if executable else 0o600) if has_secrets else (0o755 if executable else 0o644)
    atomic_write_bytes(dst, data, mode=mode, private_parent=(private_parent or has_secrets), dry_run=dry_run)
    return bpath


def _write_or_compare_text_rule(
    rule_slug: str, dst: Path, rendered: str, *, auth_root: Path,
    backups: BackupManager, warnings: list[dict[str, Any]], dry_run: bool,
    allow_git_tracked_secrets: bool = False, note: str | None = None,
) -> dict[str, Any]:
    data = rendered.encode("utf-8")
    has_sec = _payload_has_secrets(data)
    if dst.exists():
        if not dst.is_file():
            return act("instructions", rule_slug, "conflict", dst, reason="destination_is_directory")
        if dst.read_text(encoding="utf-8").strip() == rendered.strip():
            _ensure_private_if_needed(dst, has_secrets=has_sec, dry_run=dry_run)
            return act("instructions", rule_slug, "noop", dst)
        return act("instructions", rule_slug, "conflict", dst)
    write_managed_file(
        dst, data, has_secrets=has_sec, allow_git_tracked_secrets=allow_git_tracked_secrets,
        auth_root=auth_root, backups=backups, warnings=warnings, dry_run=dry_run,
    )
    return act("instructions", rule_slug, "migrated", dst, note=note)


def _merge_section_into_target_doc(
    cat: str, item_id: str, dst: Path, section_id: str, section_body: str, *, auth_root: Path,
    backups: BackupManager, warnings: list[dict[str, Any]], dry_run: bool,
    allow_git_tracked_secrets: bool = False, conflict_reason: str | None = None, note: str | None = None,
) -> dict[str, Any]:
    if dst.exists() and not dst.is_file():
        return act(cat, item_id, "conflict", dst, reason="destination_is_directory")
    existing = dst.read_text(encoding="utf-8") if dst.exists() else ""
    merged, status = merge_markdown_section(existing, section_id, section_body)
    if status == "conflict":
        return act(cat, item_id, "conflict", dst, reason=conflict_reason)
    data = merged.encode("utf-8")
    has_sec = _payload_has_secrets(data)
    if status == "added":
        write_managed_file(
            dst, data, has_secrets=has_sec, allow_git_tracked_secrets=allow_git_tracked_secrets,
            auth_root=auth_root, backups=backups, warnings=warnings, dry_run=dry_run,
        )
    elif status == "noop":
        _ensure_private_if_needed(dst, has_secrets=has_sec, dry_run=dry_run)
    return act(cat, item_id, "noop" if status == "noop" else "migrated", dst, note=note)


def _write_or_compare_target_bytes(
    cat: str, item_id: str, dst: Path, data: bytes, *, auth_root: Path, ctx: _WriteCtx,
    src_path: Path | None = None, has_secrets: bool = False, report_has_secrets: bool = False,
    executable: bool = False, check_exec_mode: bool = False, conflict_reason: str | None = None, note: str | None = None,
) -> dict[str, Any]:
    sec_kw = {"has_secrets": has_secrets} if report_has_secrets else {}
    if src_path is not None and dst.resolve(strict=False) == src_path.resolve(strict=False):
        _ensure_private_if_needed(dst, has_secrets=has_secrets, executable=executable, dry_run=ctx.dry_run)
        return act(cat, item_id, "noop", dst, **sec_kw)
    if dst.exists():
        same = dst.is_file() and dst.read_bytes() == data
        mode_ok = (not check_exec_mode) or os.name == "nt" or (bool(dst.stat().st_mode & stat.S_IXUSR) == executable)
        if same and mode_ok:
            _ensure_private_if_needed(dst, has_secrets=has_secrets, executable=executable, dry_run=ctx.dry_run)
            return act(cat, item_id, "noop", dst, **sec_kw)
        return act(cat, item_id, "conflict", dst, reason="destination_is_directory" if dst.is_dir() else conflict_reason)
    write_managed_file(
        dst, data, has_secrets=has_secrets, executable=executable,
        allow_git_tracked_secrets=ctx.allow_git_tracked_secrets, auth_root=auth_root,
        backups=ctx.backups, warnings=ctx.warnings, dry_run=ctx.dry_run,
    )
    return act(cat, item_id, "migrated", dst, note=note, **sec_kw)


def _build_glob_rule_meta(style: str, rule: DiscoveredRule) -> tuple[str, dict[str, Any]]:
    gval: Any = rule.globs[0] if len(rule.globs) == 1 else ", ".join(rule.globs)
    joined = ", ".join(rule.globs)
    table: dict[str, tuple[str, dict[str, Any]]] = {
        "paths": (".md", {"paths": rule.globs}),
        "apply_to": (".instructions.md", {"applyTo": joined}),
        "globs_mdc": (".mdc", {"globs": gval, "alwaysApply": False}),
        "globs_md": (".md", {"globs": gval, "alwaysApply": False}),
        "kiro_filematch": (".md", {"inclusion": "fileMatch", "fileMatchPattern": gval}),
        "trigger_glob": (".md", {"trigger": "glob", "globs": joined, **({"description": rule.description} if rule.description else {})}),
    }
    return table[style]


def _build_model_rule_meta(style: str, rule: DiscoveredRule, tp: str) -> tuple[str, dict[str, Any]]:
    desc = rule.description or f"Rule {rule.slug}"
    table: dict[str, tuple[str, dict[str, Any]]] = {
        "desc_mdc": (".mdc", {"description": rule.description, "alwaysApply": False}),
        "desc_md": (".md", {"description": desc, "alwaysApply": False}),
        "trigger_model": (".md", {"trigger": "model_decision", "description": desc if tp == "antigravity" else rule.description}),
        "kiro_auto": (".md", {"inclusion": "auto", "description": desc}),
    }
    return table[style]


def apply_rule_to_target(
    rule: DiscoveredRule, tpp: ProfilePaths, *, workspace: Path, home: Path | None = None,
    allow_broaden_scope: bool, redact_secrets: bool = False, allow_git_tracked_secrets: bool = False,
    backups: BackupManager, warnings: list[dict[str, Any]], dry_run: bool,
) -> dict[str, Any]:
    tp, is_p = tpp.profile, rule.scope == "project"
    if reason := rule_deferral(rule):
        return act("instructions", rule.slug, "deferred", reason=reason)

    target_root = partial(tpp.validated_target_root, scope=rule.scope, workspace=workspace, home=home or workspace, kind="rule")
    write_rule = partial(_write_or_compare_text_rule, rule.slug, backups=backups, warnings=warnings, dry_run=dry_run, allow_git_tracked_secrets=allow_git_tracked_secrets)
    merge_doc = partial(_merge_section_into_target_doc, "instructions", rule.slug, backups=backups, warnings=warnings, dry_run=dry_run, allow_git_tracked_secrets=allow_git_tracked_secrets)
    rdir = tpp.proj_rules if is_p else tpp.user_rules
    ddoc = tpp.proj_doc if is_p else tpp.user_doc
    sdir = tpp.proj_skills if is_p else tpp.user_skills

    rule_body = _redact_document_text(rule.body) if redact_secrets else rule.body
    if tp == "zed" and is_p and (rule.kind == "always_on" or (rule.kind == "glob_scoped" and allow_broaden_scope)):
        first = _ZED_PROJECT_INSTRUCTIONS.index("AGENTS.md")
        if sh := [n for n in _ZED_PROJECT_INSTRUCTIONS[:first] if (workspace / n).is_file()]:
            warnings.append({"code": "zed_first_match_shadow_check", "profile": "zed", "present_files": sh, "message": f"Native Zed selects {sh[0]} before AGENTS.md; shadowing files are unchanged."})

    if rule.kind == "always_on":
        dst = (ddoc.parent / "AGENTS.override.md") if (tp == "codex" and rule.is_override and ddoc is not None) else ddoc
        if dst is None:
            if rdir is None:
                return act("instructions", rule.slug, "deferred", reason="no_target_rule_surface")
            root = target_root(rdir)
            if is_p and tp == "cline" and rdir.is_file():
                return merge_doc(rdir, rule.slug, rule_body, auth_root=root)
            dst = rdir / f"{rule.slug}.md"
            return write_rule(dst, rule_body.strip() + "\n", auth_root=target_root(dst))
        root = target_root(dst)
        if dst.resolve(strict=False) == rule.source_path.resolve(strict=False):
            _ensure_private_if_needed(dst, has_secrets=_payload_has_secrets(rule_body.encode("utf-8")), dry_run=dry_run)
            return act("instructions", rule.slug, "noop", dst)
        return merge_doc(dst, rule.slug, rule_body, auth_root=root, conflict_reason="divergent_section_with_same_id")

    if rule.kind == "glob_scoped":
        glob_blocked_user = not is_p and tpp.user_rules_always_apply
        if tpp.rule_glob_style and rdir and not glob_blocked_user:
            ext, meta = _build_glob_rule_meta(tpp.rule_glob_style, rule)
            dst = rdir / f"{rule.slug}{ext}"
            return write_rule(dst, render_frontmatter(meta, rule_body), auth_root=target_root(dst), note="Converted glob-scoped rule; activation timing is host-specific")
        if allow_broaden_scope and ddoc is not None:
            return merge_doc(ddoc, rule.slug, f"> Scoped guideline (`{', '.join(rule.globs)}`)\n\n{rule_body.strip()}\n", auth_root=target_root(ddoc), note="Broadened glob rule (--allow-broaden-scope)")
        reason = f"{tp.split('-')[0]}_user_rules_always_apply_cannot_scope_globs" if glob_blocked_user else f"{tp} lacks verified file-glob rule frontmatter; handed off instead of widening scope"
        return _handoff(
            "instructions", rule.slug, src_profile=rule.source_profile, dst_profile=tp,
            src_path=rule.source_path, intended_target=(rdir / f"{rule.slug}.md") if rdir else ddoc, reason=reason,
            guidance=f"Read references/products/{tp}.md and references/instructions.md; adapt glob pattern {rule.globs} manually (or convert into an on-demand Skill) without widening into unconditional rules unless intended.",
            has_secrets=_payload_has_secrets(rule_body.encode("utf-8")),
        )

    if rule.kind == "model_selected":
        desc = rule.description or f"Rule {rule.slug}"
        if tpp.rule_model_style and rdir:
            ext, meta = _build_model_rule_meta(tpp.rule_model_style, rule, tp)
            dst, rendered = rdir / f"{rule.slug}{ext}", render_frontmatter(meta, rule_body)
        elif sdir is not None:
            dst, rendered = sdir / rule.slug / "SKILL.md", render_frontmatter({"name": rule.slug, "description": desc}, rule_body)
        else:
            return act("instructions", rule.slug, "deferred", reason="no_on_demand_surface")
        return write_rule(dst, rendered, auth_root=target_root(dst), note="Converted model-selected rule to on-demand surface")

    manual_style = tpp.rule_manual_style
    if manual_style in ("kiro_manual", "trigger_manual") and rdir:
        meta = {"inclusion": "manual"} if manual_style == "kiro_manual" else {"trigger": "manual", **({"description": rule.description} if rule.description else {})}
        dst = rdir / f"{rule.slug}.md"
        return write_rule(dst, render_frontmatter(meta, rule_body), auth_root=target_root(dst), note=f"Mapped manual rule via {manual_style}")
    if manual_style == "manual_skill" and sdir is not None:
        dst = sdir / rule.slug / "SKILL.md"
        rendered = render_frontmatter({"name": rule.slug, "description": f"Manual workflow /{rule.slug} (explicit invocation only).", "disable-model-invocation": True}, rule_body)
        return write_rule(dst, rendered, auth_root=target_root(dst), note="Converted manual rule to manual-only Skill (disable-model-invocation: true)")
    if (cdir := (tpp.proj_cmds if is_p else tpp.user_cmds)) is not None and tp != "gemini-cli":
        dst = cdir / f"{rule.slug}{_vscode_doc_suffixes()['commands'] if tp == 'vscode' else '.md'}"
        return write_rule(dst, rule_body.strip() + "\n", auth_root=target_root(dst), note="Converted manual rule to explicit command/prompt")
    return _handoff(
        "instructions", rule.slug, src_profile=rule.source_profile, dst_profile=tp,
        src_path=rule.source_path, intended_target=rdir,
        reason=f"{tp} lacks verified manual-only rule flag; handed off instead of making always-on",
        guidance=f"Read references/products/{tp}.md and references/instructions.md; rewrite as an explicit slash command or manual-only Skill rather than placing in {tp} always-on rules.",
        has_secrets=_payload_has_secrets(rule_body.encode("utf-8")),
    )


def _payload_has_secrets(data: bytes) -> bool:
    return _document_text_has_secrets(data.decode("utf-8", errors="replace"))


def _resource_contains_secrets(content: bytes) -> bool:
    text = content.decode("utf-8", errors="replace")
    return bool(parse_dotenv_secrets(text)[1]) or _document_text_has_secrets(text)


def _redact_resource(content: bytes) -> bytes:
    text = content.decode("utf-8", errors="surrogateescape")
    redacted, _ = parse_dotenv_secrets(text, redact=True)
    return _redact_document_text(redacted).encode("utf-8", errors="surrogateescape")


def _prepare_resource_bytes(content: bytes, redact_secrets: bool) -> tuple[bytes, bool, bool]:
    raw_sec = _resource_contains_secrets(content)
    out = _redact_resource(content) if (redact_secrets and raw_sec) else content
    return out, raw_sec, (_resource_contains_secrets(out) if (redact_secrets and raw_sec) else raw_sec)


def _prepare_json_or_resource_bytes(content: bytes, redact_secrets: bool) -> tuple[bytes, bool]:
    """Scan and optionally redact JSON/JSONC dicts or generic text/binary resources."""
    try:
        parsed = load_jsonc(content.decode("utf-8"))
    except Exception:
        parsed = None
    if isinstance(parsed, dict):
        work_doc: Any = parsed
        if redact_secrets:
            work_doc, _ = _scan_and_redact_dict_secrets(work_doc, redact=True)
            out_bytes = _json_utf8_bytes(work_doc)
            out_bytes, _, text_sec = _prepare_resource_bytes(out_bytes, True)
            _, sec_after = _scan_and_redact_dict_secrets(work_doc, redact=False)
            return out_bytes, bool(sec_after) or _document_has_secrets(work_doc) or text_sec
        _, sec_found = _scan_and_redact_dict_secrets(work_doc, redact=False)
        return content, bool(sec_found) or _document_has_secrets(work_doc) or _resource_contains_secrets(content)
    out_bytes, _, has_sec = _prepare_resource_bytes(content, redact_secrets)
    return out_bytes, has_sec


def _first_summary_line(body: str, fallback: str) -> str:
    cand = next((ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")), "")
    if not cand:
        cand = next((ln.lstrip("# ").strip() for ln in body.splitlines() if ln.strip()), "")
    return cand[:160].strip() if cand else fallback


ANTIGRAVITY_BUILTIN_AGENTS = frozenset({"self", "browser", "research", "image-generator"})
CLAUDE_TO_ANTIGRAVITY_TOOLS: dict[str, list[str]] = {
    "Read": ["read_file"], "Glob": ["read_file"], "Grep": ["read_file"],
    "Edit": ["edit_file"], "MultiEdit": ["edit_file"], "Write": ["write_file"],
    "Bash": ["run_command", "manage_task"], "WebSearch": ["search_web"], "WebFetch": ["search_web"],
}
ANTIGRAVITY_TO_CLAUDE_TOOLS: dict[str, list[str]] = {
    "read_file": ["Read"], "view_file": ["Read"], "grep_search": ["Grep"], "find_by_name": ["Glob"],
    "edit_file": ["Edit"], "replace_file_content": ["Edit"], "multi_replace_file_content": ["Edit"],
    "write_file": ["Write"], "write_to_file": ["Write"], "run_command": ["Bash"],
    "search_web": ["WebSearch"], "read_url_content": ["WebFetch"],
}
AGENT_UNREPRESENTABLE_KEYS = frozenset({
    "isolation", "permissionMode", "context", "disallowedTools", "maxTurns",
    "hooks", "mcpServers", "skills", "commandExecutionPolicy", "toolsSettings",
})


def _map_agent_tools(src_tools: list[str], mapping: dict[str, list[str]]) -> tuple[list[str], list[str]]:
    mapped, unmapped = [], []
    for tool in src_tools:
        if tool in mapping:
            mapped.extend(t for t in mapping[tool] if t not in mapped)
        else:
            unmapped.append(tool)
    return mapped, unmapped


def _translate_agent_markdown(doc_text: str, item_name: str, src_profile: str, dst_profile: str) -> tuple[str, list[str], list[str]]:
    meta, body = parse_frontmatter(doc_text)
    notes: list[str] = []
    lossy = [f"unrepresentable_agent_key:{k}" for k in sorted(AGENT_UNREPRESENTABLE_KEYS) if k in meta]
    stem = Path(item_name).parent.name if (Path(item_name).name == "agent.md" and "/" in item_name) else Path(item_name).stem
    name = str(meta.get("name") or stem).strip() or slugify(stem)
    desc = str(meta.get("description") or "").strip() or _first_summary_line(body, f"Subagent {name}")
    raw_tools = meta.get("tools")
    src_tools = (
        [str(x).strip() for x in raw_tools if str(x).strip()] if isinstance(raw_tools, list)
        else ([x.strip() for x in re.split(r"[,\s]+", raw_tools.strip()) if x.strip()] if isinstance(raw_tools, str) and raw_tools.strip() else [])
    )
    model = str(meta.get("model") or "").strip().lower()

    if dst_profile == "antigravity":
        if name in ANTIGRAVITY_BUILTIN_AGENTS:
            name = f"{src_profile.split('-')[0]}-{name}"
            notes.append(f"Prefixed agent name '{name}' to avoid Antigravity built-in collision")
        out_meta: dict[str, Any] = {"name": name, "description": desc, "subagent": True, "mainAgent": False}
        if src_profile == "claude-code":
            if not src_tools:
                out_meta["tools"] = ["read_file", "edit_file", "write_file", "run_command", "manage_task", "search_web"]
            else:
                mapped, unmapped = _map_agent_tools(src_tools, CLAUDE_TO_ANTIGRAVITY_TOOLS)
                out_meta["tools"] = mapped or ["read_file"]
                if unmapped:
                    lossy.append(f"unmapped_tools:{','.join(unmapped)}")
            if "haiku" in model or "opus" in model:
                out_meta["model"] = "flash" if "haiku" in model else "pro"
            if meta.get("color"):
                notes.append("Dropped Claude-specific color field")
        elif src_tools:
            out_meta["tools"] = src_tools
        return render_frontmatter(out_meta, body), notes, lossy

    out_meta = {"name": name, "description": desc}
    if dst_profile == "claude-code":
        if src_profile == "antigravity" and src_tools:
            mapped_c, unmapped_c = _map_agent_tools(src_tools, ANTIGRAVITY_TO_CLAUDE_TOOLS)
            if mapped_c:
                out_meta["tools"] = mapped_c
            if unmapped_c:
                lossy.append(f"unmapped_tools:{','.join(unmapped_c)}")
        elif src_tools:
            out_meta["tools"] = src_tools
        if model in ("flash", "pro"):
            out_meta["model"] = "haiku" if model == "flash" else "opus"
    elif meta.get("tools"):
        notes.append("Preserved agent prompt; verify tool names for target harness")
    return render_frontmatter(out_meta, body), notes, lossy


def _synthesize_skill_frontmatter(skill: DiscoveredSkill) -> tuple[bytes | None, list[str]]:
    if skill.meta.get("name") == skill.name and str(skill.meta.get("description") or "").strip():
        return None, []
    nm = {**skill.meta, "name": skill.name}
    if not str(nm.get("description") or "").strip():
        nm["description"] = _first_summary_line(skill.body, f"Skill {skill.name}")
    return render_frontmatter(nm, skill.body).encode("utf-8"), ["Synthesized SKILL.md frontmatter (name/description)"]


def _write_skill_to_directory(
    skill: DiscoveredSkill, dst_dir: Path, sroot: Path, *, alt_md: bytes | None, notes: list[str], auth_src: Path,
    allow_git_tracked_secrets: bool, backups: BackupManager, warnings: list[dict[str, Any]], dry_run: bool, redact_secrets: bool,
) -> dict[str, Any]:
    raw_files = dict(skill.verified_files) if skill.verified_files is not None else {rel: (p.read_bytes(), ex) for p, rel, ex in _iter_skill_files(skill.directory, auth_src, skill.name)}
    if alt_md is not None:
        sk_md = Path("SKILL.md")
        raw_files[sk_md] = (alt_md, raw_files.get(sk_md, (b"", False))[1])

    src_map: dict[Path, tuple[bytes, bool, bool]] = {}
    for rel, (content, executable) in raw_files.items():
        out_bytes, raw_sec, has_sec = _prepare_resource_bytes(content, redact_secrets)
        src_map[rel] = (out_bytes, executable, raw_sec or has_sec)

    if dst_dir.exists():
        if not dst_dir.is_dir():
            return act("skills", skill.name, "conflict", dst_dir, reason="destination_is_not_directory")
        dst_map: dict[Path, bytes] = {}
        for p in sorted(dst_dir.rglob("*")):
            validate_contained(p, sroot, "target_skill_resource")
            if p.is_file():
                dst_map[p.relative_to(dst_dir)] = p.read_bytes()
        if {k: v[0] for k, v in src_map.items()} == dst_map:
            for rel, (_, is_ex, priv) in src_map.items():
                _ensure_private_if_needed(dst_dir / rel, has_secrets=priv, executable=is_ex, dry_run=dry_run)
            return act("skills", skill.name, "noop", dst_dir)
        return act("skills", skill.name, "conflict", dst_dir, reason="existing_skill_has_different_content")

    for rel, (data, is_ex, priv) in src_map.items():
        write_managed_file(
            dst_dir / rel, data, has_secrets=priv, executable=is_ex,
            allow_git_tracked_secrets=allow_git_tracked_secrets, auth_root=sroot,
            backups=backups, warnings=warnings, dry_run=dry_run,
        )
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
        return any((SENSITIVE_KEY_RE.search(str(k)) and not _looks_like_placeholder(v)) or _document_has_secrets(v) for k, v in doc.items())
    if isinstance(doc, list):
        return any(_document_has_secrets(v) for v in doc)
    return bool(isinstance(doc, str) and doc.strip() and SECRET_VALUE_RE.search(doc) and not _looks_like_placeholder(doc))


def _document_text_has_secrets(text: str) -> bool:
    if INLINE_SECRET_RE.search(text) or BEARER_LITERAL_RE.search(text):
        return True
    for line in text.splitlines():
        if (m := HEADER_LITERAL_RE.match(line)) is not None and m.group(1).lower() in HEADER_SECRET_KEYS and not _looks_like_placeholder(m.group(2)):
            return True
        if (sm := SCRIPT_SECRET_ASSIGN_RE.match(line)) is not None:
            key, val = sm.group(2), sm.group(3)
            rest = line[sm.end(1):].rstrip()
            if SENSITIVE_KEY_RE.search(key) and not _looks_like_placeholder(val) and not PY_ENV_LOOKUP_RE.fullmatch(rest):
                return True
    return False


def _redact_document_text(text: str) -> str:
    out = BEARER_LITERAL_RE.sub("Bearer " + D + "{REDACTED_SECRET}", INLINE_SECRET_RE.sub(D + "{REDACTED_SECRET}", text))

    def _header(m: re.Match[str]) -> str:
        start = m.end(1)
        end = m.string.find("\n", start)
        rest = m.string[start:(None if end < 0 else end)].rstrip()
        unq_rest = rest[1:-1] if len(rest) >= 2 and rest[0] == rest[-1] and rest[0] in ('"', "'") else rest
        if _looks_like_placeholder(unq_rest) or PY_ENV_LOOKUP_RE.fullmatch(rest):
            return m.group(0)
        return m.group(1) + D + "{REDACTED_SECRET}"

    out = re.sub(
        r"(?im)^([ \t]*[\"\x27]?(?:authorization|proxy-authorization|x-api-key|api[-_]?key|"
        r"access[-_]?token|auth[-_]?token|token|secret|password|credential|cookie)"
        r"[\"\x27]?[ \t]*[:=][ \t]*[\"\x27]?)([^\"\x27\s,;]+)",
        _header, out,
    )

    def _script_assign(m: re.Match[str]) -> str:
        key, val = m.group(2), m.group(3)
        start = m.end(1)
        end = m.string.find("\n", start)
        rest = m.string[start:(None if end < 0 else end)].rstrip()
        if not SENSITIVE_KEY_RE.search(key) or _looks_like_placeholder(val) or PY_ENV_LOOKUP_RE.fullmatch(rest):
            return m.group(0)
        return m.group(1) + D + "{REDACTED_SECRET}"

    return SCRIPT_SECRET_ASSIGN_RE.sub(_script_assign, out)


def _strip_import_settings_keys(
    mapping: dict[str, Any],
    strip_keys: frozenset[str],
    *,
    item_name: str,
    warnings: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[str]]:
    stripped = sorted(k for k in mapping if k in strip_keys)
    cleaned = {k: v for k, v in mapping.items() if k not in strip_keys}
    if stripped:
        warnings.append({
            "code": "stripped_non_portable_settings_on_import",
            "item": item_name,
            "keys": stripped,
        })
    return cleaned, stripped


def _load_claude_settings_payload(
    raw_bytes: bytes,
    *,
    redact_secrets: bool,
    item_name: str = "settings.json",
    warnings: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any] | None, bool, bool]:
    parsed = load_jsonc(raw_bytes.decode("utf-8"))
    if not isinstance(parsed, dict):
        return None, False, False
    warn_list = warnings if warnings is not None else []
    cleaned, stripped = _strip_import_settings_keys(
        parsed,
        CLAUDE_STRIP_SETTINGS_KEYS | IMPORT_NON_PORTABLE_SETTINGS_KEYS,
        item_name=item_name,
        warnings=warn_list,
    )
    if not cleaned:
        return None, False, bool(stripped)
    if redact_secrets and isinstance(cleaned.get("env"), dict):
        cleaned = {**cleaned, "env": _scan_and_redact_dict_secrets(cleaned["env"], prefix="env", redact=True)[0]}
    _, sec_found = _scan_and_redact_dict_secrets(cleaned.get("env", {}), prefix="env", redact=False)
    return cleaned, bool(sec_found) or _document_has_secrets(cleaned), bool(stripped)


def _load_codex_settings_payload(
    raw_bytes: bytes,
    *,
    redact_secrets: bool,
    item_name: str = "config.toml",
    warnings: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], bool, bool]:
    parsed = tomllib.loads(raw_bytes.decode("utf-8"))
    warn_list = warnings if warnings is not None else []
    cleaned, stripped = _strip_import_settings_keys(
        parsed,
        CODEX_STRIP_SETTINGS_KEYS | IMPORT_NON_PORTABLE_SETTINGS_KEYS,
        item_name=item_name,
        warnings=warn_list,
    )
    if redact_secrets:
        cleaned, _ = _scan_and_redact_dict_secrets(cleaned, redact=True)
    _, sec_found = _scan_and_redact_dict_secrets(cleaned, redact=False)
    return cleaned, bool(sec_found) or _document_has_secrets(cleaned), bool(stripped)



def _compare_existing_mcp_server(srv: NormalizedMcp, existing_map: dict[str, NormalizedMcp], dst_path: Path, *, redact_secrets: bool) -> dict[str, Any] | None:
    if srv.name not in existing_map:
        return None
    hs, sl = srv.secret_summary()
    same = existing_map[srv.name].comparison_signature(redact_secrets=redact_secrets) == srv.comparison_signature(redact_secrets=redact_secrets)
    return act("mcp", srv.name, "noop" if same else "conflict", dst_path, reason=None if same else "existing_target_server_differs", has_secrets=hs and (not redact_secrets if same else True), secrets=sl)


def _apply_mcp_servers_toml(
    incoming: list[NormalizedMcp], *, dst_path: Path, dst_key_path: str,
    redact_secrets: bool, allow_git_tracked_secrets: bool, auth_root: Path | None,
    backups: BackupManager, warnings: list[dict[str, Any]], dry_run: bool,
) -> list[dict[str, Any]]:
    with _locked_target_file(dst_path, dry_run=dry_run):
        if not split_key_path(dst_key_path):
            raise SafetyRefusalError("invalid_mcp_key_path", "TOML MCP destination must name a table")
        ex_text = dst_path.read_text(encoding="utf-8") if dst_path.exists() else ""
        ex_doc = tomllib.loads(ex_text) if ex_text.strip() else {}
        raw_s = get_nested_dict(ex_doc, split_key_path(dst_key_path or "mcp_servers"))
        existing_map = {str(k): normalize_mcp_entry(str(k), v, "codex_toml") for k, v in raw_s.items() if isinstance(v, dict)}
        any_sec = any(es.secret_summary()[0] for es in existing_map.values()) or _document_has_secrets(ex_doc)
        results, blocks = [], []
        for srv in incoming:
            if existing_res := _compare_existing_mcp_server(srv, existing_map, dst_path, redact_secrets=redact_secrets):
                results.append(existing_res)
                continue
            hs, sl = srv.secret_summary()
            blk, notes, lit_out = render_codex_toml_server_block(srv, redact_secrets=redact_secrets, key_path=dst_key_path)
            if blk is None:
                results.append(act("mcp", srv.name, "deferred", dst_path, reason="; ".join(notes) or "unrepresentable_in_codex_toml", has_secrets=hs, secrets=sl))
                continue
            blocks.append(blk)
            any_sec = any_sec or lit_out
            results.append(act("mcp", srv.name, "migrated", dst_path, has_secrets=lit_out, secrets=sl, note="; ".join(notes) if notes else None))
        if blocks:
            sep = "" if not ex_text else _double_newline_sep(ex_text)
            final_toml = ex_text + sep + "\n".join(b.rstrip("\n") + "\n" for b in blocks)
            tomllib.loads(final_toml)
            write_managed_file(dst_path, final_toml.encode("utf-8"), has_secrets=any_sec, allow_git_tracked_secrets=allow_git_tracked_secrets, auth_root=auth_root, backups=backups, warnings=warnings, dry_run=dry_run)
        elif any(r["outcome"] == "noop" for r in results):
            _ensure_private_if_needed(dst_path, has_secrets=any_sec, dry_run=dry_run)
        return results


def _apply_mcp_servers_json(
    incoming: list[NormalizedMcp], *, dst_path: Path, dst_key_path: str,
    dst_style: str, redact_secrets: bool, allow_git_tracked_secrets: bool, auth_root: Path | None,
    backups: BackupManager, warnings: list[dict[str, Any]], dry_run: bool, preserve_target_shapes: bool = False,
) -> list[dict[str, Any]]:
    with _locked_target_file(dst_path, dry_run=dry_run):
        doc = load_jsonc(dst_path.read_text(encoding="utf-8")) if dst_path.is_file() else {}
        if not isinstance(doc, dict):
            if preserve_target_shapes:
                return [act("mcp", srv.name, "conflict", dst_path, reason="target_json_root_not_object") for srv in incoming]
            doc = {}
        eff_kp = "mcp.servers" if (dst_style == "opencode" and dst_key_path == "mcp" and isinstance(doc.get("mcp"), dict) and isinstance(doc["mcp"].get("servers"), dict)) else dst_key_path
        parts = split_key_path(eff_kp)
        if preserve_target_shapes:
            target = doc
            for part in parts:
                if part not in target:
                    target = {}
                    break
                target = target[part]
                if not isinstance(target, dict):
                    return [act("mcp", srv.name, "conflict", dst_path, reason="target_mcp_key_path_not_object") for srv in incoming]
            container = dict(target)
        else:
            container = dict(get_nested_dict(doc, parts))
        existing_map = {name: normalize_mcp_entry(name, value, dst_style)
                        for name, value in container.items() if isinstance(value, dict)}
        any_sec = any(srv.secret_summary()[0] for srv in existing_map.values())
        results: list[dict[str, Any]] = []
        changed = False
        for srv in incoming:
            if preserve_target_shapes and srv.name in container and not isinstance(container[srv.name], dict):
                results.append(act("mcp", srv.name, "conflict", dst_path, reason="existing_target_server_not_object"))
                continue
            if existing_res := _compare_existing_mcp_server(srv, existing_map, dst_path, redact_secrets=redact_secrets):
                results.append(existing_res)
                continue
            hs, sl = srv.secret_summary()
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
        any_sec = any_sec or _document_has_secrets(doc)
        if changed:
            set_nested_dict(doc, parts, container)
            serialized = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
            json.loads(serialized)
            write_managed_file(dst_path, serialized.encode("utf-8"), has_secrets=any_sec, allow_git_tracked_secrets=allow_git_tracked_secrets, auth_root=auth_root, backups=backups, warnings=warnings, dry_run=dry_run)
        elif any(r["outcome"] == "noop" for r in results):
            _ensure_private_if_needed(dst_path, has_secrets=any_sec, dry_run=dry_run)
        return results


def apply_mcp_servers_to_file(
    servers: list[NormalizedMcp], *, dst_path: Path, dst_key_path: str, dst_style: str, dst_fmt: str,
    redact_secrets: bool, allow_git_tracked_secrets: bool, claude_local_fallback_file: Path | None,
    workspace: Path, auth_root: Path | None = None, backups: BackupManager, warnings: list[dict[str, Any]], dry_run: bool,
    preserve_json_target_shapes: bool = False,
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
            if reason := cands[0].deferred_reason():
                results.append(act("mcp", name, "deferred", dst_path, reason=reason))
            else:
                incoming.append(cands[0])
        else:
            hs, sl = cands[0].secret_summary()
            results.append(act("mcp", name, "conflict", dst_path, reason="conflicting_definitions_across_sources", has_secrets=hs, secrets=sl))
    if not incoming:
        return results

    if dst_style == "claude-code" and claude_local_fallback_file and not redact_secrets and not allow_git_tracked_secrets and git_path_status(dst_path) == "tracked":
        if sec_srvs := [s for s in incoming if s.secret_summary()[0]]:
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
            if not (incoming := [s for s in incoming if not s.secret_summary()[0]]):
                return results

    afmt = ("toml" if dst_path.suffix.lower() == ".toml" else "json") if dst_fmt == "auto" else dst_fmt
    common_kw = dict(dst_path=dst_path, dst_key_path=dst_key_path, redact_secrets=redact_secrets, allow_git_tracked_secrets=allow_git_tracked_secrets, auth_root=auth_root, backups=backups, warnings=warnings, dry_run=dry_run)
    results.extend(_apply_mcp_servers_toml(incoming, **common_kw) if afmt == "toml" else
                   _apply_mcp_servers_json(incoming, dst_style=dst_style,
                                           preserve_target_shapes=preserve_json_target_shapes, **common_kw))
    return results
