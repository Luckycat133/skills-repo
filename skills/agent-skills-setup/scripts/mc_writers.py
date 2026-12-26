from __future__ import annotations

import json
import os
import re
import stat
import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path, PureWindowsPath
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


def checked_doc_name(value: str) -> str:
    if not isinstance(value, str) or not value or PureWindowsPath(value).anchor or any(part in {"", ".", ".."} for part in value.split("/")) or "\\" in value or ":" in value:
        raise SafetyRefusalError("invalid_document_path", "Expected a portable relative document path")
    return value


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


def _first_summary_line(body: str, fallback: str) -> str:
    cand = next((ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")), "")
    if not cand:
        cand = next((ln.lstrip("# ").strip() for ln in body.splitlines() if ln.strip()), "")
    return cand[:160].strip() if cand else fallback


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


def _settings_merge_result(
    cat: str, item_id: str, dst: Path, *, has_secrets: bool,
    conflicts: list[str], reason_prefix: str, dry_run: bool,
) -> dict[str, Any]:
    if conflicts:
        return act(
            cat, item_id, "conflict", dst, has_secrets=has_secrets,
            reason=f"{reason_prefix}: {', '.join(conflicts)}",
            note="Would add nonconflicting settings" if dry_run else "Added nonconflicting settings",
        )
    return act(cat, item_id, "migrated", dst, has_secrets=has_secrets)


def _merge_json_settings_file(
    dst_path: Path, incoming: dict[str, Any], *, container_key: str | None = None,
    cat: str, item_id: str, has_secrets: bool, auth_root: Path, ctx: _WriteCtx, replace_container: bool = False,
) -> dict[str, Any]:
    validate_contained(dst_path, auth_root, f"{cat}:{dst_path.name}")
    with _locked_target_file(dst_path, dry_run=ctx.dry_run):
        doc = load_jsonc(dst_path.read_text(encoding="utf-8")) if dst_path.is_file() else {}
        if not isinstance(doc, dict):
            return act(cat, item_id, "conflict", dst_path, reason="target_json_root_not_object", has_secrets=has_secrets)
        if container_key is not None and container_key in doc and not isinstance(doc[container_key], dict):
            return act(cat, item_id, "conflict", dst_path, reason=f"existing_{container_key}_not_object", has_secrets=has_secrets)
        doc_sec = has_secrets or _document_has_secrets(doc)
        conflicts: list[str] = []
        if replace_container:
            existing_val = doc if container_key is None else doc.get(container_key)
            if existing_val == incoming:
                _ensure_private_if_needed(dst_path, has_secrets=doc_sec, dry_run=ctx.dry_run)
                return act(cat, item_id, "noop", dst_path, has_secrets=has_secrets)
            if (doc if container_key is None else existing_val is not None):
                reason = "existing_target_settings_differ" if container_key is None else f"existing_{container_key}_differs"
                return act(cat, item_id, "conflict", dst_path, reason=reason, has_secrets=has_secrets)
            if container_key is None:
                doc = dict(incoming)
            else:
                doc[container_key] = incoming
        else:
            target = doc if container_key is None else dict(doc.get(container_key, {}))
            changed = False
            for k, v in incoming.items():
                if k not in target:
                    target[k], changed = v, True
                elif target[k] == v:
                    continue
                elif isinstance(target[k], dict) and isinstance(v, dict):
                    sub, sub_changed = dict(target[k]), False
                    for sk, sv in v.items():
                        if sk not in sub:
                            sub[sk], sub_changed = sv, True
                        elif sub[sk] != sv:
                            conflicts.append(f"{k}.{sk}")
                    if sub_changed:
                        target[k], changed = sub, True
                else:
                    conflicts.append(k)
            if not changed:
                if conflicts:
                    return act(cat, item_id, "conflict", dst_path, reason=f"conflicting_keys: {', '.join(conflicts)}", has_secrets=has_secrets)
                _ensure_private_if_needed(dst_path, has_secrets=doc_sec, dry_run=ctx.dry_run)
                return act(cat, item_id, "noop", dst_path, has_secrets=has_secrets)
            if container_key is None:
                doc = target
            else:
                doc[container_key] = target
        serialized = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
        json.loads(serialized)
        any_sec = has_secrets or _document_has_secrets(doc)
        write_managed_file(dst_path, serialized.encode("utf-8"), has_secrets=any_sec, allow_git_tracked_secrets=ctx.allow_git_tracked_secrets, auth_root=auth_root, backups=ctx.backups, warnings=ctx.warnings, dry_run=ctx.dry_run)
        return _settings_merge_result(
            cat, item_id, dst_path, has_secrets=any_sec, conflicts=conflicts,
            reason_prefix="conflicting_keys", dry_run=ctx.dry_run,
        )


def _insert_toml_scalars_and_tables(ex_text: str, scalar_lines: list[str], table_blocks: list[str]) -> str:
    if not ex_text.strip():
        parts = [p for p in ("\n".join(scalar_lines), "\n".join(b.rstrip("\n") for b in table_blocks)) if p]
        return ("\n\n".join(parts) + "\n") if parts else ""
    out_text = ex_text
    if scalar_lines:
        out_text = "\n".join(scalar_lines) + "\n\n" + out_text
    if table_blocks:
        out_text = out_text + _double_newline_sep(out_text) + "\n".join(b.rstrip("\n") + "\n" for b in table_blocks)
    return out_text


def _merge_toml_settings_file(
    dst_path: Path, incoming: dict[str, Any], *, cat: str, item_id: str, has_secrets: bool, auth_root: Path, ctx: _WriteCtx,
) -> dict[str, Any]:
    validate_contained(dst_path, auth_root, f"{cat}:{dst_path.name}")
    with _locked_target_file(dst_path, dry_run=ctx.dry_run):
        ex_text = dst_path.read_text(encoding="utf-8") if dst_path.exists() else ""
        ex_doc = tomllib.loads(ex_text) if ex_text.strip() else {}
        scalar_lines, table_blocks, conflicts = [], [], []
        for k, v in incoming.items():
            if v is None:
                continue
            if k in ex_doc:
                if ex_doc[k] != v:
                    conflicts.append(k)
                continue
            if isinstance(v, dict) or (isinstance(v, list) and v and all(isinstance(x, dict) for x in v)):
                if blk := render_toml_document({k: v}).strip():
                    table_blocks.append(blk)
            else:
                scalar_lines.append(f"{toml_key(k)} = {_toml_inline_value(v)}")
        if not scalar_lines and not table_blocks:
            if conflicts:
                return act(cat, item_id, "conflict", dst_path, reason=f"conflicting_toml_keys: {', '.join(conflicts)}", has_secrets=has_secrets)
            _ensure_private_if_needed(dst_path, has_secrets=(has_secrets or _document_has_secrets(ex_doc)), dry_run=ctx.dry_run)
            return act(cat, item_id, "noop", dst_path, has_secrets=has_secrets)
        final_toml = _insert_toml_scalars_and_tables(ex_text, scalar_lines, table_blocks)
        any_sec = has_secrets or _document_has_secrets(tomllib.loads(final_toml))
        write_managed_file(dst_path, final_toml.encode("utf-8"), has_secrets=any_sec, allow_git_tracked_secrets=ctx.allow_git_tracked_secrets, auth_root=auth_root, backups=ctx.backups, warnings=ctx.warnings, dry_run=ctx.dry_run)
        return _settings_merge_result(
            cat, item_id, dst_path, has_secrets=any_sec, conflicts=conflicts,
            reason_prefix="conflicting_toml_keys", dry_run=ctx.dry_run,
        )


def _apply_plugin_or_settings_item(
    item: DiscoveredDocItem, name: str, tpp: ProfilePaths, *, is_p: bool, workspace: Path, eff_home: Path,
    target_root: Callable[[Path], Path], redact_secrets: bool, ctx: _WriteCtx, activate_hooks: bool = False,
) -> dict[str, Any] | None:
    if item.subkind in USER_ONLY_DOC_SUBKINDS and is_p:
        return act(item.category, item.name, "deferred", reason="user_scope_item_disallowed_in_project_scope")
    if (owner := SUBKIND_OWNER_PROFILE.get(item.subkind)) is not None and (tpp.profile != owner or item.source_profile != owner):
        return act(item.category, item.name, "deferred", reason=f"subkind_profile_mismatch ({item.subkind} requires {owner})")
    if item.category == "plugins":
        if tpp.profile != item.source_profile:
            return act("plugins", item.name, "deferred", reason=f"cross_profile_plugin_requires_manual_or_unpack ({item.source_profile} -> {tpp.profile})")
        if item.subkind == "plugin_file":
            dst = ((workspace / ".agents/plugins") if is_p else (eff_home / ".gemini/config/plugins")) / name
            data, _, has_sec = _prepare_resource_bytes(item.content, redact_secrets)
            rel_parts = [p.lower() for p in Path(name).parts]
            is_plugin_hook = (Path(name).name.lower() == "hooks.json") or ("hooks" in rel_parts[:-1])
            if is_plugin_hook and not activate_hooks:
                return _handoff(
                    "plugins", item.name, src_profile=item.source_profile, dst_profile=tpp.profile,
                    src_path=item.path, intended_target=dst,
                    reason="plugin_hook_requires_explicit_activation",
                    guidance="Review plugin lifecycle hooks and pass --activate-hooks explicitly to install them.",
                    has_secrets=has_sec,
                )
            return _write_or_compare_target_bytes("plugins", item.name, dst, data, auth_root=target_root(dst), ctx=ctx, src_path=item.path, has_secrets=has_sec, report_has_secrets=True, executable=item.executable, check_exec_mode=True, conflict_reason="existing_target_plugin_file_differs")
        if item.subkind == "antigravity_plugins_registry":
            if not isinstance(pmap := _load_json_dict(item.content).get("plugins"), dict):
                return act("plugins", item.name, "deferred", reason="invalid_antigravity_plugins_registry")
            pmap = _strip_secret_keys_from_dict(pmap)
            if redact_secrets:
                pmap, _ = _scan_and_redact_dict_secrets(pmap, prefix="plugins", redact=True)
            _, sec_found = _scan_and_redact_dict_secrets(pmap, prefix="plugins", redact=False)
            has_sec = bool(sec_found) or _document_has_secrets(pmap)
            dst = eff_home / ".gemini/config/config.json"
            return _merge_json_settings_file(dst, pmap, container_key="plugins", cat="plugins", item_id=item.name, has_secrets=has_sec, auth_root=target_root(dst), ctx=ctx)
        if item.subkind == "claude_plugin_registry":
            if item.name not in CLAUDE_PLUGIN_REGISTRY_NAMES:
                return act("plugins", item.name, "deferred", reason="untrusted_claude_plugin_registry_filename")
            data, has_sec = _prepare_json_or_resource_bytes(item.content, redact_secrets)
            dst = (tpp.user_product_root or (eff_home / ".claude")) / "plugins" / item.name
            return _write_or_compare_target_bytes("plugins", item.name, dst, data, auth_root=target_root(dst), ctx=ctx, src_path=item.path, has_secrets=has_sec, report_has_secrets=True)
        return None

    if item.category == "settings":
        if tpp.profile != item.source_profile:
            return act("settings", item.name, "deferred", reason=f"cross_profile_settings_not_portable ({item.source_profile} -> {tpp.profile})")
        if item.subkind == "antigravity_config_settings":
            if not isinstance(us := _load_json_dict(item.content).get("userSettings"), dict):
                return act("settings", item.name, "deferred", reason="invalid_antigravity_user_settings")
            us, stripped = _strip_import_settings_keys(
                us,
                ANTIGRAVITY_STRIP_USER_SETTINGS | IMPORT_NON_PORTABLE_SETTINGS_KEYS,
                item_name=item.name,
                warnings=ctx.warnings,
            )
            if not us and stripped:
                return act("settings", item.name, "deferred", reason="only_non_portable_settings_stripped")
            if redact_secrets:
                us, _ = _scan_and_redact_dict_secrets(us, prefix="userSettings", redact=True)
            _, sec_found = _scan_and_redact_dict_secrets(us, prefix="userSettings", redact=False)
            dst = eff_home / ".gemini/config/config.json"
            return _merge_json_settings_file(dst, us, container_key="userSettings", cat="settings", item_id=item.name, has_secrets=bool(sec_found) or _document_has_secrets(us), auth_root=target_root(dst), ctx=ctx)
        if item.subkind in ("antigravity_cli_settings", "antigravity_cli_keybindings"):
            fname = "settings.json" if item.subkind == "antigravity_cli_settings" else "keybindings.json"
            dst = eff_home / ".gemini/antigravity-cli" / fname
            inc = load_jsonc(item.content.decode("utf-8"))
            if isinstance(inc, dict) and item.subkind == "antigravity_cli_settings":
                inc, stripped = _strip_import_settings_keys(
                    inc,
                    ANTIGRAVITY_STRIP_CLI_SETTINGS | IMPORT_NON_PORTABLE_SETTINGS_KEYS,
                    item_name=item.name,
                    warnings=ctx.warnings,
                )
                if not inc and stripped:
                    return act("settings", item.name, "deferred", reason="only_non_portable_settings_stripped")
                if redact_secrets:
                    inc, _ = _scan_and_redact_dict_secrets(inc, redact=True)
                _, sec_found = _scan_and_redact_dict_secrets(inc, redact=False)
                return _merge_json_settings_file(dst, inc, container_key=None, cat="settings", item_id=item.name, has_secrets=bool(sec_found) or _document_has_secrets(inc), auth_root=target_root(dst), ctx=ctx)
            root = target_root(dst)
            validate_contained(dst, root, f"antigravity_cli:{fname}")
            data, _, has_sec = _prepare_resource_bytes(item.content, redact_secrets)
            return _write_or_compare_target_bytes("settings", item.name, dst, data, auth_root=root, ctx=ctx, has_secrets=has_sec)
        if item.subkind == "claude_settings":
            if item.name not in CLAUDE_SETTINGS_NAMES:
                return act("settings", item.name, "deferred", reason="untrusted_claude_settings_filename")
            inc, has_sec, stripped_any = _load_claude_settings_payload(
                item.content, redact_secrets=redact_secrets, item_name=item.name, warnings=ctx.warnings,
            )
            if inc is None:
                reason = "only_non_portable_settings_stripped" if stripped_any else "invalid_claude_settings"
                return act("settings", item.name, "deferred", reason=reason)
            dst = (workspace / ".claude" / item.name) if is_p else ((tpp.user_product_root or (eff_home / ".claude")) / item.name)
            return _merge_json_settings_file(dst, inc, container_key=None, cat="settings", item_id=item.name, has_secrets=has_sec, auth_root=target_root(dst), ctx=ctx)
        if item.subkind == "codex_toml_settings":
            inc, has_sec, _ = _load_codex_settings_payload(
                item.content, redact_secrets=redact_secrets, item_name=item.name, warnings=ctx.warnings,
            )
            if not inc:
                return act("settings", item.name, "deferred", reason="only_non_portable_settings_stripped")
            dst = tpp.proj_mcp if is_p else tpp.user_mcp
            assert dst is not None
            return _merge_toml_settings_file(dst, inc, cat="settings", item_id=item.name, has_secrets=has_sec, auth_root=target_root(dst), ctx=ctx)
    return None


def _apply_hook_doc_item(
    item: DiscoveredDocItem, name: str, doc_text: str, doc_content: bytes, doc_has_secrets: bool, tpp: ProfilePaths, *,
    is_p: bool, workspace: Path, eff_home: Path, target_root: Callable[[Path], Path], activate_hooks: bool, ctx: _WriteCtx,
) -> dict[str, Any]:
    tp = tpp.profile
    if item.subkind == "codex_policy_rule":
        if activate_hooks and tp == "codex" and item.source_profile == "codex":
            dst = ((workspace / ".codex/rules") if is_p else ((tpp.user_mcp.parent if tpp.user_mcp else eff_home / ".codex") / "rules")) / name
            return _write_or_compare_target_bytes("hooks", item.name, dst, doc_content, auth_root=target_root(dst), ctx=ctx, has_secrets=doc_has_secrets, note="Restored Codex command policy rule via --activate-hooks")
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
            if hd is not None and isinstance(inc_h := load_jsonc(doc_text), dict) and isinstance(hval := inc_h.get("hooks"), dict):
                res = _merge_json_settings_file(hd, hval, container_key="hooks", cat="hooks", item_id=item.name, has_secrets=doc_has_secrets, auth_root=target_root(hd), ctx=ctx, replace_container=True)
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
            return _write_or_compare_target_bytes("hooks", item.name, dst, doc_content, auth_root=root, ctx=ctx, has_secrets=doc_has_secrets, executable=executable, check_exec_mode=True, note="Activated hook via --activate-hooks")
    hook_preview = _preview_cross_ide_hook_mapping(doc_content, item.source_profile, tp)
    handoff = _handoff(
        "hooks", item.name, src_profile=item.source_profile, dst_profile=tp,
        src_path=item.path, intended_target=(tpp.proj_hooks if is_p else tpp.user_hooks),
        reason="executable_hooks_require_explicit_activation_or_translation",
        guidance=f"Pass --activate-hooks for safe same-schema hooks, or translate lifecycle hook events/matchers manually for {tp} via references/other-context.md.",
        has_secrets=doc_has_secrets,
    )
    if hook_preview:
        handoff["mapped_hook_events"] = hook_preview
        handoff["note"] = f"Previewed hook event mapping: {json.dumps(hook_preview, sort_keys=True)}"
    return handoff


def _write_manual_skill_from_markdown(
    item: DiscoveredDocItem, sdir: Path, slug_stem: str, doc_text: str, doc_has_secrets: bool, *,
    dst_profile: str, fallback_label: str, note: str, check_command_restrictions: bool,
    target_root: Callable[[Path], Path], ctx: _WriteCtx,
) -> dict[str, Any]:
    mslug = slugify(slug_stem)
    dst = sdir / mslug / "SKILL.md"
    src_meta, body = parse_frontmatter(doc_text)
    carry: dict[str, Any] = {}
    if check_command_restrictions:
        carry = {k: v for k, v in src_meta.items() if k in COMMAND_ENFORCEABLE_KEYS}
        if lost := [k for k in src_meta if k not in carry and k not in ("name", "description")]:
            return _handoff(
                item.category, item.name, src_profile=item.source_profile, dst_profile=dst_profile, src_path=item.path, intended_target=dst,
                reason=f"command restrictions not representable as Skill: {', '.join(sorted(lost))}",
                guidance=f"Read references/other-context.md; adapt command restrictions ({', '.join(sorted(lost))}) semantically for {dst_profile} instead of dropping them.",
                has_secrets=doc_has_secrets,
            )
    desc = str(src_meta.get("description") or "").strip() or _first_summary_line(body, f"{fallback_label} /{mslug}")
    rendered = render_frontmatter({"name": mslug, "description": desc, "disable-model-invocation": True, **carry}, body).encode("utf-8")
    return _write_or_compare_target_bytes(item.category, item.name, dst, rendered, auth_root=target_root(dst), ctx=ctx, has_secrets=doc_has_secrets, note=note)


def _apply_portable_doc_category(
    item: DiscoveredDocItem, name: str, doc_text: str, doc_content: bytes, doc_has_secrets: bool,
    tpp: ProfilePaths, *, is_p: bool, workspace: Path, eff_home: Path, target_root: Callable[[Path], Path], ctx: _WriteCtx,
) -> dict[str, Any]:
    tp = tpp.profile
    dst_dir: Path | None = None
    note_extra: str | None = None
    sdir = tpp.proj_skills if is_p else tpp.user_skills
    if item.category == "commands":
        dst_dir = tpp.proj_cmds if is_p else tpp.user_cmds
        if dst_dir is None or (tp == "gemini-cli" and not item.name.endswith(".toml")) or (item.source_profile == "gemini-cli" and tp != "gemini-cli"):
            if sdir is not None and item.name.endswith(".md"):
                return _write_manual_skill_from_markdown(item, sdir, Path(name).stem, doc_text, doc_has_secrets, dst_profile=tp, fallback_label="Command", note="Mapped command to manual-only Skill", check_command_restrictions=True, target_root=target_root, ctx=ctx)
            return _handoff("commands", item.name, src_profile=item.source_profile, dst_profile=tp, src_path=item.path, intended_target=dst_dir, reason="command_schema_differs_across_source_and_target", guidance=f"Convert '{item.name}' manually (e.g. Gemini TOML <-> Markdown Skill/command) using references/other-context.md.", has_secrets=doc_has_secrets)
    elif item.category == "agents":
        dst_dir = tpp.proj_agents if is_p else tpp.user_agents
        if item.source_profile == "codex" and tp != "codex" and item.name.endswith(".toml"):
            return _handoff("agents", item.name, src_profile=item.source_profile, dst_profile=tp, src_path=item.path, intended_target=dst_dir, reason="codex_toml_agent_requires_agent_translation", guidance=f"Read TOML agent '{item.name}' and adapt prompt, model, and tool constraints to {tp} markdown agent schema via references/other-context.md.", has_secrets=doc_has_secrets)
        if dst_dir is not None and item.source_profile != tp and name.endswith(".md"):
            translated_text, tnotes, tlossy = _translate_agent_markdown(doc_text, item.name, item.source_profile, tp)
            if tlossy:
                return _handoff("agents", item.name, src_profile=item.source_profile, dst_profile=tp, src_path=item.path, intended_target=(dst_dir / name), reason="; ".join(tlossy), guidance=f"Adapt agent '{item.name}' semantically for {tp} using references/other-context.md without dropping tool/isolation constraints.", has_secrets=doc_has_secrets)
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
                dst_dir, note_extra = cdir, f"Mapped workflow to {'slash command' if tp == 'claude-code' else 'Codex prompt'}"
            elif sdir is not None and item.name.endswith(".md"):
                return _write_manual_skill_from_markdown(item, sdir, Path(item.name).stem, doc_text, doc_has_secrets, dst_profile=tp, fallback_label="Workflow", note="Mapped workflow to manual-only Skill", check_command_restrictions=False, target_root=target_root, ctx=ctx)
    elif item.category == "memory":
        mem_section_id = slugify(f"memory-{Path(item.name).stem}")
        if item.subkind == "claude_project_memory":
            if tp == "claude-code":
                cchome = tpp.user_product_root or (eff_home / ".claude")
                root = eff_home if cchome.is_relative_to(eff_home) else cchome
                dst = cchome / "projects" / claude_project_slug(workspace) / "memory" / name
                validate_contained(dst, root, f"claude_project_memory:{name}")
                return _write_or_compare_target_bytes("memory", item.name, dst, doc_content, auth_root=root, ctx=ctx, src_path=item.path, has_secrets=doc_has_secrets)
            if tpp.proj_doc is not None:
                return _merge_section_into_target_doc("memory", item.name, tpp.proj_doc, mem_section_id, doc_text, auth_root=target_root(tpp.proj_doc), backups=ctx.backups, warnings=ctx.warnings, dry_run=ctx.dry_run, allow_git_tracked_secrets=ctx.allow_git_tracked_secrets)
        if is_p:
            return act("memory", item.name, "deferred", reason="user_scope_item_disallowed_in_project_scope")
        dst_dir = tpp.user_memory
        if dst_dir is None and tpp.user_doc is not None:
            return _merge_section_into_target_doc("memory", item.name, tpp.user_doc, mem_section_id, doc_text, auth_root=target_root(tpp.user_doc), backups=ctx.backups, warnings=ctx.warnings, dry_run=ctx.dry_run, allow_git_tracked_secrets=ctx.allow_git_tracked_secrets)

    if dst_dir is None:
        return _handoff(item.category, item.name, src_profile=item.source_profile, dst_profile=tp, src_path=item.path, intended_target=None, reason=f"no_direct_{item.category}_directory_on_{tp}", guidance=f"{tp} has no verified {item.scope} {item.category} directory; read references/other-context.md and translate or omit intentionally.", has_secrets=doc_has_secrets)

    dst_name = name
    if tp == "vscode" and dst_name.endswith(".md") and (suffix := _vscode_doc_suffixes().get(item.category)) and not dst_name.endswith(suffix):
        dst_name = dst_name[:-3] + suffix
    dst = dst_dir / dst_name
    return _write_or_compare_target_bytes(item.category, item.name, dst, doc_content, auth_root=target_root(dst), ctx=ctx, src_path=item.path, has_secrets=doc_has_secrets, conflict_reason="existing_target_file_differs", note=note_extra)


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
    ctx = _WriteCtx(backups=backups, warnings=warnings, dry_run=dry_run, allow_git_tracked_secrets=allow_git_tracked_secrets)
    name = item.name
    if item.source_profile == "vscode" and tp != "vscode":
        if (suffix := _vscode_doc_suffixes().get(item.category)) and name.endswith(suffix):
            name = name[:-len(suffix)] + ".md"
    if item.category == "agents" and item.subkind == "agent_nested" and tp != "antigravity" and name.endswith("/agent.md"):
        name = Path(name).parent.name + ".md"

    target_root = partial(tpp.validated_target_root, scope=item.scope, workspace=workspace, home=eff_home, kind="document")

    if item.category in ("plugins", "settings") and (ps_res := _apply_plugin_or_settings_item(item, name, tpp, is_p=is_p, workspace=workspace, eff_home=eff_home, target_root=target_root, redact_secrets=redact_secrets, ctx=ctx, activate_hooks=activate_hooks)):
        return ps_res
    if item.category == "manifests":
        if tp != "antigravity":
            return act("manifests", item.name, "deferred", reason=f"antigravity_manifest_not_applicable_to_target ({tp})")
        if item.name not in ANTIGRAVITY_MANIFEST_NAMES:
            return act("manifests", item.name, "deferred", reason="untrusted_manifest_filename")
        data, has_sec = _prepare_json_or_resource_bytes(item.content, redact_secrets)
        dst = (workspace / ".agents" / item.name) if is_p else (eff_home / ".gemini/config" / item.name)
        return _write_or_compare_target_bytes("manifests", item.name, dst, data, auth_root=target_root(dst), ctx=ctx, src_path=item.path, has_secrets=has_sec, report_has_secrets=True)

    doc_text = item.content.decode("utf-8", errors="surrogateescape")
    if redact_secrets:
        doc_text = _redact_document_text(doc_text)
    doc_content = doc_text.encode("utf-8", errors="surrogateescape")
    doc_has_secrets = _document_text_has_secrets(doc_text)

    if item.category == "scripts":
        if is_p:
            return act("scripts", item.name, "deferred", reason="user_scope_item_disallowed_in_project_scope")
        if tp == item.source_profile and tp in ("antigravity", "codex"):
            sbase = (eff_home / ".gemini/config/scripts") if tp == "antigravity" else ((tpp.user_mcp.parent if tpp.user_mcp else eff_home / ".codex") / "scripts")
            dst = sbase / name
            return _write_or_compare_target_bytes("scripts", item.name, dst, doc_content, auth_root=target_root(dst), ctx=ctx, src_path=item.path, has_secrets=doc_has_secrets, report_has_secrets=True, executable=item.executable, check_exec_mode=True)
        return _handoff(
            "scripts", item.name, src_profile=item.source_profile, dst_profile=tp, src_path=item.path, intended_target=None,
            reason="cross_profile_helper_script_requires_agent_review",
            guidance=f"Review script '{item.name}' from {item.source_profile} and re-bind to a Skill scripts/ dir or manual workflow on {tp} without silently copying unverified executables.",
            has_secrets=doc_has_secrets,
        )

    if item.category == "sidecars":
        if is_p:
            return act("sidecars", item.name, "deferred", reason="user_scope_item_disallowed_in_project_scope")
        if activate_hooks and tp == "antigravity" and item.source_profile == "antigravity":
            dst = eff_home / ".gemini/config/sidecars" / name
            return _write_or_compare_target_bytes("sidecars", item.name, dst, doc_content, auth_root=target_root(dst), ctx=ctx, src_path=item.path, has_secrets=doc_has_secrets, executable=item.executable, check_exec_mode=True, note="Activated sidecar via --activate-hooks")
        return _handoff(
            "sidecars", item.name, src_profile=item.source_profile, dst_profile=tp,
            src_path=item.path, intended_target=(eff_home / ".gemini/config/sidecars" / name if tp == "antigravity" else None),
            reason="background_sidecar_requires_explicit_activation",
            guidance="Pass --activate-hooks on same-profile Antigravity restore, or review references/other-context.md before porting background sidecars.",
            has_secrets=doc_has_secrets,
        )

    if item.category == "hooks":
        return _apply_hook_doc_item(item, name, doc_text, doc_content, doc_has_secrets, tpp, is_p=is_p, workspace=workspace, eff_home=eff_home, target_root=target_root, activate_hooks=activate_hooks, ctx=ctx)

    return _apply_portable_doc_category(item, name, doc_text, doc_content, doc_has_secrets, tpp, is_p=is_p, workspace=workspace, eff_home=eff_home, target_root=target_root, ctx=ctx)
