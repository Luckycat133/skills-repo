from __future__ import annotations

import contextlib  # noqa: F401
import datetime  # noqa: F401
import errno  # noqa: F401
import functools  # noqa: F401
import hashlib  # noqa: F401
import json
import re
import shutil  # noqa: F401
import stat  # noqa: F401
import sys
import tempfile  # noqa: F401
from pathlib import Path, PurePosixPath, PureWindowsPath  # noqa: F401
from typing import Any

import types as _types
import sys as _sys
import pathlib as _pathlib
_here = str(_pathlib.Path(__file__).resolve().parent)
if _here not in _sys.path:
    _sys.path.insert(0, _here)
import mc_writers_targets as _wt  # noqa: E402, F401
import mc_writers_sync as _ws  # noqa: E402, F401

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import mc_discovery as _DISCOVERY  # noqa: E402
import mc_fs_safety as _FS  # noqa: E402
import mc_parsers as _PARSERS  # noqa: E402


def _rebind_callable(val, ns, owner_mod_name):
    wrapped = getattr(val, "__wrapped__", None)
    if wrapped is not None and getattr(wrapped, "__module__", None) == owner_mod_name:
        rebound_inner = _rebind_callable(wrapped, ns, owner_mod_name)
        if isinstance(rebound_inner, _types.FunctionType):
            rebound_inner.__module__ = owner_mod_name
        code_names = getattr(getattr(val, "__code__", None), "co_names", ())
        if getattr(val, "__module__", "") == "contextlib" or "_GeneratorContextManager" in code_names:
            import contextlib as _cl
            res = _cl.contextmanager(rebound_inner)
            res.__module__ = owner_mod_name
            if getattr(res, "__wrapped__", None) is not None:
                res.__wrapped__.__module__ = owner_mod_name
            return res
        if hasattr(val, "cache_clear") and hasattr(val, "cache_info"):
            from functools import lru_cache as _lru
            res = _lru(maxsize=val.cache_info().maxsize)(rebound_inner)
            res.__module__ = owner_mod_name
            if getattr(res, "__wrapped__", None) is not None:
                res.__wrapped__.__module__ = owner_mod_name
            return res
        return rebound_inner
    if isinstance(val, _types.FunctionType) and val.__module__ == owner_mod_name:
        fn = _types.FunctionType(val.__code__, ns, val.__name__, val.__defaults__, val.__closure__)
        fn.__module__ = owner_mod_name
        fn.__kwdefaults__ = val.__kwdefaults__
        fn.__annotations__ = dict(getattr(val, "__annotations__", {}))
        fn.__doc__ = val.__doc__
        return fn
    if isinstance(val, type) and val.__module__ == owner_mod_name:
        cls_dict = {}
        for attr_k, attr_v in vars(val).items():
            if attr_k in ("__dict__", "__weakref__"):
                continue
            if isinstance(attr_v, _types.FunctionType) or getattr(attr_v, "__wrapped__", None) is not None:
                cls_dict[attr_k] = _rebind_callable(attr_v, ns, owner_mod_name)
            else:
                cls_dict[attr_k] = attr_v
        cloned_cls = type(val.__name__, val.__bases__, cls_dict)
        cloned_cls.__module__ = owner_mod_name
        return cloned_cls
    return val


def _rebind_module_into_self(submod) -> None:
    ns = globals()
    owner_mod_name = getattr(submod, "__name__", "")
    for name, val in list(vars(submod).items()):
        if name.startswith("__"):
            continue
        rebound = _rebind_callable(val, ns, owner_mod_name)
        ns[name] = rebound


def _w() -> Any:
    return sys.modules[__name__]


_rebind_module_into_self(_wt)
_rebind_module_into_self(_ws)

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
    for cand in reversed(list(sys.modules.values())):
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



