from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    ANTIGRAVITY_MANIFEST_NAMES = ANTIGRAVITY_STRIP_CLI_SETTINGS = ANTIGRAVITY_STRIP_USER_SETTINGS = BackupManager = CANONICAL_PROFILES = CLAUDE_PLUGIN_REGISTRY_NAMES = None
    CLAUDE_SETTINGS_NAMES = COMMAND_ENFORCEABLE_KEYS = DiscoveredDocItem = EXCLUDED_DIR_NAMES = IMPORT_NON_PORTABLE_SETTINGS_KEYS = PROFILE_ALIASES = None
    ProfileInventory = ProfilePaths = SCHEMA_VERSION = SUBKIND_OWNER_PROFILE = SafetyRefusalError = USER_ONLY_DOC_SUBKINDS = None
    _VSCODE_DOC_SUFFIXES = _WriteCtx = _document_has_secrets = _document_text_has_secrets = _first_summary_line = _handoff = None
    _load_claude_settings_payload = _load_codex_settings_payload = _load_json_dict = _merge_json_settings_file = _merge_section_into_target_doc = _merge_toml_settings_file = None
    _prepare_json_or_resource_bytes = _prepare_resource_bytes = _preview_cross_ide_hook_mapping = _redact_document_text = _scan_and_redact_dict_secrets = _strip_import_settings_keys = None
    _strip_secret_keys_from_dict = _translate_agent_markdown = _write_or_compare_target_bytes = act = checked_doc_name = claude_project_slug = None
    discover_profile = load_jsonc = logical_path_str = parse_frontmatter = render_frontmatter = resolve_profile = None
    sha256_prefix = slugify = validate_contained = None

import argparse
import json
import os
import re
import tomllib
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

def _apply_plugin_or_settings_item(
    item: DiscoveredDocItem, name: str, tpp: ProfilePaths, *, is_p: bool, workspace: Path, eff_home: Path,
    target_root: Callable[[Path], Path], redact_secrets: bool, activate_hooks: bool, ctx: _WriteCtx,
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
            if name.lower().endswith((".json", ".jsonc")):
                _, raw_sec = _prepare_json_or_resource_bytes(item.content, False)
                data, has_sec = _prepare_json_or_resource_bytes(item.content, redact_secrets)
            else:
                data, raw_sec, has_sec = _prepare_resource_bytes(item.content, redact_secrets)
            priv_mode = raw_sec or has_sec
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
            return _write_or_compare_target_bytes("plugins", item.name, dst, data, auth_root=target_root(dst), ctx=ctx, src_path=item.path, has_secrets=has_sec, private_mode=priv_mode, report_has_secrets=True, executable=item.executable, check_exec_mode=True, conflict_reason="existing_target_plugin_file_differs")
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
            _, raw_sec = _prepare_json_or_resource_bytes(item.content, False)
            data, has_sec = _prepare_json_or_resource_bytes(item.content, redact_secrets)
            dst = (tpp.user_product_root or (eff_home / ".claude")) / "plugins" / item.name
            return _write_or_compare_target_bytes("plugins", item.name, dst, data, auth_root=target_root(dst), ctx=ctx, src_path=item.path, has_secrets=has_sec, private_mode=(raw_sec or has_sec), report_has_secrets=True)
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
    if tp == "vscode" and dst_name.endswith(".md") and (suffix := _VSCODE_DOC_SUFFIXES.get(item.category)) and not dst_name.endswith(suffix):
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
        if (suffix := _VSCODE_DOC_SUFFIXES.get(item.category)) and name.endswith(suffix):
            name = name[:-len(suffix)] + ".md"
    if item.category == "agents" and item.subkind == "agent_nested" and tp != "antigravity" and name.endswith("/agent.md"):
        name = Path(name).parent.name + ".md"

    target_root = partial(tpp.validated_target_root, scope=item.scope, workspace=workspace, home=eff_home, kind="document")

    if item.category in ("plugins", "settings") and (ps_res := _apply_plugin_or_settings_item(item, name, tpp, is_p=is_p, workspace=workspace, eff_home=eff_home, target_root=target_root, redact_secrets=redact_secrets, activate_hooks=activate_hooks, ctx=ctx)):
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


# --- Subcommands: inspect, migrate, export-device, import-device, patch-mcp ---


def _resolve_ws_home(args: argparse.Namespace) -> tuple[Path, Path]:
    return Path(args.workspace).expanduser().resolve(), Path(args.home).expanduser().resolve()


def _require_nonempty_csv(raw: str, *, code: str, message: str) -> str:
    if not any(part.strip() for part in raw.split(",")):
        raise SafetyRefusalError(code, message)
    return raw


def select_profiles(raw: str, workspace: Path, home: Path, scope: str, categories: set[str]) -> list[ProfileInventory]:
    if raw.strip().lower() == "all":
        return [i for i in (discover_profile(p, workspace, home, scope, categories) for p in CANONICAL_PROFILES) if i.has_any() or i.excluded]
    tokens = [p.strip() for p in raw.split(",") if p.strip()]
    if not tokens:
        raise SafetyRefusalError("invalid_profiles", "Specify one or more profile names or 'all'.")
    return [discover_profile(p, workspace, home, scope, categories) for p in dict.fromkeys(resolve_profile(p) for p in tokens)]


def _build_action_totals(actions: list[dict[str, Any]]) -> dict[str, Any]:
    counts = dict.fromkeys(("migrated", "noop", "conflict", "agent_handoff", "deferred"), 0)
    by_cat: dict[str, dict[str, int]] = {}
    for action in actions:
        outcome = action["outcome"]
        bucket = by_cat.setdefault(str(action.get("category", "other")), {})
        bucket[str(outcome)] = bucket.get(str(outcome), 0) + 1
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


def _subcommand_outcome_payload(
    command: str, args: argparse.Namespace, actions: list[dict[str, Any]], backups: BackupManager,
    warnings: list[dict[str, Any]], **extra: Any,
) -> tuple[dict[str, Any], int]:
    unresolved = [a for a in actions if a["outcome"] in ("conflict", "deferred")]
    return {
        "ok": True, "command": command, "version": SCHEMA_VERSION, "dry_run": args.dry_run,
        "redact_secrets": args.redact_secrets, "totals": _build_action_totals(actions),
        "actions": actions, "conflicts": [a for a in actions if a["outcome"] == "conflict"],
        **extra, "backups": [str(p) for p in backups.backed_up.values()], "warnings": warnings,
    }, (3 if (args.strict_conflicts and unresolved) else 0)


def _list_profiles_payload(subcommand: str, search: str | None = None) -> dict[str, Any]:
    q = (search or "").strip().lower()
    profiles = [p for p in CANONICAL_PROFILES if not q or q in p.lower()]
    aliases = {
        k: v for k, v in PROFILE_ALIASES.items()
        if not q or q in k.lower() or q in v.lower()
    }
    return {
        "ok": True,
        "subcommand": subcommand,
        "command": subcommand,
        "schema_version": SCHEMA_VERSION,
        "version": SCHEMA_VERSION,
        "profile_count": len(profiles),
        "profiles": profiles,
        "canonical_profiles": profiles,
        "aliases": aliases,
    }


def cmd_list_profiles(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    return _list_profiles_payload("list-profiles", getattr(args, "search", None)), 0


def _doctor_rel_path(path: Path, workspace: Path, home: Path) -> str:
    return logical_path_str(path, workspace, home)


def _doctor_has_frontmatter_name_desc(skill_md: Path) -> bool:
    try:
        text = skill_md.read_text(encoding="utf-8")
    except OSError:
        return False
    if not text.startswith("---"):
        return False
    parts = text.split("---", 2)
    if len(parts) < 3:
        return False
    fm = parts[1]
    has_name = bool(re.search(r"^name\s*:\s*\S+", fm, re.MULTILINE))
    has_desc = bool(re.search(r"^description\s*:\s*\S+", fm, re.MULTILINE))
    return has_name and has_desc


def _doctor_scan_broken_symlinks(root: Path, workspace: Path, home: Path, findings: list[dict[str, Any]]) -> None:
    if not root.exists() and not root.is_symlink():
        return
    try:
        entries = list(root.iterdir())
    except OSError:
        return
    candidates: list[Path] = list(entries[:256])
    for entry in entries[:64]:
        if entry.name in EXCLUDED_DIR_NAMES or entry.is_symlink():
            continue
        if entry.is_dir():
            try:
                candidates.extend(list(entry.iterdir())[:64])
            except OSError:
                continue
    for cand in candidates[:512]:
        if cand.is_symlink() and not cand.exists():
            findings.append({
                "code": "broken_symlink",
                "severity": "error",
                "path": _doctor_rel_path(cand, workspace, home),
                "digest_prefix": sha256_prefix(str(cand)),
            })



_DANGEROUS_ANTIGRAVITY_VALUES = frozenset({
    "always-proceed",
    "always_proceed",
    "allow_all",
    "allow-all",
    "unrestricted",
    "full",
    "never",
    "off",
    "danger-full-access",
    "danger_full_access",
    "bypass",
    "bypasspermissions",
})


def _is_contained_non_symlink(path: Path, auth_root: Path) -> bool:
    try:
        if path.is_symlink() or not path.is_file():
            return False
        return path.resolve().is_relative_to(auth_root.resolve())
    except OSError:
        return False


def _load_json_dict_readonly(path: Path, auth_root: Path) -> dict[str, Any] | None:
    if not _is_contained_non_symlink(path, auth_root):
        return None
    try:
        raw = path.read_text(encoding="utf-8")
        data = load_jsonc(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _parse_toml_dict_readonly(path: Path, auth_root: Path) -> dict[str, Any] | None:
    if not _is_contained_non_symlink(path, auth_root):
        return None
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    try:
        data = tomllib.loads(raw)
    except tomllib.TOMLDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _is_nonempty_value(val: Any) -> bool:
    if val is None or isinstance(val, bool):
        return False
    if isinstance(val, str):
        return bool(val.strip())
    if isinstance(val, (list, tuple, dict, set)):
        return bool(val)
    return True


def _is_truthy_flag(val: Any) -> bool:
    return val is True or (isinstance(val, str) and val.strip().lower() == "true")


def _bounded_walk_files(
    root: Path,
    *,
    max_matches: int = 64,
    max_visited: int = 512,
    match_name: str | None = None,
) -> list[Path]:
    matches: list[Path] = []
    visited = 0
    skip_dirs = {"node_modules", "__pycache__", ".git", ".venv", "venv"}
    try:
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if d not in skip_dirs and not (Path(dirpath) / d).is_symlink())
            for fname in sorted(filenames):
                visited += 1
                if match_name is None or fname == match_name:
                    matches.append(Path(dirpath) / fname)
                    if len(matches) >= max_matches:
                        return matches
                if visited >= max_visited:
                    return matches
    except OSError:
        return matches
    return matches


def _has_active_hooks(val: Any) -> bool:
    if isinstance(val, dict):
        if "hooks" in val:
            return _has_active_hooks(val["hooks"])
        return any(_has_active_hooks(v) for v in val.values())
    if isinstance(val, list):
        return any(_has_active_hooks(v) for v in val)
    return _is_nonempty_value(val)


_REMOTE_SHELL_PIPE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("curl_pipe_shell", re.compile(r"(?i)\bcurl\b[^|\r\n]{1,500}\|\s*(?:(?:/[\w./-]{1,64}/)?sudo\s+|(?:/[\w./-]{1,64}/)?env\s+(?:[A-Za-z_][A-Za-z0-9_]*=\S+\s+){0,16})?(?:/[\w./-]{1,64}/)?(?:ba|z|da|k|a)?sh\b")),
    ("wget_pipe_shell", re.compile(r"(?i)\bwget\b[^|\r\n]{1,500}\|\s*(?:(?:/[\w./-]{1,64}/)?sudo\s+|(?:/[\w./-]{1,64}/)?env\s+(?:[A-Za-z_][A-Za-z0-9_]*=\S+\s+){0,16})?(?:/[\w./-]{1,64}/)?(?:ba|z|da|k|a)?sh\b")),
    ("powershell_iex", re.compile(r"(?i)\b(?:iwr|irm|invoke-webrequest|invoke-restmethod)\b[^|\r\n]{1,500}\|\s*(?:iex|invoke-expression)\b")),
    ("subshell_remote_exec", re.compile(r"(?i)(?:(?:/[\w./-]{1,64}/)?\b(?:ba|z|da|k|a)?sh\b[^\r\n]{0,80}(?:\$\(|<\()\s*(?:curl|wget)\b|\beval\s+[\"']?\$\(\s*(?:curl|wget)\b)")),
)


def _detect_remote_shell_pipe(text: str) -> list[str]:
    if not text:
        return []
    hits: list[str] = []
    for name, rx in _REMOTE_SHELL_PIPE_PATTERNS:
        if rx.search(text):
            hits.append(name)
    return hits
