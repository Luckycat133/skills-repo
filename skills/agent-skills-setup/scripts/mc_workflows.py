from __future__ import annotations

import argparse
import contextlib  # noqa: F401
import datetime  # noqa: F401
import errno  # noqa: F401
import functools  # noqa: F401
import hashlib  # noqa: F401
import json  # noqa: F401
import os
from pathlib import Path, PurePosixPath, PureWindowsPath  # noqa: F401
import re  # noqa: F401
import shutil  # noqa: F401
import stat
import sys
import tempfile  # noqa: F401
from typing import Any

import types as _types
import sys as _sys
import pathlib as _pathlib
_here = str(_pathlib.Path(__file__).resolve().parent)
if _here not in _sys.path:
    _sys.path.insert(0, _here)
import mc_workflows_ops as _wops  # noqa: E402, F401
import mc_workflows_bundle as _wbnd  # noqa: E402, F401

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import mc_discovery as _DISCOVERY  # noqa: E402
import mc_fs_safety as _FS  # noqa: E402
import mc_parsers as _PARSERS  # noqa: E402
import mc_writers as _WRITERS  # noqa: E402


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


def _rebind_wf(submod) -> None:
    ns = globals()
    owner_mod_name = getattr(submod, "__name__", "")
    for name, val in list(vars(submod).items()):
        if name.startswith("__") or name == "_wf":
            continue
        rebound = _rebind_callable(val, ns, owner_mod_name)
        ns[name] = rebound


def _wf() -> Any:
    return sys.modules[__name__]


_rebind_wf(_wops)
_rebind_wf(_wbnd)
CANONICAL_PROFILES = _DISCOVERY.CANONICAL_PROFILES
DiscoveredDocItem = _DISCOVERY.DiscoveredDocItem
DiscoveredEnvFile = _DISCOVERY.DiscoveredEnvFile
DiscoveredRule = _DISCOVERY.DiscoveredRule
DiscoveredSkill = _DISCOVERY.DiscoveredSkill
ProfileInventory = _DISCOVERY.ProfileInventory
configured_product_roots = _DISCOVERY.configured_product_roots
get_profile_paths = _DISCOVERY.get_profile_paths
resolve_profile = _DISCOVERY.resolve_profile
rule_deferral = _DISCOVERY.rule_deferral

SafetyRefusalError = _FS.SafetyRefusalError
_lexical_abs = _FS._lexical_abs
_resolve_cli_endpoint = _FS._resolve_cli_endpoint
ensure_dir = _FS.ensure_dir
hmac_sha256_hex = _FS.hmac_sha256_hex
is_inside_autoload_dir = _FS.is_inside_autoload_dir
sha256_bytes = _FS.sha256_bytes
validate_contained = _FS.validate_contained

get_nested_dict = _PARSERS.get_nested_dict
is_project_dotenv = _PARSERS.is_project_dotenv
load_jsonc = _PARSERS.load_jsonc
normalize_mcp_entry = _PARSERS.normalize_mcp_entry
parse_dotenv_secrets = _PARSERS.parse_dotenv_secrets
parse_frontmatter = _PARSERS.parse_frontmatter
render_toml_document = getattr(_PARSERS, "render_toml_document", None) or _WRITERS.render_toml_document
serialize_mcp_for_json_style = _PARSERS.serialize_mcp_for_json_style
split_key_path = _PARSERS.split_key_path

SUBKIND_OWNER_PROFILE = _WRITERS.SUBKIND_OWNER_PROFILE
USER_ONLY_DOC_CATEGORIES = _WRITERS.USER_ONLY_DOC_CATEGORIES
USER_ONLY_DOC_SUBKINDS = _WRITERS.USER_ONLY_DOC_SUBKINDS
_WriteCtx = _WRITERS._WriteCtx
_load_claude_settings_payload = _WRITERS._load_claude_settings_payload
_load_codex_settings_payload = _WRITERS._load_codex_settings_payload
_prepare_resource_bytes = _WRITERS._prepare_resource_bytes
_redact_resource = _WRITERS._redact_resource
_resource_contains_secrets = _WRITERS._resource_contains_secrets
_scan_and_redact_dict_secrets = _WRITERS._scan_and_redact_dict_secrets
_synthesize_skill_frontmatter = _WRITERS._synthesize_skill_frontmatter
_write_or_compare_target_bytes = _WRITERS._write_or_compare_target_bytes
_write_skill_to_directory = _WRITERS._write_skill_to_directory
apply_doc_item_to_target = _WRITERS.apply_doc_item_to_target
apply_mcp_servers_to_file = _WRITERS.apply_mcp_servers_to_file
apply_rule_to_target = _WRITERS.apply_rule_to_target
apply_skill_to_target = _WRITERS.apply_skill_to_target
checked_doc_name = _WRITERS.checked_doc_name
write_managed_file = _WRITERS.write_managed_file


def _mc() -> Any:
    mc_file = str((Path(__file__).resolve().parent / "migrate_context.py").resolve())
    for cand in reversed(list(sys.modules.values())):
        if cand is not None and getattr(cand, "__file__", None) == mc_file and hasattr(cand, "BackupManager"):
            return cand
    return None


def _call_mc(name: str, *args: Any, **kwargs: Any) -> Any:
    mc = _mc()
    if mc is not None and hasattr(mc, name):
        return getattr(mc, name)(*args, **kwargs)
    for fallback in (_WRITERS, _DISCOVERY, _FS):
        if hasattr(fallback, name):
            return getattr(fallback, name)(*args, **kwargs)
    raise AttributeError(name)


def _mc_attr(name: str, default: Any) -> Any:
    mc = _mc()
    if mc is not None and hasattr(mc, name):
        return getattr(mc, name)
    return default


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


def parse_categories(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("parse_categories", *args, **kwargs)


def is_excluded_asset(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("is_excluded_asset", *args, **kwargs)


def logical_path_str(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("logical_path_str", *args, **kwargs)


def discover_profile(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("discover_profile", *args, **kwargs)


def _iter_skill_files(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("_iter_skill_files", *args, **kwargs)


def _discover_skills_in_dir(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("_discover_skills_in_dir", *args, **kwargs)


def _iter_contained_files(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("_iter_contained_files", *args, **kwargs)


def read_mcp_file(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("read_mcp_file", *args, **kwargs)


def _load_json_dict(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("_load_json_dict", *args, **kwargs)


def _json_utf8_bytes(*args: Any, **kwargs: Any) -> Any:
    return _call_mc("_json_utf8_bytes", *args, **kwargs)


SCHEMA_VERSION = _mc_attr("SCHEMA_VERSION", "0.13.0")
PROFILE_ALIASES = _mc_attr("PROFILE_ALIASES", _DISCOVERY.PROFILE_ALIASES)
_RULE_LEAF_BYTES = _mc_attr("_RULE_LEAF_BYTES", 224)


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
def infer_mcp_style_from_key(key_path: str, fmt: str, path: Path) -> str:
    if fmt == "toml" or path.suffix.lower() == ".toml":
        return "codex_toml"
    parts = split_key_path(key_path)
    leaf = parts[-1] if parts else ""
    if parts == ["mcp", "servers"] or leaf == "mcp" or "opencode" in path.name:
        return "opencode"
    if parts == ["servers"] or (".vscode" in path.parts and leaf == "servers"):
        return "vscode"
    if leaf == "context_servers":
        return "zed"
    if ".gemini" in path.parts and path.name == "settings.json":
        return "gemini-cli"
    if "windsurf" in path.parts:
        return "windsurf"
    return "antigravity" if "antigravity" in path.parts else "mcpServers"


def cmd_patch_mcp(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    ws_lex, home_lex = _lexical_abs(args.workspace), _lexical_abs(args.home)
    ws, home = ws_lex.resolve(), home_lex.resolve()
    src_lex, _ = _resolve_cli_endpoint(args.src_file, ws_lex=ws_lex, ws=ws, home_lex=home_lex, home=home, label="patch_mcp_src")
    src_f = src_lex.resolve()
    if not src_f.is_file():
        raise SafetyRefusalError("missing_src_file", f"Source MCP file does not exist: {src_f}")
    dst_f, dst_auth = _resolve_cli_endpoint(args.dst_file, ws_lex=ws_lex, ws=ws, home_lex=home_lex, home=home, label="patch_mcp_dst", forbid_root=True)
    s_style = infer_mcp_style_from_key(args.src_key_path, args.src_format, src_f)
    dst_key = args.dst_key_path or ("mcp_servers" if args.dst_format == "toml" or dst_f.suffix.lower() == ".toml" else "mcpServers")
    d_style = infer_mcp_style_from_key(dst_key, args.dst_format, dst_f)
    wanted_servers = None if args.servers is None else list(dict.fromkeys(x.strip() for x in args.servers.split(",") if x.strip()))
    if wanted_servers == []:
        raise SafetyRefusalError("invalid_servers", "Specify at least one server name for --servers, or omit it to patch all.")
    selected = list(read_mcp_file(src_f, args.src_key_path, s_style, fmt=args.src_format).values())
    missing_servers: list[dict[str, Any]] = []
    if wanted_servers is not None:
        by_name = {s.name: s for s in selected}
        selected = [by_name[w] for w in wanted_servers if w in by_name]
        missing_servers = [act("mcp", w, "deferred", dst_f, reason="server_not_found") for w in wanted_servers if w not in by_name]
    backups = BackupManager(Path(args.backup_dir) if args.backup_dir else None, home=home, workspace=ws, dry_run=args.dry_run)
    warnings: list[dict[str, Any]] = []
    res = apply_mcp_servers_to_file(
        selected, dst_path=dst_f, dst_key_path=dst_key, dst_style=d_style, dst_fmt=args.dst_format,
        redact_secrets=args.redact_secrets, allow_git_tracked_secrets=args.allow_git_tracked_secrets,
        claude_local_fallback_file=None, workspace=ws, auth_root=dst_auth, backups=backups, warnings=warnings, dry_run=args.dry_run,
        preserve_json_target_shapes=True,
    )
    all_actions = [*missing_servers, *res]
    return _subcommand_outcome_payload("patch-mcp", args, all_actions, backups, warnings, deferred=[a for a in all_actions if a["outcome"] == "deferred"])


def cmd_sync_skills(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    """Copy verified SKILL.md folders from any profile or directory to any tool's skills dir."""
    if (args.src_dir is None) == (args.src_profile is None):
        raise SafetyRefusalError("invalid_skill_source", "Provide exactly one of --src-dir or --src-profile.")
    wanted = None if args.skills is None else [x.strip() for x in args.skills.split(",") if x.strip()]
    if wanted == []:
        raise SafetyRefusalError("invalid_skills", "Specify at least one name for --skills, or omit it to sync all.")
    ws_lex, home_lex = _lexical_abs(args.workspace), _lexical_abs(args.home)
    ws, home = ws_lex.resolve(), home_lex.resolve()
    dst_root, dst_parent_auth = _resolve_cli_endpoint(args.dst_dir, ws_lex=ws_lex, ws=ws, home_lex=home_lex, home=home, label="sync_skills_dst", forbid_root=True)
    dst_auth_root = dst_parent_auth if dst_parent_auth in (ws, home) else dst_root.resolve(strict=False)

    excluded: list[dict[str, str]] = []
    if args.src_dir is not None:
        src_lex, src_parent_auth = _resolve_cli_endpoint(args.src_dir, ws_lex=ws_lex, ws=ws, home_lex=home_lex, home=home, label="sync_skills_src")
        src_root = src_lex.resolve()
        if not src_root.is_dir():
            raise SafetyRefusalError("missing_src_dir", f"Source skills directory does not exist: {src_root}")
        src_auth = src_parent_auth if src_parent_auth in (ws, home) else src_root
        skills = _discover_skills_in_dir(src_root, src_auth, scope="custom", profile="custom", skip_hidden=True, workspace=ws, home=home, excluded=excluded, dir_label="sync_skills_src")
    else:
        inv = discover_profile(args.src_profile, ws, home, args.scope, {"skills"})
        skills = inv.skills
        excluded.extend(inv.excluded)

    actions: list[dict[str, Any]] = []
    by_name: dict[str, list[DiscoveredSkill]] = {}
    for s in skills:
        by_name.setdefault(s.name, []).append(s)
    target_names = list(dict.fromkeys(wanted)) if wanted is not None else list(by_name.keys())

    backups = BackupManager(Path(args.backup_dir) if args.backup_dir else None, home=home, workspace=ws, dry_run=args.dry_run)
    warnings: list[dict[str, Any]] = []
    for name in target_names:
        cands = by_name.get(name)
        if not cands:
            actions.append(act("skills", name, "deferred", dst_root / name, reason="skill_not_found"))
            continue
        sk = cands[0]
        if any(other.digest != sk.digest for other in cands[1:]):
            actions.append(act("skills", name, "conflict", dst_root / name, reason="conflicting_skill_variants_across_scopes"))
            continue
        dst_dir = dst_root / sk.name
        validate_contained(dst_dir, dst_auth_root, f"target_skill:{sk.name}")
        if dst_dir.resolve(strict=False) == sk.directory.resolve(strict=False):
            actions.append(act("skills", sk.name, "noop", dst_dir))
            continue
        alt_md, notes = _synthesize_skill_frontmatter(sk) if args.synthesize_frontmatter else (None, [])
        actions.append(_write_skill_to_directory(
            sk, dst_dir, dst_auth_root, alt_md=alt_md, notes=notes, auth_src=sk.auth_root or (ws if sk.scope == "project" else home),
            allow_git_tracked_secrets=args.allow_git_tracked_secrets, backups=backups,
            warnings=warnings, dry_run=args.dry_run, redact_secrets=args.redact_secrets,
        ))
    return _subcommand_outcome_payload("sync-skills", args, actions, backups, warnings, deferred=[a for a in actions if a["outcome"] == "deferred"], excluded=excluded)


def cmd_copy_files(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    """Generic out-of-band full-copy primitive (never symlinks) for any file or directory."""
    ws_lex, home_lex = _lexical_abs(args.workspace), _lexical_abs(args.home)
    ws, home = ws_lex.resolve(), home_lex.resolve()
    src_raw = Path(args.src).expanduser()
    if src_raw.is_symlink() and not src_raw.exists():
        raise SafetyRefusalError("broken_symlink", f"Source is a broken symlink: {src_raw}")
    if not src_raw.exists():
        raise SafetyRefusalError("missing_src", f"Source path does not exist: {src_raw}")
    src_lex, src_parent_auth = _resolve_cli_endpoint(src_raw, ws_lex=ws_lex, ws=ws, home_lex=home_lex, home=home, label="copy_files_src")
    src = src_lex.resolve()
    src_auth = src_parent_auth if src_parent_auth in (ws, home) else (src.parent if src.is_file() else src)
    dst_lex, dst_parent_auth = _resolve_cli_endpoint(args.dst, ws_lex=ws_lex, ws=ws, home_lex=home_lex, home=home, label="copy_files_dst", forbid_root=True)
    if src.is_dir() and src in dst_lex.resolve(strict=False).parents:
        raise SafetyRefusalError("copy_destination_under_source", "Choose a copy destination outside the source directory.")

    backups = BackupManager(Path(args.backup_dir) if args.backup_dir else None, home=home, workspace=ws, dry_run=args.dry_run)
    warnings: list[dict[str, Any]] = []
    excluded: list[dict[str, str]] = []
    actions: list[dict[str, Any]] = []
    ctx = _WriteCtx(backups=backups, warnings=warnings, dry_run=args.dry_run, allow_git_tracked_secrets=args.allow_git_tracked_secrets)

    def _copy_one(src_file: Path, dst_file: Path, dst_auth: Path, item_name: str) -> dict[str, Any]:
        validate_contained(dst_file, dst_auth, f"copy_files_dst:{item_name}")
        for parent in dst_file.parents:
            if parent.is_file():
                return act("files", item_name, "conflict", dst_file, reason="destination_parent_is_file")
            if parent.is_dir():
                break
        data, _, has_sec = _prepare_resource_bytes(src_file.read_bytes(), args.redact_secrets)
        exe = os.name != "nt" and bool(src_file.stat().st_mode & stat.S_IXUSR)
        return _write_or_compare_target_bytes("files", item_name, dst_file, data, auth_root=dst_auth, ctx=ctx, src_path=src_file, has_secrets=has_sec, executable=exe, check_exec_mode=True, conflict_reason="existing_target_file_differs")

    if src.is_file():
        dst_file = (dst_lex / src.name) if (dst_lex.exists() and dst_lex.is_dir()) else dst_lex
        dst_auth = dst_parent_auth if dst_parent_auth in (ws, home) else dst_file.parent.resolve(strict=False)
        actions.append(_copy_one(src, dst_file, dst_auth, src.name))
    elif src.is_dir():
        dst_auth = dst_parent_auth if dst_parent_auth in (ws, home) else dst_lex.resolve(strict=False)
        validate_contained(dst_lex, dst_auth, "copy_files_dst_dir")
        for p in _iter_contained_files(src, src_auth, "copy_files_src", workspace=ws, home=home, excluded=excluded, record_excluded_assets=True):
            rel = p.relative_to(src)
            actions.append(_copy_one(p, dst_lex / rel, dst_auth, rel.as_posix()))

    return _subcommand_outcome_payload("copy-files", args, actions, backups, warnings, excluded=excluded)


