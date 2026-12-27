from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    BackupManager = DiscoveredDocItem = DiscoveredEnvFile = DiscoveredRule = DiscoveredSkill = EXCLUDED_DIR_NAMES = None
    NormalizedMcp = ProfileInventory = ProfilePaths = SECRET_VALUE_RE = SafetyRefusalError = _GENERATED_RULE_ID_BYTES = None
    _ROOT_INSTRUCTION_NAMES = _VSCODE_DOC_SUFFIXES = _ZED_PROJECT_INSTRUCTIONS = _discover_antigravity_extras = _discover_claude_extras = _discover_codex_extras = None
    _discover_skills_in_dir = _document_has_secrets = _document_text_has_secrets = _ensure_private_if_needed = _first_summary_line = _handoff = None
    _iter_contained_files = _iter_skill_files = _json_utf8_bytes = _probe_contained_path = _redact_document_text = _scan_and_redact_dict_secrets = None
    _scan_declared_exclusions = act = atomic_write_bytes = get_profile_paths = git_path_status = is_project_dotenv = None
    load_jsonc = merge_markdown_section = parse_dotenv_secrets = parse_rule_files = read_mcp_file = render_frontmatter = None
    rule_deferral = sha256_bytes = validate_contained = warn_err = None

import os
import re
import stat
from collections.abc import Iterable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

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


# --- Migration Writers & Converters ---


@dataclass
class _WriteCtx:
    backups: BackupManager
    warnings: list[dict[str, Any]]
    dry_run: bool
    allow_git_tracked_secrets: bool = False


def write_managed_file(
    dst: Path, data: bytes, *, has_secrets: bool, executable: bool = False, private_parent: bool = False,
    private_mode: bool | None = None, allow_git_tracked_secrets: bool = False, auth_root: Path | None = None,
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
    eff_private = has_secrets if private_mode is None else bool(private_mode or has_secrets)
    if dst.exists() and dst.is_file() and dst.read_bytes() == data:
        _ensure_private_if_needed(dst, has_secrets=eff_private, executable=executable, dry_run=dry_run)
        return None
    bpath = backups.backup_if_exists(dst)
    mode = (0o700 if executable else 0o600) if eff_private else (0o755 if executable else 0o644)
    atomic_write_bytes(dst, data, mode=mode, private_parent=(private_parent or eff_private), dry_run=dry_run)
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
    src_path: Path | None = None, has_secrets: bool = False, private_mode: bool | None = None,
    report_has_secrets: bool = False, executable: bool = False, check_exec_mode: bool = False,
    conflict_reason: str | None = None, note: str | None = None,
) -> dict[str, Any]:
    sec_kw = {"has_secrets": has_secrets} if report_has_secrets else {}
    eff_private = has_secrets if private_mode is None else bool(private_mode or has_secrets)
    if src_path is not None and dst.resolve(strict=False) == src_path.resolve(strict=False):
        _ensure_private_if_needed(dst, has_secrets=eff_private, executable=executable, dry_run=ctx.dry_run)
        return act(cat, item_id, "noop", dst, **sec_kw)
    if dst.exists():
        same = dst.is_file() and dst.read_bytes() == data
        mode_ok = (not check_exec_mode) or os.name == "nt" or (bool(dst.stat().st_mode & stat.S_IXUSR) == executable)
        if same and mode_ok:
            _ensure_private_if_needed(dst, has_secrets=eff_private, executable=executable, dry_run=ctx.dry_run)
            return act(cat, item_id, "noop", dst, **sec_kw)
        return act(cat, item_id, "conflict", dst, reason="destination_is_directory" if dst.is_dir() else conflict_reason)
    write_managed_file(
        dst, data, has_secrets=has_secrets, executable=executable, private_mode=eff_private,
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
        dst = cdir / f"{rule.slug}{_VSCODE_DOC_SUFFIXES['commands'] if tp == 'vscode' else '.md'}"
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


_ENV_VAR_NAME_FIELDS = frozenset({"api_key_env", "bearer_token_env_var", "env_vars", "env_http_headers"})
_ENV_VAR_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _is_env_var_name_ref(key: str, val: Any) -> bool:
    kl = key.lower()
    if kl == "api_key_format":
        return isinstance(val, str) and "{token}" in val and not SECRET_VALUE_RE.search(val)
    if kl == "api_key_header":
        return isinstance(val, str) and bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", val))
    if kl not in _ENV_VAR_NAME_FIELDS:
        return False
    if isinstance(val, str):
        return bool(_ENV_VAR_IDENT_RE.fullmatch(val))
    if isinstance(val, list):
        return all(isinstance(x, str) and bool(_ENV_VAR_IDENT_RE.fullmatch(x)) for x in val)
    if isinstance(val, dict):
        return all(isinstance(x, str) and bool(_ENV_VAR_IDENT_RE.fullmatch(x)) for x in val.values())
    return False
