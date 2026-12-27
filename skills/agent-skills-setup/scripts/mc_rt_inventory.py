from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    BEARER_LITERAL_RE = BackupManager = CLAUDE_STRIP_SETTINGS_KEYS = CODEX_STRIP_SETTINGS_KEYS = D = HEADER_LITERAL_RE = None
    HEADER_SECRET_KEYS = IMPORT_NON_PORTABLE_SETTINGS_KEYS = INLINE_SECRET_RE = NormalizedMcp = PY_ENV_LOOKUP_RE = PureWindowsPath = None
    SECRET_VALUE_RE = SENSITIVE_KEY_RE = SafetyRefusalError = UnrepresentableMcpServer = _WriteCtx = _double_newline_sep = None
    _ensure_private_if_needed = _extract_toml_mcp_entries = _is_env_var_name_ref = _locked_target_file = _looks_like_placeholder = _scan_and_redact_dict_secrets = None
    _toml_inline_value = act = get_nested_dict = git_path_status = inspect_url_secrets = load_jsonc = None
    normalize_mcp_entry = parse_frontmatter = render_codex_toml_server_block = render_frontmatter = render_toml_document = render_vibe_toml_server_block = None
    serialize_mcp_for_json_style = set_nested_dict = slugify = split_key_path = toml_key = validate_contained = None
    warn_err = write_managed_file = None

import json
import re
import tomllib
from pathlib import Path
from typing import Any

def _document_has_secrets(doc: Any) -> bool:
    if isinstance(doc, dict):
        for k, v in doc.items():
            ks = str(k)
            if _is_env_var_name_ref(ks, v):
                continue
            if isinstance(v, (dict, list)):
                if _document_has_secrets(v):
                    return True
            else:
                if (SENSITIVE_KEY_RE.search(ks) and not _looks_like_placeholder(v)) or _document_has_secrets(v):
                    return True
        return False
    if isinstance(doc, list):
        return any(_document_has_secrets(v) for v in doc)
    return bool(
        isinstance(doc, str)
        and doc.strip()
        and ((SECRET_VALUE_RE.search(doc) and not _looks_like_placeholder(doc)) or bool(inspect_url_secrets(doc)[1]))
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
    dst_style: str = "codex_toml",
    redact_secrets: bool, allow_git_tracked_secrets: bool, auth_root: Path | None,
    backups: BackupManager, warnings: list[dict[str, Any]], dry_run: bool,
) -> list[dict[str, Any]]:
    with _locked_target_file(dst_path, dry_run=dry_run):
        if not split_key_path(dst_key_path):
            raise SafetyRefusalError("invalid_mcp_key_path", "TOML MCP destination must name a table")
        ex_text = dst_path.read_text(encoding="utf-8") if dst_path.exists() else ""
        ex_doc = tomllib.loads(ex_text) if ex_text.strip() else {}
        cur_node: Any = ex_doc
        for part in split_key_path(dst_key_path or "mcp_servers"):
            if isinstance(cur_node, dict) and part in cur_node:
                cur_node = cur_node[part]
            else:
                cur_node = None
                break
        if (dst_style == "vibe_toml" and isinstance(cur_node, dict)) or (dst_style != "vibe_toml" and isinstance(cur_node, list)):
            return [act("mcp", srv.name, "conflict", dst_path, reason="incompatible_toml_mcp_layout") for srv in incoming]
        existing_map = _extract_toml_mcp_entries(ex_doc, dst_key_path or "mcp_servers")
        any_sec = any(es.secret_summary()[0] for es in existing_map.values()) or _document_has_secrets(ex_doc)
        results, blocks = [], []
        for srv in incoming:
            if existing_res := _compare_existing_mcp_server(srv, existing_map, dst_path, redact_secrets=redact_secrets):
                results.append(existing_res)
                continue
            hs, sl = srv.secret_summary()
            if dst_style == "vibe_toml":
                blk, notes, lit_out = render_vibe_toml_server_block(srv, redact_secrets=redact_secrets, key_path=dst_key_path)
            else:
                blk, notes, lit_out = render_codex_toml_server_block(srv, redact_secrets=redact_secrets, key_path=dst_key_path)
            if blk is None:
                results.append(act("mcp", srv.name, "deferred", dst_path, reason="; ".join(notes) or f"unrepresentable_in_{dst_style}", has_secrets=hs, secrets=sl))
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
        # Compare against the same locked snapshot that is about to be written.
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
    results.extend(_apply_mcp_servers_toml(incoming, dst_style=dst_style, **common_kw) if afmt == "toml" else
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
        # Preserve the on-disk shape. A JSON array, scalar, or explicit null
        # is existing data, not an empty object to replace during restore.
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
        # TOML has no header for returning to the root. Prepending is always
        # root-scoped and leaves comments, multiline values and tables intact.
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
