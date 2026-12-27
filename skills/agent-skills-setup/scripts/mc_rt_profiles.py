from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    DiscoveredDocItem = DiscoveredRule = DiscoveredSkill = EXCLUDED_DIR_NAMES = NormalizedMcp = ProfileInventory = None
    ProfilePaths = SECRET_VALUE_RE = SECTION_RE = SENSITIVE_KEY_RE = _ROOT_INSTRUCTION_NAMES = _append_excluded = None
    _env_var_token = _record_existing_exclusions = get_nested_dict = inspect_url_secrets = is_excluded_asset = is_secret_kv = None
    load_jsonc = logical_path_str = normalize_mcp_entry = parse_frontmatter = scan_excluded_nearby = secret_fingerprint = None
    slugify = split_globs = split_key_path = toml_key = toml_str = validate_contained = None

import hashlib
import json
import os
import re
import stat
import time
import tomllib
from collections.abc import Iterable
from datetime import date
from functools import partial
from pathlib import Path
from typing import Any

def parse_rule_files(path: Path, scope: str, profile: str, *, native_rule: bool = False) -> list[DiscoveredRule]:
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return []
    bname = next((path.name[:-len(s)] for s in (".instructions.md", ".mdc", ".md") if path.name.endswith(s) and len(path.name) > len(s)), path.name)
    slug = slugify(bname)
    is_override = path.name == "AGENTS.override.md"
    claude_rule = profile == "claude-code" and native_rule
    if not claude_rule and (
        path.name in _ROOT_INSTRUCTION_NAMES
        or (profile == "zed" and path.name in {".rules", "AGENT.md"})
        or (path.name == ".clinerules" and path.is_file())
    ):
        base_id = slugify(f"{scope}-{path.name}")
        sections, outside_parts, end = [], [], 0
        for match in SECTION_RE.finditer(text):
            outside_parts.append(text[end:match.start()])
            sections.append(DiscoveredRule(match.group(1), scope, "always_on", match.group(3).strip() + "\n", source_path=path, source_profile=profile, is_override=is_override))
            end = match.end()
        if not sections:
            return [DiscoveredRule(base_id, scope, "always_on", text, source_path=path, source_profile=profile, is_override=is_override)]
        outside_parts.append(text[end:])
        if outside := "".join(outside_parts).strip():
            sections.insert(0, DiscoveredRule(base_id, scope, "always_on", outside + "\n", source_path=path, source_profile=profile, is_override=is_override))
        return sections

    meta, body = parse_frontmatter(text)
    if not meta and not text.removeprefix("\ufeff").startswith("---"):
        return [DiscoveredRule(slug, scope, "always_on", text, source_path=path, source_profile=profile)]
    eff_body = body if body.strip() else text
    def mk(kind: str, globs: list[str] | None = None, desc: str = "") -> list[DiscoveredRule]:
        return [DiscoveredRule(slug, scope, kind, eff_body, globs=globs or [], description=desc, source_path=path, source_profile=profile)]

    if claude_rule:
        globs = split_globs(meta.get("paths"))
        return mk("glob_scoped" if globs else "always_on", globs)
    if profile == "kiro" and native_rule:
        inc = str(meta.get("inclusion") or "").strip().lower()
        fpat = split_globs(meta.get("fileMatchPattern"))
        kdesc = str(meta.get("description") or "").strip()
        if inc == "filematch" and fpat:
            return mk("glob_scoped", fpat, kdesc)
        if inc in ("auto", "manual", "always"):
            return mk({"auto": "model_selected", "manual": "manual", "always": "always_on"}[inc], desc=kdesc)
    trigger = str(meta.get("trigger", "")).lower()
    always = meta.get("alwaysApply") is True or trigger == "always_on"
    globs = split_globs(meta.get("globs") or meta.get("glob") or meta.get("paths") or meta.get("applyTo"))
    desc = str(meta.get("description") or "").strip()
    if profile == "antigravity" and native_rule and trigger in ("always_on", "glob", "model_decision", "manual"):
        kind = "always_on" if trigger == "always_on" else (("glob_scoped" if globs else "manual") if trigger == "glob" else ("model_selected" if trigger == "model_decision" else "manual"))
        return mk(kind, globs, desc)
    kind = (
        "always_on" if always else
        "glob_scoped" if globs else
        "manual" if trigger == "manual" else
        "model_selected" if (desc or trigger == "model_decision") else
        "manual" if path.suffix == ".mdc" else "always_on"
    )
    return mk(kind, globs, desc)


def _record_broken_symlink(p: Path, workspace: Path, home: Path, excluded: list[dict[str, str]]) -> bool:
    if p.is_symlink() and not p.exists():
        lp = logical_path_str(p, workspace, home)
        if not any(x.get("path") == lp for x in excluded):
            excluded.append({"path": lp, "reason": "broken_symlink"})
        return True
    return False


def _probe_contained_path(
    path: Path | None, auth_root: Path, label: str, *, workspace: Path, home: Path, excluded: list[dict[str, str]],
) -> Path | None:
    if path is None or not (path.exists() or path.is_symlink()) or _record_broken_symlink(path, workspace, home, excluded):
        return None
    validate_contained(path, auth_root, label)
    return path


def _iter_contained_files(
    base_dir: Path, auth_root: Path, label_prefix: str, *, workspace: Path, home: Path,
    excluded: list[dict[str, str]], record_excluded_assets: bool = False,
) -> Iterable[Path]:
    for f in sorted(base_dir.rglob("*")):
        if _record_broken_symlink(f, workspace, home, excluded):
            continue
        validate_contained(f, auth_root, f"{label_prefix}:{f.name}")
        if not f.is_file():
            continue
        if is_excluded_asset(f, base_dir):
            if record_excluded_assets:
                _append_excluded(excluded, f, workspace, home, "excluded_history_or_db_file")
            continue
        yield f


def _iter_skill_files(skill_dir: Path, auth_root: Path, skill_name: str | None = None) -> Iterable[tuple[Path, Path, bool]]:
    label = f"skill:{skill_name or skill_dir.name}"
    for p in sorted(skill_dir.rglob("*")):
        if p.is_symlink() and not p.exists():
            continue
        validate_contained(p, auth_root, label)
        if p.is_file() and not is_excluded_asset(p, skill_dir):
            rel = p.relative_to(skill_dir)
            is_exec = bool(p.stat().st_mode & stat.S_IXUSR) or ("scripts" in rel.parts and p.suffix in (".py", ".sh"))
            yield p, rel, is_exec


def compute_skill_digest(skill_dir: Path, auth_root: Path) -> str:
    h = hashlib.sha256()
    for p, rel, _ in _iter_skill_files(skill_dir, auth_root):
        h.update(rel.as_posix().encode("utf-8") + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def _discover_skills_in_dir(
    sroot: Path, auth_root: Path, *, scope: str, profile: str, skip_hidden: bool,
    workspace: Path, home: Path, excluded: list[dict[str, str]],
    seen: set[tuple[str, str]] | None = None, dir_label: str = "skills_dir",
) -> list[DiscoveredSkill]:
    probed = _probe_contained_path(sroot, auth_root, dir_label, workspace=workspace, home=home, excluded=excluded)
    if probed is None or not probed.is_dir():
        return []
    found: list[DiscoveredSkill] = []
    for entry in sorted(probed.iterdir()):
        if _probe_contained_path(entry, auth_root, f"skill:{entry.name}", workspace=workspace, home=home, excluded=excluded) is None:
            continue
        if (skip_hidden and entry.name.startswith(".")) or entry.name == "agent-skills-setup":
            continue
        smd = entry / "SKILL.md"
        if _record_broken_symlink(smd, workspace, home, excluded) or not entry.is_dir() or not (smd.exists() or smd.is_symlink()):
            continue
        validate_contained(smd, auth_root, f"skill_md:{entry.name}")
        if seen is not None:
            if (scope, entry.name) in seen:
                continue
            seen.add((scope, entry.name))
        meta, body = parse_frontmatter(smd.read_text(encoding="utf-8"))
        found.append(DiscoveredSkill(entry.name, scope, entry, meta, body, compute_skill_digest(entry, auth_root), profile, auth_root=auth_root))
    return found


def _vibe_raw_entry_to_norm_dict(item: dict[str, Any]) -> dict[str, Any]:
    out = dict(item)
    auth = item.get("auth")
    if isinstance(auth, dict) and auth.get("type") == "static" and isinstance(auth.get("api_key_env"), str):
        hdrs = dict(out.get("headers") or {}) if isinstance(out.get("headers"), dict) else {}
        hdr_name = str(auth.get("api_key_header") or "Authorization")
        hdr_fmt = str(auth.get("api_key_format") or "Bearer {token}")
        hdrs.setdefault(hdr_name, hdr_fmt.replace("{token}", f"${{{auth['api_key_env']}}}"))
        out["headers"] = hdrs
    if isinstance(item.get("command"), list) and item["command"]:
        out["command"] = str(item["command"][0])
        tail = [str(x) for x in item["command"][1:]]
        existing_args = [str(x) for x in (item.get("args") or [])]
        out["args"] = tail + existing_args
    return out


def _extract_toml_mcp_entries(doc: dict[str, Any], key_path: str) -> dict[str, NormalizedMcp]:
    cur: Any = doc
    for part in split_key_path(key_path or "mcp_servers"):
        if not isinstance(cur, dict) or part not in cur:
            return {}
        cur = cur[part]
    if isinstance(cur, list):
        out: dict[str, NormalizedMcp] = {}
        for item in cur:
            if isinstance(item, dict) and isinstance(item.get("name"), str) and item["name"].strip():
                sname = item["name"].strip()
                out[sname] = normalize_mcp_entry(sname, _vibe_raw_entry_to_norm_dict(item), "vibe_toml")
        return out
    if isinstance(cur, dict):
        return {str(k): normalize_mcp_entry(str(k), v, "codex_toml") for k, v in cur.items() if isinstance(v, dict)}
    return {}


def read_mcp_file(path: Path, key_path: str, style: str, fmt: str = "auto") -> dict[str, NormalizedMcp]:
    if not path.exists() or not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return {}
    afmt = ("toml" if path.suffix.lower() == ".toml" else "jsonc") if fmt == "auto" else fmt
    if afmt == "toml":
        return _extract_toml_mcp_entries(tomllib.loads(text), key_path or "mcp_servers")
    doc = load_jsonc(text)
    if not isinstance(doc, dict):
        return {}
    if style == "opencode" and key_path == "mcp":
        mv = doc.get("mcp")
        raw_s = mv["servers"] if (isinstance(mv, dict) and isinstance(mv.get("servers"), dict)) else (mv if isinstance(mv, dict) else {})
    else:
        raw_s = get_nested_dict(doc, split_key_path(key_path))
        if not raw_s and key_path == "/amp.mcpServers":
            raw_s = get_nested_dict(doc, ["amp", "mcpServers"])
    return {str(k): normalize_mcp_entry(str(k), v, style) for k, v in raw_s.items() if isinstance(v, dict)}


CLAUDE_STRIP_SETTINGS_KEYS = frozenset({
    "permissions", "skipDangerousModePermissionPrompt", "bypassPermissions",
    "hooks", "apiKeyHelper", "awsAuthRefresh", "awsCredentialExport", "otelHeadersHelper",
})
ANTIGRAVITY_STRIP_USER_SETTINGS = frozenset({
    "permissionPreset", "autoExecutionPolicy", "browserJsExecutionPolicy",
    "nonWorkspaceFileAccessPolicy", "enableTerminalSandbox",
    "permissionGrantsV2Migrated", "sandboxEnabledAtV2Migration",
    "remoteControlEnabled", "remoteControlHostname", "resolvedPermissions",
})
ANTIGRAVITY_STRIP_CLI_SETTINGS = frozenset({"toolPermission", "agentMode", "enableTerminalSandbox", "allowNonWorkspaceAccess"})
CODEX_STRIP_SETTINGS_KEYS = frozenset({"approval_policy", "approvals_reviewer", "sandbox_mode", "projects", "notify", "mcp_servers"})
IMPORT_NON_PORTABLE_SETTINGS_KEYS = frozenset(
    set(CLAUDE_STRIP_SETTINGS_KEYS)
    | set(ANTIGRAVITY_STRIP_USER_SETTINGS)
    | set(ANTIGRAVITY_STRIP_CLI_SETTINGS)
    | set(CODEX_STRIP_SETTINGS_KEYS)
    | {"mcpServers"}
)


def claude_project_slug(path: Path) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", str(path.resolve()))


def _strip_settings_keys(
    mapping: dict[str, Any], strip_keys: frozenset[str], *, src_path: Path,
    workspace: Path, home: Path, excluded: list[dict[str, str]], record_stripped: bool = True,
) -> dict[str, Any]:
    if record_stripped and (stripped := [k for k in mapping if k in strip_keys]):
        _append_excluded(excluded, src_path, workspace, home, f"stripped_non_portable_settings:{','.join(sorted(stripped))}")
    return {k: v for k, v in mapping.items() if k not in strip_keys}


def _strip_secret_keys_from_dict(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _strip_secret_keys_from_dict(v) for k, v in obj.items() if not SENSITIVE_KEY_RE.search(str(k))}
    return [_strip_secret_keys_from_dict(v) for v in obj] if isinstance(obj, list) else obj


def _toml_inline_value(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        return repr(val)
    if isinstance(val, (date, time)):
        # tomllib returns datetime (a date subclass), date, or time for native
        # temporal literals. Quoting them would silently change their TOML type.
        return val.isoformat()
    if isinstance(val, str):
        return toml_str(val)
    if isinstance(val, list):
        return "[" + ", ".join(_toml_inline_value(x) for x in val if x is not None) + "]"
    if isinstance(val, dict):
        return "{ " + ", ".join(f"{toml_key(str(k))} = {_toml_inline_value(v)}" for k, v in val.items() if v is not None) + " }"
    return toml_str(str(val))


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


def _scan_and_redact_dict_secrets(obj: Any, *, prefix: str = "", redact: bool = False) -> tuple[Any, list[dict[str, str]]]:
    secrets: list[dict[str, str]] = []
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            sk = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, str) and is_secret_kv(str(k), v) and (SENSITIVE_KEY_RE.search(str(k)) or SECRET_VALUE_RE.search(v)):
                secrets.append({"name": sk, "sha256_prefix": secret_fingerprint(v)})
                out[k] = f"${{{_env_var_token(str(k))}}}" if redact else v
            elif isinstance(v, str) and (u_res := inspect_url_secrets(v))[1]:
                r_url, u_sec = u_res
                secrets.extend({"name": f"{sk}:{u['name']}", "sha256_prefix": u["sha256_prefix"]} for u in u_sec)
                out[k] = r_url if redact else v
            elif isinstance(v, (dict, list)):
                out[k], ns = _scan_and_redact_dict_secrets(v, prefix=sk, redact=redact)
                secrets.extend(ns)
            else:
                out[k] = v
        return out, secrets
    if isinstance(obj, list):
        out_l: list[Any] = []
        for idx, item in enumerate(obj):
            if isinstance(item, str) and (u_res := inspect_url_secrets(item))[1]:
                r_url, u_sec = u_res
                secrets.extend({"name": f"{prefix}[{idx}]:{u['name']}", "sha256_prefix": u["sha256_prefix"]} for u in u_sec)
                out_l.append(r_url if redact else item)
            else:
                ni, ns = _scan_and_redact_dict_secrets(item, prefix=f"{prefix}[{idx}]", redact=redact)
                secrets.extend(ns)
                out_l.append(ni)
        return out_l, secrets
    return obj, secrets


def _json_utf8_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _collect_dir_doc_items(
    base_dir: Path, *, category: str, scope: str, profile: str, auth_root: Path,
    workspace: Path, home: Path, inv: ProfileInventory, prefix: str = "", subkind: str = "",
) -> None:
    probed = _probe_contained_path(base_dir, auth_root, f"{category}_dir", workspace=workspace, home=home, excluded=inv.excluded)
    if probed is None or not probed.is_dir():
        return
    for root, dirs, files in os.walk(probed, followlinks=False):
        rpath = Path(root)
        kept_dirs: list[str] = []
        for d in sorted(dirs):
            dp = rpath / d
            if d in EXCLUDED_DIR_NAMES:
                _append_excluded(inv.excluded, dp, workspace, home, "excluded_state_or_history_dir")
            elif _probe_contained_path(dp, auth_root, f"{category}:{d}", workspace=workspace, home=home, excluded=inv.excluded) is not None:
                kept_dirs.append(d)
        dirs[:] = kept_dirs
        for fname in sorted(files):
            fp = _probe_contained_path(rpath / fname, auth_root, f"{category}:{fname}", workspace=workspace, home=home, excluded=inv.excluded)
            if fp is None:
                continue
            if is_excluded_asset(fp, probed):
                _append_excluded(inv.excluded, fp, workspace, home, "excluded_history_or_db_file")
                continue
            rel = fp.relative_to(probed).as_posix()
            is_exec = os.name != "nt" and bool(fp.stat().st_mode & stat.S_IXUSR)
            inv.doc_items.append(DiscoveredDocItem(category, f"{prefix}/{rel}" if prefix else rel, scope, fp, fp.read_bytes(), profile, executable=is_exec, subkind=subkind))


def _discover_antigravity_extras(workspace: Path, home: Path, wp: bool, wu: bool, categories: set[str], inv: ProfileInventory) -> None:
    probe = partial(_probe_contained_path, workspace=workspace, home=home, excluded=inv.excluded)
    if wu:
        _record_existing_exclusions((
            (home / ".gemini/antigravity/conversations", "excluded_state_or_history_dir"),
            (home / ".gemini/antigravity/brain", "excluded_state_or_history_dir"),
            (home / ".gemini/config/.subagent_sessions", "excluded_state_or_history_dir"),
            (home / ".gemini/config/projects", "excluded_state_or_history_dir"),
            (home / ".gemini/jetski-standalone-oauth-token", "excluded_oauth_or_session_state"),
        ), workspace, home, inv.excluded)
        scan_excluded_nearby(home / ".gemini/antigravity", workspace, home, inv.excluded)

    cfg = probe(home / ".gemini/config/config.json", home, "antigravity_config_json") if wu else None
    cfg_doc = load_jsonc(cfg.read_text(encoding="utf-8")) if (cfg is not None and cfg.is_file()) else None

    if "plugins" in categories:
        for psc, pdir, proot in (("project", workspace / ".agents/plugins" if wp else None, workspace), ("user", home / ".gemini/config/plugins" if wu else None, home)):
            if (checked_dir := probe(pdir, proot, "plugins_dir")) is not None and checked_dir.is_dir():
                for entry in sorted(checked_dir.iterdir()):
                    if (checked_entry := probe(entry, proot, f"plugin:{entry.name}")) is not None and checked_entry.is_dir():
                        _collect_dir_doc_items(checked_entry, category="plugins", scope=psc, profile="antigravity", auth_root=proot, workspace=workspace, home=home, inv=inv, prefix=checked_entry.name, subkind="plugin_file")
        if cfg is not None and isinstance(cfg_doc, dict) and isinstance(cfg_doc.get("plugins"), dict) and cfg_doc["plugins"]:
            inv.doc_items.append(DiscoveredDocItem("plugins", "antigravity-plugins-registry.json", "user", cfg, _json_utf8_bytes({"plugins": _strip_secret_keys_from_dict(cfg_doc["plugins"])}), "antigravity", subkind="antigravity_plugins_registry"))

    if "manifests" in categories:
        for msc, mdir, mroot in (("project", workspace / ".agents" if wp else None, workspace), ("user", home / ".gemini/config" if wu else None, home)):
            if mdir is not None and mdir.is_dir():
                for mname in ("skills.json", "rules.json", "agents.json", "plugins.json"):
                    if (mp := probe(mdir / mname, mroot, f"manifest:{mname}")) is not None and mp.is_file():
                        inv.doc_items.append(DiscoveredDocItem("manifests", mname, msc, mp, mp.read_bytes(), "antigravity"))

    for extra_cat in ("scripts", "sidecars"):
        if extra_cat in categories and wu:
            _collect_dir_doc_items(home / ".gemini/config" / extra_cat, category=extra_cat, scope="user", profile="antigravity", auth_root=home, workspace=workspace, home=home, inv=inv)

    if "settings" in categories and wu:
        if cfg is not None and isinstance(cfg_doc, dict) and isinstance(us := cfg_doc.get("userSettings"), dict) and us:
            if kept := _strip_settings_keys(us, ANTIGRAVITY_STRIP_USER_SETTINGS, src_path=cfg, workspace=workspace, home=home, excluded=inv.excluded):
                _, sec_list = _scan_and_redact_dict_secrets(kept, prefix="userSettings", redact=False)
                inv.doc_items.append(DiscoveredDocItem("settings", "config-user-settings.json", "user", cfg, _json_utf8_bytes({"userSettings": kept}), "antigravity", subkind="antigravity_config_settings", secrets=sec_list))
        if (cli_st := probe(home / ".gemini/antigravity-cli/settings.json", home, "antigravity_cli_settings")) is not None and cli_st.is_file():
            if isinstance(sdoc := load_jsonc(cli_st.read_text(encoding="utf-8")), dict) and sdoc:
                if kept := _strip_settings_keys(sdoc, ANTIGRAVITY_STRIP_CLI_SETTINGS, src_path=cli_st, workspace=workspace, home=home, excluded=inv.excluded, record_stripped=False):
                    _, sec_list = _scan_and_redact_dict_secrets(kept, redact=False)
                    inv.doc_items.append(DiscoveredDocItem("settings", "cli-settings.json", "user", cli_st, _json_utf8_bytes(kept), "antigravity", subkind="antigravity_cli_settings", secrets=sec_list))
        if (cli_kb := probe(home / ".gemini/antigravity-cli/keybindings.json", home, "antigravity_cli_keybindings")) is not None and cli_kb.is_file() and cli_kb.read_text(encoding="utf-8").strip():
            inv.doc_items.append(DiscoveredDocItem("settings", "cli-keybindings.json", "user", cli_kb, cli_kb.read_bytes(), "antigravity", subkind="antigravity_cli_keybindings"))


def _discover_claude_extras(pp: ProfilePaths, workspace: Path, home: Path, wp: bool, wu: bool, categories: set[str], inv: ProfileInventory) -> None:
    probe = partial(_probe_contained_path, workspace=workspace, home=home, excluded=inv.excluded)
    cchome = pp.user_product_root or (home / ".claude")
    croot = pp.contained_root(cchome, "user", workspace, home)
    if wu:
        _record_existing_exclusions((
            (cchome / "plugins/cache", "excluded_state_or_history_dir"),
            (cchome / "plugins/store", "excluded_state_or_history_dir"),
            (cchome / "plugins/plugin-directory-cache-v2.json", "excluded_cache_file"),
        ), workspace, home, inv.excluded)

    if "hooks" in categories and wp and (local_st := probe(workspace / ".claude/settings.local.json", workspace, "claude_local_hooks")) is not None and local_st.is_file():
        if isinstance(doc := load_jsonc(local_st.read_text(encoding="utf-8")), dict) and doc.get("hooks"):
            inv.doc_items.append(DiscoveredDocItem("hooks", "claude-hooks.local.json", "project", local_st, _json_utf8_bytes({"hooks": doc["hooks"]}), "claude-code", subkind="claude_local_hooks_json"))

    if "settings" in categories:
        for ssc, spth, sroot in (("project", workspace / ".claude/settings.json" if wp else None, workspace), ("project", workspace / ".claude/settings.local.json" if wp else None, workspace), ("user", cchome / "settings.json" if wu else None, croot)):
            if (checked_st := probe(spth, sroot, f"claude_settings:{spth.name}" if spth else "claude_settings")) is not None and checked_st.is_file():
                if isinstance(sdoc := load_jsonc(checked_st.read_text(encoding="utf-8")), dict) and (kept := _strip_settings_keys(sdoc, CLAUDE_STRIP_SETTINGS_KEYS, src_path=checked_st, workspace=workspace, home=home, excluded=inv.excluded)):
                    _, sec_list = _scan_and_redact_dict_secrets(kept.get("env", {}), prefix="env", redact=False)
                    inv.doc_items.append(DiscoveredDocItem("settings", checked_st.name, ssc, checked_st, _json_utf8_bytes(kept), "claude-code", subkind="claude_settings", secrets=sec_list))

    if "plugins" in categories and wu:
        for fname in ("installed_plugins.json", "known_marketplaces.json"):
            if (plug_p := probe(cchome / "plugins" / fname, croot, f"claude_plugin:{fname}")) is not None and plug_p.is_file():
                inv.doc_items.append(DiscoveredDocItem("plugins", fname, "user", plug_p, plug_p.read_bytes(), "claude-code", subkind="claude_plugin_registry"))

    if "memory" in categories and wp and (mem_dir := probe(cchome / "projects" / claude_project_slug(workspace) / "memory", croot, "claude_project_memory")) is not None and mem_dir.is_dir():
        for f in _iter_contained_files(mem_dir, croot, "claude_memory", workspace=workspace, home=home, excluded=inv.excluded):
            if f.suffix == ".md":
                inv.doc_items.append(DiscoveredDocItem("memory", f.relative_to(mem_dir).as_posix(), "project", f, f.read_bytes(), "claude-code", subkind="claude_project_memory"))


def _discover_codex_extras(pp: ProfilePaths, workspace: Path, home: Path, wp: bool, wu: bool, categories: set[str], inv: ProfileInventory) -> None:
    probe = partial(_probe_contained_path, workspace=workspace, home=home, excluded=inv.excluded)
    chome = pp.user_mcp.parent if pp.user_mcp else (home / ".codex")
    croot = pp.contained_root(chome, "user", workspace, home)
    if wu:
        _record_existing_exclusions((
            (chome / "memories", "excluded_generated_memory"),
            (chome / "memories_v2", "excluded_generated_memory"),
            (chome / "auth.json", "excluded_oauth_or_session_state"),
            (chome / "archived_sessions", "excluded_state_or_history_dir"),
        ), workspace, home, inv.excluded)

    if "scripts" in categories and wu:
        _collect_dir_doc_items(chome / "scripts", category="scripts", scope="user", profile="codex", auth_root=croot, workspace=workspace, home=home, inv=inv)

    if "hooks" in categories:
        for rsc, rdir, rroot in (("project", workspace / ".codex/rules" if wp else None, workspace), ("user", chome / "rules" if wu else None, croot)):
            if (checked_rdir := probe(rdir, rroot, "codex_rules_dir")) is not None and checked_rdir.is_dir():
                for f in _iter_contained_files(checked_rdir, rroot, "codex_rule", workspace=workspace, home=home, excluded=inv.excluded):
                    if f.suffix == ".rules":
                        inv.doc_items.append(DiscoveredDocItem("hooks", f.relative_to(checked_rdir).as_posix(), rsc, f, f.read_bytes(), "codex", subkind="codex_policy_rule"))

    if "settings" in categories:
        for ssc, cpth, sroot in (("project", pp.proj_mcp if wp else None, workspace), ("user", pp.user_mcp if wu else None, croot)):
            if (checked_cfg := probe(cpth, sroot, f"codex_settings:{cpth.name}" if cpth else "codex_settings")) is not None and checked_cfg.is_file() and (text := checked_cfg.read_text(encoding="utf-8")).strip():
                if kept := _strip_settings_keys(tomllib.loads(text), CODEX_STRIP_SETTINGS_KEYS, src_path=checked_cfg, workspace=workspace, home=home, excluded=inv.excluded):
                    _, sec_list = _scan_and_redact_dict_secrets(kept, redact=False)
                    if rendered := render_toml_document(kept):
                        inv.doc_items.append(DiscoveredDocItem("settings", "config.toml", ssc, checked_cfg, rendered.encode("utf-8"), "codex", subkind="codex_toml_settings", secrets=sec_list))


def _scan_declared_exclusions(pp: ProfilePaths, workspace: Path, home: Path, wp: bool, wu: bool, inv: ProfileInventory) -> None:
    seen = {x["path"] for x in inv.excluded}
    scan_dirs = [workspace / f".{pp.profile.split('-')[0]}", home / f".{pp.profile.split('-')[0]}"]
    for cand_path in (
        pp.proj_doc, pp.proj_rules, pp.proj_skills, pp.proj_cmds, pp.proj_agents, pp.proj_workflows, pp.proj_hooks, pp.proj_mcp,
        pp.user_doc, pp.user_rules, pp.user_skills, pp.user_cmds, pp.user_agents, pp.user_workflows, pp.user_hooks, pp.user_mcp, pp.user_memory,
    ):
        if cand_path is not None:
            pdir = cand_path.parent if cand_path.suffix else cand_path
            if pdir not in scan_dirs and pdir not in (workspace, home):
                scan_dirs.append(pdir)
    if pp.user_product_root is not None and pp.user_product_root not in scan_dirs:
        scan_dirs.append(pp.user_product_root)
    if pp.profile == "antigravity":
        scan_dirs.extend(d for d in (home / ".gemini/antigravity", home / ".gemini/config") if d not in scan_dirs)
    for sdir in scan_dirs:
        is_w = sdir.is_relative_to(workspace)
        if (wp and is_w) or (wu and not is_w):
            scan_excluded_nearby(sdir, workspace, home, inv.excluded)
    if wp:
        scan_excluded_nearby(workspace, workspace, home, inv.excluded)
    if wu:
        for rel_p, reason in pp.excluded_user_paths:
            cand = home / rel_p
            if cand.exists() or cand.is_symlink():
                lp = logical_path_str(cand, workspace, home)
                if lp not in seen:
                    _append_excluded(inv.excluded, cand, workspace, home, reason)
                    seen.add(lp)


# Leave room under the 255-byte component limit for atomic_write_bytes' temporary suffix.
_RULE_LEAF_BYTES = 224
_GENERATED_RULE_ID_BYTES = _RULE_LEAF_BYTES - len(".instructions.md")
