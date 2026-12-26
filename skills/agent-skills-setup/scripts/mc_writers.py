from __future__ import annotations

import json
import os
import re
import stat
import sys
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import mc_discovery as _DISCOVERY  # noqa: E402
import mc_fs_safety as _FS  # noqa: E402
import mc_parsers as _PARSERS  # noqa: E402

SafetyRefusalError = _FS.SafetyRefusalError
git_path_status = _FS.git_path_status
validate_contained = _FS.validate_contained

BEARER_LITERAL_RE = _PARSERS.BEARER_LITERAL_RE
D = _PARSERS.D
HEADER_LITERAL_RE = _PARSERS.HEADER_LITERAL_RE
HEADER_SECRET_KEYS = _PARSERS.HEADER_SECRET_KEYS
INLINE_SECRET_RE = _PARSERS.INLINE_SECRET_RE
NormalizedMcp = _PARSERS.NormalizedMcp
PY_ENV_LOOKUP_RE = _PARSERS.PY_ENV_LOOKUP_RE
SECRET_VALUE_RE = _PARSERS.SECRET_VALUE_RE
SENSITIVE_KEY_RE = _PARSERS.SENSITIVE_KEY_RE
UnrepresentableMcpServer = _PARSERS.UnrepresentableMcpServer
_double_newline_sep = _PARSERS._double_newline_sep
_looks_like_placeholder = _PARSERS._looks_like_placeholder
_toml_inline_value = getattr(_PARSERS, "_toml_inline_value", None)
if _toml_inline_value is None:
    from datetime import date, time as _time
    _toml_str = getattr(_PARSERS, "toml_str", json.dumps)

    def _toml_inline_value(val: Any) -> str:
        if isinstance(val, bool):
            return "true" if val else "false"
        if isinstance(val, int):
            return str(val)
        if isinstance(val, float):
            return repr(val)
        if isinstance(val, (date, _time)):
            return val.isoformat()
        if isinstance(val, str):
            return _toml_str(val)
        if isinstance(val, list):
            return "[" + ", ".join(_toml_inline_value(x) for x in val if x is not None) + "]"
        if isinstance(val, dict):
            return "{ " + ", ".join(f"{toml_key(str(k))} = {_toml_inline_value(v)}" for k, v in val.items() if v is not None) + " }"
        return _toml_str(str(val))
get_nested_dict = _PARSERS.get_nested_dict
load_jsonc = _PARSERS.load_jsonc
merge_markdown_section = _PARSERS.merge_markdown_section
normalize_mcp_entry = _PARSERS.normalize_mcp_entry
parse_dotenv_secrets = _PARSERS.parse_dotenv_secrets
parse_frontmatter = _PARSERS.parse_frontmatter
render_codex_toml_server_block = _PARSERS.render_codex_toml_server_block
render_frontmatter = _PARSERS.render_frontmatter
render_toml_document = getattr(_PARSERS, "render_toml_document", None)
if render_toml_document is None:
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
serialize_mcp_for_json_style = _PARSERS.serialize_mcp_for_json_style
set_nested_dict = _PARSERS.set_nested_dict
split_key_path = _PARSERS.split_key_path
toml_key = _PARSERS.toml_key

DiscoveredDocItem = _DISCOVERY.DiscoveredDocItem
DiscoveredRule = _DISCOVERY.DiscoveredRule
DiscoveredSkill = _DISCOVERY.DiscoveredSkill
ProfilePaths = _DISCOVERY.ProfilePaths
_ZED_PROJECT_INSTRUCTIONS = _DISCOVERY._ZED_PROJECT_INSTRUCTIONS

CLAUDE_STRIP_SETTINGS_KEYS: frozenset[str] = getattr(
    _DISCOVERY,
    "CLAUDE_STRIP_SETTINGS_KEYS",
    frozenset({
        "hooks", "apiKeyHelper", "awsAuthRefresh", "awsCredentialExport",
        "otelHeadersHelper", "statusLine", "forceLoginMethod", "forceLoginOrgUUID",
        "enableAllProjectMcpServers", "enabledMcpjsonServers", "disabledMcpjsonServers",
        "permissions", "sandbox",
    }),
)
ANTIGRAVITY_STRIP_USER_SETTINGS: frozenset[str] = getattr(
    _DISCOVERY,
    "ANTIGRAVITY_STRIP_USER_SETTINGS",
    frozenset({"cascadeCommandsAutoExecution", "terminalAutoExecution", "allowOutsideWorkspace"}),
)
ANTIGRAVITY_STRIP_CLI_SETTINGS: frozenset[str] = getattr(
    _DISCOVERY,
    "ANTIGRAVITY_STRIP_CLI_SETTINGS",
    frozenset({"toolPermission", "agentMode", "enableTerminalSandbox", "allowNonWorkspaceAccess"}),
)
CODEX_STRIP_SETTINGS_KEYS: frozenset[str] = getattr(
    _DISCOVERY,
    "CODEX_STRIP_SETTINGS_KEYS",
    frozenset({"approval_policy", "approvals_reviewer", "sandbox_mode", "projects", "notify", "mcp_servers"}),
)
IMPORT_NON_PORTABLE_SETTINGS_KEYS: frozenset[str] = frozenset(
    set(CLAUDE_STRIP_SETTINGS_KEYS)
    | set(ANTIGRAVITY_STRIP_USER_SETTINGS)
    | set(ANTIGRAVITY_STRIP_CLI_SETTINGS)
    | set(CODEX_STRIP_SETTINGS_KEYS)
    | {"mcpServers"}
)

SCRIPT_SECRET_ASSIGN_RE = re.compile(
    r"(?im)^([ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)[ \t]*=[ \t]*[\"\x27]?)([^\"\x27\s#;]+)"
)
ANTIGRAVITY_MANIFEST_NAMES = frozenset({"skills.json", "rules.json", "agents.json", "plugins.json"})
CLAUDE_PLUGIN_REGISTRY_NAMES = frozenset({"installed_plugins.json", "known_marketplaces.json"})
CLAUDE_SETTINGS_NAMES = frozenset({"settings.json", "settings.local.json"})
USER_ONLY_DOC_SUBKINDS = frozenset({
    "antigravity_plugins_registry",
    "antigravity_config_settings",
    "antigravity_cli_settings",
    "antigravity_cli_keybindings",
    "claude_plugin_registry",
})
USER_ONLY_DOC_CATEGORIES = frozenset({"scripts", "sidecars"})
SUBKIND_OWNER_PROFILE: dict[str, str] = {
    "plugin_file": "antigravity",
    "antigravity_plugins_registry": "antigravity",
    "antigravity_config_settings": "antigravity",
    "antigravity_cli_settings": "antigravity",
    "antigravity_cli_keybindings": "antigravity",
    "claude_plugin_registry": "claude-code",
    "claude_settings": "claude-code",
    "claude_local_hooks_json": "claude-code",
    "claude_project_memory": "claude-code",
    "codex_toml_settings": "codex",
    "codex_policy_rule": "codex",
}


def _mc():
    mc_file = str((Path(__file__).resolve().parent / "migrate_context.py").resolve())
    for name in ("migrate_context_lock_test", "migrate_context_test", "__main__"):
        cand = sys.modules.get(name)
        if cand is not None and getattr(cand, "__file__", None) == mc_file and hasattr(cand, "BackupManager"):
            if name == "migrate_context_lock_test" or getattr(cand, "_locked_target_file", None) is not getattr(sys.modules.get("migrate_context"), "_locked_target_file", None):
                return cand
    mod = sys.modules.get("migrate_context")
    if mod is not None:
        return mod
    for name in ("migrate_context_test", "__main__"):
        cand = sys.modules.get(name)
        if cand is not None and getattr(cand, "__file__", None) == mc_file and hasattr(cand, "BackupManager"):
            return cand
    for cand in sys.modules.values():
        if cand is not None and getattr(cand, "__file__", None) == mc_file and hasattr(cand, "BackupManager"):
            return cand
    return None


def _call_mc(name: str, *args: Any, **kwargs: Any) -> Any:
    mc = _mc()
    if mc is not None and hasattr(mc, name):
        return getattr(mc, name)(*args, **kwargs)
    for fallback in (_FS, _DISCOVERY):
        if hasattr(fallback, name):
            return getattr(fallback, name)(*args, **kwargs)
    workflows = sys.modules.get("mc_workflows")
    if workflows is not None and hasattr(workflows, name):
        return getattr(workflows, name)(*args, **kwargs)
    raise AttributeError(name)


# Lazy/hooked helpers delegating to migrate_context when loaded there (monkeypatch compatible)
def BackupManager(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("BackupManager", *args, **kwargs)


def _ensure_private_if_needed(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("_ensure_private_if_needed", *args, **kwargs)


def atomic_write_bytes(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("atomic_write_bytes", *args, **kwargs)


def warn_err(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("warn_err", *args, **kwargs)


def act(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("act", *args, **kwargs)


def rule_deferral(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("rule_deferral", *args, **kwargs)


def _handoff(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("_handoff", *args, **kwargs)


def _iter_skill_files(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("_iter_skill_files", *args, **kwargs)


def _load_json_dict(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("_load_json_dict", *args, **kwargs)


def _locked_target_file(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("_locked_target_file", *args, **kwargs)


def _scan_and_redact_dict_secrets(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("_scan_and_redact_dict_secrets", *args, **kwargs)


def claude_project_slug(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("claude_project_slug", *args, **kwargs)


def slugify(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("slugify", *args, **kwargs)


def _preview_cross_ide_hook_mapping(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("_preview_cross_ide_hook_mapping", *args, **kwargs)


def _json_utf8_bytes(doc: Any) -> bytes:
    return (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _strip_secret_keys_from_dict(mapping: dict[str, Any]) -> dict[str, Any]:
    mc = _mc()
    if mc is not None and hasattr(mc, "_strip_secret_keys_from_dict"):
        return mc._strip_secret_keys_from_dict(mapping)
    if hasattr(_DISCOVERY, "_strip_secret_keys_from_dict"):
        return _DISCOVERY._strip_secret_keys_from_dict(mapping)
    out: dict[str, Any] = {}
    for k, v in mapping.items():
        ks = str(k)
        if SENSITIVE_KEY_RE.search(ks) and not (isinstance(v, str) and _looks_like_placeholder(v)):
            continue
        if isinstance(v, dict):
            out[k] = _strip_secret_keys_from_dict(v)
        elif isinstance(v, list):
            out[k] = [_strip_secret_keys_from_dict(x) if isinstance(x, dict) else x for x in v]
        else:
            out[k] = v
    return out


# Constants referenced in writers that live in migrate_context
_mc_mod = _mc()
_VSCODE_DOC_SUFFIXES = getattr(_mc_mod, "_VSCODE_DOC_SUFFIXES", None) if _mc_mod is not None else None
if not isinstance(_VSCODE_DOC_SUFFIXES, dict):
    _VSCODE_DOC_SUFFIXES = {
        "commands": ".prompt.md",
        "agents": ".agent.md",
        "workflows": ".md",
    }
COMMAND_ENFORCEABLE_KEYS = frozenset({"allowed-tools", "argument-hint", "model", "description"})

import tomllib  # noqa: E402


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

