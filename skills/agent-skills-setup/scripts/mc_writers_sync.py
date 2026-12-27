from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    ANTIGRAVITY_MANIFEST_NAMES = ANTIGRAVITY_STRIP_CLI_SETTINGS = ANTIGRAVITY_STRIP_USER_SETTINGS = BackupManager = CLAUDE_PLUGIN_REGISTRY_NAMES = CLAUDE_SETTINGS_NAMES = None
    COMMAND_ENFORCEABLE_KEYS = DiscoveredDocItem = IMPORT_NON_PORTABLE_SETTINGS_KEYS = ProfilePaths = PureWindowsPath = SUBKIND_OWNER_PROFILE = None
    SafetyRefusalError = USER_ONLY_DOC_SUBKINDS = _WriteCtx = _document_has_secrets = _document_text_has_secrets = _double_newline_sep = None
    _ensure_private_if_needed = _handoff = _load_claude_settings_payload = _load_codex_settings_payload = _load_json_dict = _locked_target_file = None
    _merge_section_into_target_doc = _prepare_json_or_resource_bytes = _prepare_resource_bytes = _preview_cross_ide_hook_mapping = _redact_document_text = _scan_and_redact_dict_secrets = None
    _strip_import_settings_keys = _strip_secret_keys_from_dict = _toml_inline_value = _vscode_doc_suffixes = _write_or_compare_target_bytes = act = None
    claude_project_slug = load_jsonc = parse_frontmatter = render_frontmatter = render_toml_document = slugify = None
    toml_key = validate_contained = write_managed_file = None

import json
import re
import tomllib
from collections.abc import Callable
from functools import partial
from pathlib import Path, PureWindowsPath  # noqa: F401
from typing import Any

def _w():
    import mc_writers as w
    return w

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
