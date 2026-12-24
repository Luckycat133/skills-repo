from __future__ import annotations

import argparse
import contextlib
from datetime import datetime, timezone
import errno
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
from typing import Any, Callable, Iterable

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import mc_discovery as _DISCOVERY  # noqa: E402
import mc_fs_safety as _FS  # noqa: E402
import mc_parsers as _PARSERS  # noqa: E402
import mc_writers as _WRITERS  # noqa: E402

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
    for name in ("native_rules_export_failure", "migrate_context_lock_test", "migrate_context_test", "__main__", "migrate_context"):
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


def cmd_inspect(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    if getattr(args, "list_profiles", False):
        return {"ok": True, "command": "inspect", "version": SCHEMA_VERSION, "canonical_profiles": list(CANONICAL_PROFILES), "aliases": PROFILE_ALIASES}, 0
    _require_nonempty_csv(args.profiles, code="invalid_profiles", message="Specify one or more profile names or 'all' for --profiles.")
    _require_nonempty_csv(args.categories, code="invalid_categories", message="Specify one or more category names or 'all' for --categories.")
    ws, home = _resolve_ws_home(args)
    invs = select_profiles(args.profiles, ws, home, args.scope, parse_categories(args.categories))
    profiles_out = []
    totals_by_cat: dict[str, int] = {}
    for inv in invs:
        mcp_items = [
            {"name": s.name, "scope": sc, "transport": s.transport, "has_secrets": s.secret_summary()[0], "secrets": s.secret_summary()[1], "stripped_grants": s.stripped_grants}
            for sc in ("project", "user") for s in inv.mcp_servers[sc]
        ]
        other_counts: dict[str, int] = {}
        for d in inv.doc_items:
            other_counts[d.category] = other_counts.get(d.category, 0) + 1
        counts = {"instructions": len(inv.rules), "skills": len(inv.skills), "mcp": len(mcp_items), "env_secrets": len(inv.env_files), **other_counts, "excluded": len(inv.excluded)}
        for k, v in counts.items():
            if k != "excluded":
                totals_by_cat[k] = totals_by_cat.get(k, 0) + v
        if getattr(args, "summary", False):
            secret_keys = [
                *[f"mcp:{m['name']}:{s['name']}" for m in mcp_items for s in m["secrets"]],
                *[f"env:{e.name}:{s['name']}" for e in inv.env_files for s in e.secrets],
                *[f"{d.category}:{d.name}:{s['name']}" for d in inv.doc_items for s in d.secrets],
            ]
            profiles_out.append({"profile": inv.profile, "counts": counts, "secret_keys": secret_keys})
            continue
        other_items = [
            {
                "category": d.category, "name": d.name, "scope": d.scope, "source": logical_path_str(d.path, ws, home),
                **({"subkind": d.subkind} if d.subkind else {}),
                **({"has_secrets": True, "secrets": d.secrets} if d.secrets else {}),
            }
            for d in inv.doc_items
        ]
        profiles_out.append({
            "profile": inv.profile, "counts": counts,
            "instructions": [{"id": r.slug, "scope": r.scope, "kind": r.kind, "globs": r.globs, "source": logical_path_str(r.source_path, ws, home)} for r in inv.rules],
            "skills": [{"name": s.name, "scope": s.scope, "sha256_prefix": s.digest[:8], "source": logical_path_str(s.directory, ws, home)} for s in inv.skills],
            "mcp": mcp_items, "other_items": other_items,
            "env_secrets": [{"file": e.name, "scope": e.scope, "has_secrets": bool(e.secrets), "secrets": e.secrets} for e in inv.env_files],
            "excluded": inv.excluded,
        })
    return {"ok": True, "command": "inspect", "version": SCHEMA_VERSION, "scope": args.scope, "totals": {"profiles": len(profiles_out), "by_category": totals_by_cat}, "profiles": profiles_out}, 0


_CANONICAL_HOOK_EVENT_MAP: dict[str, list[str]] = {
    "PreToolUse": ["beforeShellExecution", "beforeMCPExecution", "PreToolUse"],
    "PostToolUse": ["afterFileEdit", "afterShellExecution", "PostToolUse"],
    "Stop": ["stop", "Stop"],
    "SessionStart": ["SessionStart", "sessionStart"],
    "UserPromptSubmit": ["beforeSubmitPrompt", "UserPromptSubmit"],
}
_HOOK_PROFILES_WITH_PREVIEW = frozenset({"claude-code", "cursor", "antigravity", "kiro"})


def _extract_hook_event_keys(obj: Any) -> list[str]:
    events: list[str] = []
    seen: set[str] = set()

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k in _CANONICAL_HOOK_EVENT_MAP or k in {
                    "beforeShellExecution", "beforeMCPExecution", "afterFileEdit",
                    "afterShellExecution", "stop", "sessionStart", "beforeSubmitPrompt",
                }:
                    if k not in seen:
                        seen.add(k)
                        events.append(k)
                _walk(v)
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    _walk(obj)
    return events


def _preview_cross_ide_hook_mapping(
    raw_bytes: bytes, src_profile: str | None, dst_profile: str | None,
) -> dict[str, Any]:
    src = (src_profile or "").strip().lower()
    dst = (dst_profile or "").strip().lower()
    if src not in _HOOK_PROFILES_WITH_PREVIEW and dst not in _HOOK_PROFILES_WITH_PREVIEW:
        return {}
    try:
        text = raw_bytes.decode("utf-8", errors="strict")
        parsed = load_jsonc(text)
    except Exception:
        return {}
    if not isinstance(parsed, dict):
        return {}
    raw_events = _extract_hook_event_keys(parsed)
    if not raw_events:
        return {}
    mapped: dict[str, list[str]] = {}
    reverse_lookup: dict[str, str] = {}
    for canon, variants in _CANONICAL_HOOK_EVENT_MAP.items():
        for v in variants:
            reverse_lookup[v.lower()] = canon
    for ev in raw_events:
        canon = reverse_lookup.get(ev.lower(), ev)
        targets = _CANONICAL_HOOK_EVENT_MAP.get(canon, [ev])
        if dst == "cursor":
            chosen = [t for t in targets if t != canon] or targets
        elif dst == "claude-code":
            chosen = [canon]
        else:
            chosen = targets
        mapped[ev] = chosen
    return {"source_profile": src, "target_profile": dst, "events": mapped}


def _fingerprint_value(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hmac_sha256_hex(raw, 8)


def _inventory_comparable_entries(
    inv: ProfileInventory, scope: str, wanted_cats: set[str],
) -> dict[str, dict[str, str]]:
    entries: dict[str, dict[str, str]] = {cat: {} for cat in wanted_cats}
    if "instructions" in wanted_cats:
        for r in inv.rules:
            if scope != "all" and r.scope != scope:
                continue
            key = f"{r.scope}:{r.slug}"
            body_digest = hashlib.sha256(r.body.strip().encode("utf-8")).hexdigest()[:16]
            entries["instructions"][key] = _fingerprint_value({
                "kind": r.kind, "globs": r.globs, "description": r.description.strip(),
                "is_override": r.is_override, "digest": body_digest,
            })
    if "skills" in wanted_cats:
        for s in inv.skills:
            if scope != "all" and s.scope != scope:
                continue
            key = f"{s.scope}:{s.name}"
            entries["skills"][key] = s.digest[:8]
    if "mcp" in wanted_cats:
        for sc in ("project", "user"):
            if scope != "all" and sc != scope:
                continue
            for srv in inv.mcp_servers.get(sc, []):
                has_sec, sec_list = srv.secret_summary()
                sec_names = sorted(x.get("name", "") for x in sec_list if isinstance(x, dict))
                key = f"{sc}:{srv.name}"
                entries["mcp"][key] = _fingerprint_value({
                    "transport": srv.transport,
                    "command": srv.command,
                    "args": list(srv.args),
                    "url": srv.url,
                    "cwd": srv.cwd,
                    "env_digests": {
                        k: hmac_sha256_hex(str(v).encode("utf-8"), 16)
                        for k, v in sorted(srv.env.items())
                    },
                    "header_digests": {
                        k: hmac_sha256_hex(str(v).encode("utf-8"), 16)
                        for k, v in sorted(srv.headers.items())
                    },
                    "disabled": srv.disabled,
                    "startup_timeout_sec": srv.startup_timeout_sec,
                    "tool_timeout_sec": getattr(srv, "tool_timeout_sec", None),
                    "tool_allow": sorted(srv.tool_allow),
                    "tool_deny": sorted(srv.tool_deny),
                    "knob_only": srv.knob_only,
                    "stripped_grants": sorted(srv.stripped_grants),
                    "secret_names": sec_names,
                    "has_secrets": has_sec,
                })
    if "env_secrets" in wanted_cats:
        for env in inv.env_files:
            if scope != "all" and env.scope != scope:
                continue
            sec_names = sorted(x.get("name", "") for x in env.secrets if isinstance(x, dict))
            key = f"{env.scope}:{env.name}"
            entries["env_secrets"][key] = _fingerprint_value({
                "digest": hmac_sha256_hex(env.raw_text.encode("utf-8"), 16),
                "secret_names": sec_names,
                "has_secrets": bool(env.secrets),
            })
    for doc in inv.doc_items:
        if doc.category not in wanted_cats:
            continue
        if scope != "all" and doc.scope != scope:
            continue
        key = f"{doc.scope}:{doc.name}"
        sec_names = sorted(x.get("name", "") for x in doc.secrets if isinstance(x, dict))
        doc_digest = hashlib.sha256(doc.content).hexdigest()[:16]
        entries[doc.category][key] = _fingerprint_value({
            "subkind": doc.subkind, "digest": doc_digest,
            "secret_names": sec_names, "has_secrets": bool(doc.secrets),
        })
    return entries


def cmd_diff(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    src_raw = _require_nonempty_csv(args.source, code="invalid_source", message="Specify a source profile for --source.")
    src_tokens = [t.strip() for t in src_raw.split(",") if t.strip()]
    if len(src_tokens) != 1:
        raise SafetyRefusalError("invalid_source", "Specify exactly one profile name for --source.")
    src_prof = resolve_profile(src_tokens[0])

    tgt_raw = _require_nonempty_csv(args.target, code="invalid_target", message="Specify one or more target profiles for --target.")
    tgt_tokens = [t.strip() for t in tgt_raw.split(",") if t.strip()]
    if not tgt_tokens:
        raise SafetyRefusalError("invalid_target", "Specify one or more target profiles for --target.")
    tgt_profs = list(dict.fromkeys(resolve_profile(t) for t in tgt_tokens))

    _require_nonempty_csv(args.categories, code="invalid_categories", message="Specify one or more category names or 'all' for --categories.")
    wanted_cats = parse_categories(args.categories)

    ws, home = _resolve_ws_home(args)
    src_inv = discover_profile(src_prof, ws, home, args.scope, wanted_cats)
    src_entries = _inventory_comparable_entries(src_inv, args.scope, wanted_cats)

    targets_out: list[dict[str, Any]] = []
    any_drift = False
    for tp in tgt_profs:
        tgt_inv = discover_profile(tp, ws, home, args.scope, wanted_cats)
        tgt_entries = _inventory_comparable_entries(tgt_inv, args.scope, wanted_cats)
        counts = {"only_in_source": 0, "only_in_target": 0, "diverged": 0, "identical": 0}
        by_cat: dict[str, dict[str, list[str]]] = {}
        for cat in sorted(wanted_cats):
            s_map = src_entries.get(cat, {})
            t_map = tgt_entries.get(cat, {})
            only_src = sorted(k for k in s_map if k not in t_map)
            only_tgt = sorted(k for k in t_map if k not in s_map)
            diverged = sorted(k for k in s_map.keys() & t_map.keys() if s_map[k] != t_map[k])
            identical = sorted(k for k in s_map.keys() & t_map.keys() if s_map[k] == t_map[k])
            counts["only_in_source"] += len(only_src)
            counts["only_in_target"] += len(only_tgt)
            counts["diverged"] += len(diverged)
            counts["identical"] += len(identical)
            by_cat[cat] = {
                "only_in_source": only_src,
                "only_in_target": only_tgt,
                "diverged": diverged,
                "identical": identical,
            }
        drifted = (counts["only_in_source"] > 0) or (counts["diverged"] > 0)
        if drifted:
            any_drift = True
        if getattr(args, "summary", False):
            targets_out.append({"profile": tp, "drifted": drifted, "counts": counts})
        else:
            targets_out.append({
                "profile": tp,
                "drifted": drifted,
                "counts": counts,
                "only_in_source": [f"{c}:{k}" for c, d in by_cat.items() for k in d["only_in_source"]],
                "only_in_target": [f"{c}:{k}" for c, d in by_cat.items() for k in d["only_in_target"]],
                "diverged": [f"{c}:{k}" for c, d in by_cat.items() for k in d["diverged"]],
                "identical": [f"{c}:{k}" for c, d in by_cat.items() for k in d["identical"]],
                "by_category": by_cat,
            })

    payload = {
        "ok": True,
        "command": "diff",
        "version": SCHEMA_VERSION,
        "fingerprint_mode": "ephemeral_hmac_sha256",
        "source": src_prof,
        "scope": args.scope,
        "categories": sorted(wanted_cats),
        "drifted": any_drift,
        "targets": targets_out,
    }
    code = 3 if (getattr(args, "fail_on_drift", False) and any_drift) else 0
    return payload, code


def _collect_unique_exclusions(invs: Iterable[ProfileInventory]) -> list[dict[str, str]]:
    excluded_all: list[dict[str, str]] = []
    seen_ex: set[str] = set()
    for inv in invs:
        for ex in inv.excluded:
            if ex["path"] not in seen_ex:
                seen_ex.add(ex["path"])
                excluded_all.append(ex)
    return excluded_all


def _apply_grouped_candidates(
    items: Iterable[Any], *, key_fn: Callable[[Any], Any], eq_fn: Callable[[Any, Any], bool],
    conflict_fn: Callable[[Any], dict[str, Any]], apply_fn: Callable[[Any], dict[str, Any]],
    target_profile: str, out_actions: list[dict[str, Any]],
) -> None:
    groups: dict[Any, list[Any]] = {}
    for item in items:
        groups.setdefault(key_fn(item), []).append(item)
    for cands in groups.values():
        first = cands[0]
        res = conflict_fn(first) if any(not eq_fn(first, other) for other in cands[1:]) else apply_fn(first)
        res["target_profile"] = target_profile
        out_actions.append(res)


def execute_inventories_to_targets(
    invs: list[ProfileInventory], target_profiles: list[str], *, workspace: Path, home: Path, scope: str,
    redact_secrets: bool, activate_hooks: bool, allow_broaden_scope: bool, allow_git_tracked_secrets: bool,
    strict_conflicts: bool, backup_dir: Path | None, dry_run: bool, is_bundle_import: bool = False,
    backup_manager: BackupManager | None = None,
) -> tuple[dict[str, Any], int]:
    product_roots = configured_product_roots([*target_profiles, *(inv.profile for inv in invs)], workspace, home)
    backups = backup_manager or BackupManager(backup_dir, home=home, workspace=workspace, dry_run=dry_run, product_roots=product_roots)
    warnings: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    excluded_all = _collect_unique_exclusions(invs)

    for tprof in target_profiles:
        tpp = get_profile_paths(tprof, workspace, home)
        active = invs if is_bundle_import else ([i for i in invs if i.profile != tprof] if len(invs) > 1 else invs)

        _apply_grouped_candidates(
            (r for inv in active for r in inv.rules),
            key_fn=lambda r: (r.scope, r.kind, r.slug),
            eq_fn=lambda a, b: (
                a.body.strip() == b.body.strip()
                and a.globs == b.globs
                and a.description.strip() == b.description.strip()
                and a.is_override == b.is_override
            ),
            conflict_fn=lambda r: act("instructions", r.slug, "conflict", reason="conflicting_rules_across_sources"),
            apply_fn=lambda r: apply_rule_to_target(
                r, tpp, workspace=workspace, home=home, allow_broaden_scope=allow_broaden_scope,
                redact_secrets=redact_secrets, allow_git_tracked_secrets=allow_git_tracked_secrets,
                backups=backups, warnings=warnings, dry_run=dry_run,
            ),
            target_profile=tprof, out_actions=actions,
        )

        _apply_grouped_candidates(
            (s for inv in active for s in inv.skills),
            key_fn=lambda s: (s.scope, s.name),
            eq_fn=lambda a, b: a.digest == b.digest,
            conflict_fn=lambda s: act("skills", s.name, "conflict", reason="conflicting_skill_variants_across_sources"),
            apply_fn=lambda s: apply_skill_to_target(s, tpp, workspace=workspace, home=home, allow_git_tracked_secrets=allow_git_tracked_secrets, backups=backups, warnings=warnings, dry_run=dry_run, redact_secrets=redact_secrets),
            target_profile=tprof, out_actions=actions,
        )

        for msc in ("project", "user"):
            if scope not in (msc, "all") or not (in_mcp := [srv for inv in active for srv in inv.mcp_servers[msc]]):
                continue
            dmp, dmk, dms = (tpp.proj_mcp, tpp.proj_mcp_key, tpp.proj_mcp_style) if msc == "project" else (tpp.user_mcp, tpp.user_mcp_key, tpp.user_mcp_style)
            if dmp is None:
                if msc == "project" and tpp.user_mcp is not None and scope == "all":
                    dmp, dmk, dms = tpp.user_mcp, tpp.user_mcp_key, tpp.user_mcp_style
                    warnings.append({"code": "mcp_routed_to_user_scope", "profile": tprof, "message": f"{tprof} stores MCP at user scope ({dmp.name}); merged there."})
                else:
                    for srv in in_mcp:
                        hs, sl = srv.secret_summary()
                        actions.append(act("mcp", srv.name, "deferred", target_profile=tprof, reason=f"{tprof} has no verified {msc}-scope MCP file", has_secrets=hs, secrets=sl))
                    continue
            for r in apply_mcp_servers_to_file(
                in_mcp, dst_path=dmp, dst_key_path=dmk, dst_style=dms, dst_fmt="auto", redact_secrets=redact_secrets,
                allow_git_tracked_secrets=allow_git_tracked_secrets, claude_local_fallback_file=(tpp.user_mcp if (tprof == "claude-code" and msc == "project") else None),
                workspace=workspace, auth_root=tpp.contained_root(dmp, "project" if msc == "project" and dmp == tpp.proj_mcp else "user", workspace, home), backups=backups, warnings=warnings, dry_run=dry_run,
            ):
                r["target_profile"] = tprof
                actions.append(r)

        _apply_grouped_candidates(
            (item for inv in active for item in inv.doc_items),
            key_fn=lambda d: (d.category, d.scope, d.name),
            eq_fn=lambda a, b: (a.content, a.executable) == (b.content, b.executable),
            conflict_fn=lambda d: act(d.category, d.name, "conflict", reason="conflicting_documents_across_sources"),
            apply_fn=lambda d: apply_doc_item_to_target(d, tpp, workspace=workspace, home=home, activate_hooks=activate_hooks, redact_secrets=redact_secrets, allow_git_tracked_secrets=allow_git_tracked_secrets, backups=backups, warnings=warnings, dry_run=dry_run),
            target_profile=tprof, out_actions=actions,
        )

    seen_env: set[str] = set()
    for inv in invs:
        for ef in inv.env_files:
            if ef.name in seen_env:
                continue
            seen_env.add(ef.name)
            dst_env = workspace / ef.name
            validate_contained(dst_env, workspace, f"dotenv:{ef.name}")
            out_env, sec_list = parse_dotenv_secrets(ef.raw_text, redact=redact_secrets)
            hs = bool(sec_list) and not redact_secrets
            if dst_env.resolve(strict=False) == ef.path.resolve(strict=False):
                _ensure_private_if_needed(dst_env, has_secrets=hs, dry_run=dry_run)
                actions.append(act("env_secrets", ef.name, "noop", dst_env, has_secrets=hs, secrets=sec_list))
            elif dst_env.exists() and (not dst_env.is_file() or dst_env.read_text(encoding="utf-8") != out_env):
                actions.append(act("env_secrets", ef.name, "conflict", dst_env, has_secrets=bool(sec_list), secrets=sec_list))
            else:
                write_managed_file(dst_env, out_env.encode("utf-8"), has_secrets=hs, allow_git_tracked_secrets=allow_git_tracked_secrets, auth_root=workspace, backups=backups, warnings=warnings, dry_run=dry_run)
                actions.append(act("env_secrets", ef.name, "migrated", dst_env, has_secrets=hs, secrets=sec_list))

    report = _migration_action_report(actions)
    unresolved = report["conflicts"] or report["parked_or_deferred"]
    return {
        "ok": True, "dry_run": dry_run, "redact_secrets": redact_secrets, **report,
        "backups": [str(p) for p in backups.backed_up.values()], "warnings": warnings, "excluded": excluded_all,
        "verification": {"level": "structural_and_syntax_only", "native_ide_runtime": "not-run"},
    }, (3 if (strict_conflicts and unresolved) else 0)


def cmd_migrate(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    ws, home = _resolve_ws_home(args)
    targets = list(dict.fromkeys(resolve_profile(t) for t in args.target.split(",") if t.strip()))
    if not targets:
        raise SafetyRefusalError("invalid_target", "At least one --target profile is required.")
    _require_nonempty_csv(args.source, code="invalid_source", message="Specify a profile name or 'all' for --source.")
    _require_nonempty_csv(args.categories, code="invalid_categories", message="Specify one or more category names or 'all' for --categories.")
    invs = select_profiles(args.source, ws, home, args.scope, parse_categories(args.categories))
    payload, code = execute_inventories_to_targets(
        invs, targets, workspace=ws, home=home, scope=args.scope, redact_secrets=args.redact_secrets,
        activate_hooks=args.activate_hooks, allow_broaden_scope=args.allow_broaden_scope,
        allow_git_tracked_secrets=args.allow_git_tracked_secrets, strict_conflicts=args.strict_conflicts,
        backup_dir=Path(args.backup_dir) if args.backup_dir else None, dry_run=args.dry_run,
    )
    payload["command"], payload["version"] = "migrate", SCHEMA_VERSION
    return payload, code


def _render_transfer_markdown(
    out_dir: Path, invs: list[ProfileInventory], entries: list[dict[str, Any]],
    excluded_all: list[dict[str, str]], by_cat: dict[str, int], *, scope: str, redact_secrets: bool,
) -> bytes:
    rows = [
        "| `{bp}` | `{pr}` / `{sc}` | `{ct}` | {sec} |".format(
            bp=m["bundle_path"], pr=m["profile"], sc=m["scope"], ct=m["category"],
            sec=", ".join(f"`{s['name']}` (`{s['sha256_prefix']}`)" for s in m.get("secrets", [])) or "none",
        )
        for m in entries
    ]
    excl_lines = [f"- `{ex['path']}` ({ex['reason']})" for ex in excluded_all] or [
        "- Chat histories, transcripts, SQLite/LevelDB databases, caches, OAuth cookies, and trust grants."
    ]
    md = [
        "# Context transfer", "",
        "This folder contains reviewed AI coding context, not an installer or auto-run script.",
        "On the destination machine, run `import-device` (or inspect and map manually).",
        "All files in this folder use `0700`/`0600` private permissions; **no raw secret values appear in this document**.", "",
        f"- Schema version: `{SCHEMA_VERSION}`",
        f"- Source profiles: `{', '.join(i.profile for i in invs) or 'none'}`",
        f"- Requested scope: `{scope}`",
        f"- Exported files: `{len(entries)}` ({', '.join(f'{k}={v}' for k, v in sorted(by_cat.items())) or 'none'})",
        f"- Secret policy: `{'redacted (--redact-secrets)' if redact_secrets else 'out-of-band in 0600 files (fingerprinted below)'}`", "",
        "## Restore on new machine", "", "```bash",
        f'python3 "<SKILL_DIR>/scripts/migrate_context.py" import-device --input "{out_dir}" --target same --workspace .',
        "# Add --activate-hooks if you have reviewed hooks/sidecars/rules and want them restored live.",
        "```", "", "## Included items", "",
        "| Bundle file | Profile / Scope | Category | Secret keys (SHA-256[:8] only) |",
        "| --- | --- | --- | --- |", *rows,
        "", "## Excluded non-portable state", "", *excl_lines,
        "", "## Verification", "",
        "- Exported syntax & SHA-256 manifest: verified.",
        "- Destination host discovery & live MCP connection: not-run.", "",
    ]
    return "\n".join(md).encode("utf-8")


def _rule_transfer_leaf(index: int, rule: DiscoveredRule) -> str:
    leaf = f"{index:02d}-{rule.slug}-{rule.source_path.name}"
    encoded = leaf.encode("utf-8")
    if len(encoded) <= _RULE_LEAF_BYTES:
        try:
            return checked_doc_name(leaf)
        except SafetyRefusalError as exc:
            if exc.code != "invalid_document_path":
                raise
    extension = ".mdc" if rule.source_path.suffix == ".mdc" else ".md"
    return f"{index:02d}-rule-{sha256_bytes(encoded)[:16]}{extension}"


def _stage_inventory_for_export(
    inv: ProfileInventory, *, ws: Path, home: Path, redact_secrets: bool,
    stage: Callable[..., None], excluded_all: list[dict[str, str]], seen_env: set[str],
) -> None:
    prof = inv.profile
    for idx, r in enumerate(inv.rules):
        if reason := rule_deferral(r):
            excluded_all.append({"path": logical_path_str(r.source_path, ws, home), "reason": reason})
            continue
        rule_data, rule_sec, _ = _prepare_resource_bytes(r.body.encode("utf-8"), redact_secrets)
        stage(f"files/{prof}/{r.scope}/instructions/{_rule_transfer_leaf(idx, r)}", rule_data, {
            "profile": prof, "category": "instructions", "scope": r.scope, "id": r.slug,
            "rule_kind": r.kind, "normalized_body": True, "globs": r.globs, "description": r.description,
            "logical_source": logical_path_str(r.source_path, ws, home),
            "has_secrets": rule_sec and not redact_secrets, "secrets": [],
            **({"is_override": True} if r.is_override else {}),
        })
    for sk in inv.skills:
        auth_s = sk.auth_root or (ws if sk.scope == "project" else home)
        for p_file, rel_p, is_ex in _iter_skill_files(sk.directory, auth_s, sk.name):
            irel = rel_p.as_posix()
            raw_b = p_file.read_bytes()
            data_b, raw_sec, _ = _prepare_resource_bytes(raw_b, redact_secrets)
            _, dotenv_secrets = parse_dotenv_secrets(raw_b.decode("utf-8", errors="replace"))
            stage(f"files/{prof}/{sk.scope}/skills/{sk.name}/{irel}", data_b, {
                "profile": prof, "category": "skills", "scope": sk.scope, "id": sk.name, "skill_rel_path": irel,
                "logical_source": logical_path_str(p_file, ws, home), "has_secrets": raw_sec and not redact_secrets, "secrets": dotenv_secrets,
            }, exec_bit=is_ex)
    for msc in ("project", "user"):
        if srvs := inv.mcp_servers[msc]:
            emap, asec, any_s = {}, [], False
            for srv in srvs:
                hs, sl = srv.secret_summary()
                any_s = any_s or (hs and not redact_secrets)
                asec.extend(sl)
                entry, _ = serialize_mcp_for_json_style(srv, "mcpServers", redact_secrets=redact_secrets)
                if srv.url:
                    entry["type"] = srv.transport
                emap[srv.name] = entry
            stage(f"files/{prof}/{msc}/mcp/selected-mcp.json", _json_utf8_bytes({"mcpServers": emap}), {
                "profile": prof, "category": "mcp", "scope": msc, "id": f"{prof}-{msc}-mcp",
                "server_names": [s.name for s in srvs], "has_secrets": any_s, "secrets": asec,
            })
    for d in inv.doc_items:
        rel = (
            f"review/rules/{prof}-{d.scope}-{d.name}" if (d.category == "hooks" and d.subkind == "codex_policy_rule") else
            f"review/hooks/{prof}-{d.scope}-{d.name}" if d.category == "hooks" else
            f"review/sidecars/{prof}-{d.scope}-{d.name}" if d.category == "sidecars" else
            f"files/{prof}/{d.scope}/{d.category}/{d.name}"
        )
        doc_data, doc_has_secrets = d.content, bool(d.secrets) or _resource_contains_secrets(d.content)
        if redact_secrets:
            if d.subkind == "claude_settings":
                doc_data = _json_utf8_bytes(_load_claude_settings_payload(d.content, redact_secrets=True)[0] or {})
            elif d.subkind == "codex_toml_settings":
                doc_data = render_toml_document(_load_codex_settings_payload(d.content, redact_secrets=True)[0]).encode("utf-8")
            elif d.subkind == "antigravity_config_settings":
                parsed_ag = _load_json_dict(d.content)
                if isinstance(parsed_ag.get("userSettings"), dict):
                    parsed_ag["userSettings"] = _scan_and_redact_dict_secrets(parsed_ag["userSettings"], prefix="userSettings", redact=True)[0]
                doc_data = _json_utf8_bytes(parsed_ag)
            elif d.subkind == "antigravity_cli_settings":
                parsed_cli = _load_json_dict(d.content)
                doc_data = _json_utf8_bytes(_scan_and_redact_dict_secrets(parsed_cli, redact=True)[0])
            elif doc_has_secrets:
                doc_data = _redact_resource(d.content)
            doc_has_secrets = _resource_contains_secrets(doc_data)
        stage(rel, doc_data, {
            "profile": prof, "category": d.category, "scope": d.scope, "id": d.name,
            "logical_source": logical_path_str(d.path, ws, home), "executable": bool(d.executable),
            "has_secrets": doc_has_secrets and not redact_secrets, "secrets": list(d.secrets),
            **({"subkind": d.subkind} if d.subkind else {}),
        })
    for ef in inv.env_files:
        if ef.name not in seen_env:
            seen_env.add(ef.name)
            eout, sl = parse_dotenv_secrets(ef.raw_text, redact=redact_secrets)
            stage(f"files/workspace/project/env/{ef.name}", eout.encode("utf-8"), {
                "profile": "workspace", "category": "env_secrets", "scope": "project", "id": ef.name,
                "logical_source": f"$WORKSPACE/{ef.name}", "has_secrets": bool(sl) and not redact_secrets, "secrets": sl,
            })


_MAX_MANIFEST_JSON_BYTES = 16 * 1024 * 1024
_MAX_MANIFEST_ENTRIES = 10_000


def _require_new_transfer_path(out_dir: Path) -> None:
    if out_dir.exists() or out_dir.is_symlink():
        raise SafetyRefusalError("output_already_exists", f"Refusing to overwrite existing transfer path: {out_dir}")


def _move_pending_transfer(pending: Path, out_dir: Path) -> None:
    try:
        os.rename(pending, out_dir)
        return
    except FileExistsError as exc:
        raise SafetyRefusalError("output_already_exists", f"Refusing to overwrite existing transfer path: {out_dir}") from exc
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
    stage_parent = out_dir.parent
    stage_dir = Path(tempfile.mkdtemp(prefix=".transfer-exdev-", dir=stage_parent))
    staged_target = stage_dir / "bundle"
    try:
        shutil.copytree(pending, staged_target, symlinks=False)
        os.chmod(stage_dir, 0o700)
        try:
            os.rename(staged_target, out_dir)
        except FileExistsError as exc:
            raise SafetyRefusalError("output_already_exists", f"Refusing to overwrite existing transfer path: {out_dir}") from exc
        shutil.rmtree(pending, ignore_errors=True)
    finally:
        shutil.rmtree(stage_dir, ignore_errors=True)


@contextlib.contextmanager
def _pending_transfer(out_dir: Path, *, dry_run: bool):
    """Expose a transfer only after the payloads, instructions and manifest all exist."""
    if dry_run:
        yield out_dir
        return
    if not out_dir.parent.exists():
        ensure_dir(out_dir.parent, private=True)
    with tempfile.TemporaryDirectory(prefix=".transfer-", dir=out_dir.parent) as tmp:
        pending = Path(tmp) / "bundle"
        ensure_dir(pending / "files", private=True)
        yield pending
        _require_new_transfer_path(out_dir)
        _move_pending_transfer(pending, out_dir)


def cmd_export_device(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    ws, home = _resolve_ws_home(args)
    if args.output:
        out_dir = Path(args.output).expanduser().resolve(strict=False)
    else:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out_dir = home / f"context-transfer-{ts}"
        if out_dir.exists() or out_dir.is_symlink():
            out_dir = home / f"context-transfer-{ts}-{os.getpid()}"
    _require_new_transfer_path(out_dir)
    if is_inside_autoload_dir(out_dir, ws, home):
        raise SafetyRefusalError("unsafe_output_dir", f"Transfer folder sits inside an auto-loaded context path: {out_dir}")

    _require_nonempty_csv(args.profiles, code="invalid_profiles", message="Specify one or more profile names or 'all' for --profiles.")
    _require_nonempty_csv(args.categories, code="invalid_categories", message="Specify one or more category names or 'all' for --categories.")
    invs = select_profiles(args.profiles, ws, home, args.scope, parse_categories(args.categories))
    selected_profiles = CANONICAL_PROFILES if args.profiles.strip().lower() == "all" else [p.strip() for p in args.profiles.split(",") if p.strip()]
    if is_inside_autoload_dir(out_dir, ws, home, configured_product_roots(selected_profiles, ws, home)):
        raise SafetyRefusalError("unsafe_output_dir", "Transfer folder sits inside an auto-loaded product path")
    entries: list[dict[str, Any]] = []
    excluded_all = _collect_unique_exclusions(invs)
    seen_env: set[str] = set()

    def _stage(rel: str, data: bytes, meta: dict[str, Any], exec_bit: bool = False) -> None:
        mode = 0o700 if exec_bit else 0o600
        if not args.dry_run:
            atomic_write_bytes(pending / rel, data, mode=mode, private_parent=True, dry_run=False)
        entries.append({"bundle_path": rel, "sha256": sha256_bytes(data), "mode": oct(mode), **meta})

    with _pending_transfer(out_dir, dry_run=args.dry_run) as pending:
        for inv in invs:
            _stage_inventory_for_export(inv, ws=ws, home=home, redact_secrets=args.redact_secrets, stage=_stage, excluded_all=excluded_all, seen_env=seen_env)

        by_cat: dict[str, int] = {}
        for m in entries:
            by_cat[m["category"]] = by_cat.get(m["category"], 0) + 1

        manifest = {"schema_version": 1, "tool_version": SCHEMA_VERSION, "scope": args.scope, "redact_secrets": args.redact_secrets, "profiles": [i.profile for i in invs], "entries": entries, "excluded": excluded_all}
        if not args.dry_run:
            atomic_write_bytes(pending / "MIGRATION.md", _render_transfer_markdown(out_dir, invs, entries, excluded_all, by_cat, scope=args.scope, redact_secrets=args.redact_secrets), mode=0o600, private_parent=True, dry_run=False)
            atomic_write_bytes(pending / "manifest.json", _json_utf8_bytes(manifest), mode=0o600, private_parent=True, dry_run=False)

    return {
        "ok": True, "command": "export-device", "version": SCHEMA_VERSION, "dry_run": args.dry_run,
        "redact_secrets": args.redact_secrets, "output_dir": str(out_dir), "exported_count": len(entries),
        "totals": {"profiles": len(invs), "exported_count": len(entries), "excluded_count": len(excluded_all), "by_category": by_cat},
        "profiles": [i.profile for i in invs],
        "entries": [{"bundle_path": m["bundle_path"], "profile": m["profile"], "category": m["category"], "scope": m["scope"], "has_secrets": m["has_secrets"], "secrets": m["secrets"], "sha256_prefix": m["sha256"][:8]} for m in entries],
        "excluded": excluded_all,
    }, 0


def _load_and_verify_bundle(raw_input: str) -> tuple[Path, dict[str, Any], list[dict[str, Any]], dict[str, bytes]]:
    in_lex = _lexical_abs(raw_input)
    if in_lex.is_symlink() or not in_lex.is_dir():
        raise SafetyRefusalError("invalid_input_dir", f"Transfer input must be an ordinary directory: {in_lex}")
    in_dir = in_lex.resolve()
    mpath = in_dir / "manifest.json"
    validate_contained(mpath, in_dir, "manifest.json")
    if mpath.is_symlink():
        raise SafetyRefusalError("symlink_escape", "Transfer manifest.json cannot be a symlink")
    if not mpath.is_file():
        raise SafetyRefusalError("missing_manifest", f"manifest.json not found in {in_dir}")
    manifest_size = mpath.stat().st_size
    if manifest_size > _MAX_MANIFEST_JSON_BYTES:
        raise SafetyRefusalError(
            "manifest_too_large",
            f"Transfer manifest.json exceeds maximum allowed size ({manifest_size} > {_MAX_MANIFEST_JSON_BYTES} bytes)",
        )
    try:
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SafetyRefusalError("corrupt_manifest", f"Invalid JSON in manifest.json: {exc}") from exc
    if not isinstance(manifest, dict):
        raise SafetyRefusalError("corrupt_manifest", "Transfer manifest.json must be a JSON object")
    schema_version = manifest.get("schema_version")
    if schema_version != 1:
        raise SafetyRefusalError("unsupported_manifest_schema", f"Unsupported manifest schema_version: {schema_version!r}")
    entries = manifest.get("entries")
    if not isinstance(entries, list):
        raise SafetyRefusalError("corrupt_manifest", "Invalid entries list in manifest.json")
    if len(entries) > _MAX_MANIFEST_ENTRIES:
        raise SafetyRefusalError(
            "corrupt_manifest",
            f"Transfer manifest exceeds maximum entry count ({len(entries)} > {_MAX_MANIFEST_ENTRIES})",
        )
    verified: dict[str, bytes] = {}
    for entry_number, e in enumerate(entries, 1):
        if not isinstance(e, dict):
            raise SafetyRefusalError(
                "corrupt_manifest", f"Transfer manifest entry {entry_number} must be an object",
                {"entry_number": entry_number},
            )
        brel = checked_doc_name(str(e.get("bundle_path", "")))
        if brel in verified:
            raise SafetyRefusalError("duplicate_bundle_path", "Duplicate path in transfer manifest")
        bp = in_dir / brel
        validate_contained(bp, in_dir, f"bundle:{brel}")
        cur = in_dir
        for part in Path(brel).parts:
            cur = cur / part
            if cur.is_symlink():
                raise SafetyRefusalError("symlink_escape", f"Transfer bundle cannot contain symlinks: {brel}", {"entry": brel})
        if not bp.is_file():
            raise SafetyRefusalError("missing_bundle_file", f"Missing transfer file: {brel}")
        data = bp.read_bytes()
        if sha256_bytes(data) != e.get("sha256"):
            raise SafetyRefusalError("checksum_mismatch", f"SHA-256 mismatch for transfer file '{brel}'", {"bundle_path": brel})
        verified[brel] = data
    return in_dir, manifest, entries, verified


def cmd_import_device(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    for option, default in (("profiles", "all"), ("target", "same")):
        raw = getattr(args, option, None)
        if raw is not None and not any(item.strip() for item in raw.split(",")):
            raise SafetyRefusalError(f"invalid_{option}", f"Specify at least one --{option} profile or '{default}'.")
    raw_cats = getattr(args, "categories", "all")
    _require_nonempty_csv(raw_cats, code="invalid_categories", message="Specify one or more category names or 'all' for --categories.")
    wanted_categories = parse_categories(raw_cats)
    in_dir, manifest, entries, verified = _load_and_verify_bundle(args.input)
    ws, home = _resolve_ws_home(args)
    raw_profs = (getattr(args, "profiles", "all") or "all").strip()
    wanted_profiles = None if raw_profs.lower() in ("", "all") else {resolve_profile(p) for p in raw_profs.split(",") if p.strip()}
    inv_by_prof: dict[str, ProfileInventory] = {}
    skill_groups: dict[tuple[str, str, str], dict[Path, tuple[bytes, bool]]] = {}
    manifest_profiles = [str(p) for p in (manifest.get("profiles") or []) if str(p).strip()]
    bundle_profiles = list(dict.fromkeys([
        *manifest_profiles,
        *(str(e.get("profile") or "").strip() for e in entries if e.get("category") != "env_secrets" and str(e.get("profile") or "").strip()),
    ]))
    effective_profiles = bundle_profiles or ["cursor"]
    env_owner: str | None = (
        effective_profiles[0] if wanted_profiles is None
        else next((p for p in effective_profiles if p in wanted_profiles), None)
    )

    for e in entries:
        prof, cat, esc, brel = str(e["profile"]), str(e["category"]), str(e["scope"]), str(e["bundle_path"])
        name = checked_doc_name(e.get("id", ""))
        if esc not in ("project", "user"):
            raise SafetyRefusalError("invalid_entry_scope", "Invalid manifest entry scope")
        entry_subkind = str(e.get("subkind") or "")
        if (owner_prof := SUBKIND_OWNER_PROFILE.get(entry_subkind)) is not None and prof != owner_prof:
            raise SafetyRefusalError(
                "subkind_profile_mismatch",
                f"Manifest entry '{name}' ({entry_subkind}) belongs to '{owner_prof}', not '{prof}'.",
            )
        if esc == "project" and (
            cat in USER_ONLY_DOC_CATEGORIES
            or entry_subkind in USER_ONLY_DOC_SUBKINDS
            or (cat == "memory" and entry_subkind != "claude_project_memory")
        ):
            raise SafetyRefusalError(
                "user_scope_entry_marked_project",
                f"Manifest entry '{name}' ({cat}/{entry_subkind or 'default'}) is user-scope only and cannot be imported under project scope.",
            )
        if args.scope != "all" and esc != args.scope:
            continue
        if cat not in wanted_categories:
            continue
        bp, data = in_dir / brel, verified[brel]
        if cat == "env_secrets":
            if env_owner is None:
                continue
            if esc != "project" or not is_project_dotenv(name):
                raise SafetyRefusalError("invalid_env_entry", "Expected a project dotenv basename")
            rt = data.decode("utf-8")
            inv_by_prof.setdefault(env_owner, ProfileInventory(env_owner)).env_files.append(DiscoveredEnvFile(name, "project", bp, rt, parse_dotenv_secrets(rt)[1]))
            continue
        if wanted_profiles is not None and prof not in wanted_profiles:
            continue
        pinv = inv_by_prof.setdefault(prof, ProfileInventory(prof))
        if cat == "instructions":
            txt = data.decode("utf-8")
            _, bdy = parse_frontmatter(txt) if (e.get("normalized_body") is not True and (e.get("rule_kind") != "always_on" or txt.removeprefix("\ufeff").startswith("---"))) else ({}, txt)
            pinv.rules.append(DiscoveredRule(name, esc, str(e.get("rule_kind", "always_on")), bdy if bdy.strip() else txt, list(e.get("globs") or []), str(e.get("description") or ""), bp, prof, is_override=bool(e.get("is_override"))))
        elif cat == "skills":
            rel = checked_doc_name(str(e.get("skill_rel_path", "")))
            if "/" in name or resolve_profile(prof) != prof or brel != f"files/{prof}/{esc}/skills/{name}/{rel}":
                raise SafetyRefusalError("invalid_skill_entry", "Skill manifest path does not match its declared file")
            if not is_excluded_asset(bp, in_dir / f"files/{prof}/{esc}/skills/{name}"):
                skill_groups.setdefault((prof, esc, name), {})[Path(rel)] = (data, e.get("mode") == "0o700")
        elif cat == "mcp":
            for mcp_name, raw in get_nested_dict(json.loads(data), ["mcpServers"]).items():
                if isinstance(raw, dict):
                    srv = normalize_mcp_entry(mcp_name, raw)
                    srv.source_profile, srv.bundle_import = prof, True
                    pinv.mcp_servers[esc].append(srv)
        else:
            pinv.doc_items.append(DiscoveredDocItem(cat, name, esc, bp, data, prof, executable=(e.get("executable") is True), subkind=str(e.get("subkind") or ""), secrets=list(e.get("secrets") or [])))

    for (prof, esc, sname), files in sorted(skill_groups.items()):
        if Path("SKILL.md") not in files:
            raise SafetyRefusalError("missing_skill_entry", "Listed Skill has no verified SKILL.md")
        meta, bdy = parse_frontmatter(files[Path("SKILL.md")][0].decode("utf-8"))
        digest = hashlib.sha256()
        for rel_p, (fdata, _) in sorted(files.items()):
            digest.update(rel_p.as_posix().encode("utf-8") + b"\0" + fdata + b"\0")
        inv_by_prof[prof].skills.append(DiscoveredSkill(sname, esc, in_dir / f"files/{prof}/{esc}/skills/{sname}", meta, bdy, digest.hexdigest(), prof, auth_root=in_dir, verified_files=files))

    bdir = Path(args.backup_dir) if args.backup_dir else None
    exec_kw = dict(workspace=ws, home=home, scope=args.scope, redact_secrets=args.redact_secrets, activate_hooks=args.activate_hooks, allow_broaden_scope=args.allow_broaden_scope, allow_git_tracked_secrets=args.allow_git_tracked_secrets, strict_conflicts=args.strict_conflicts, backup_dir=bdir, dry_run=args.dry_run)
    raw_t = (args.target or "same").strip()
    if raw_t.lower() == "same":
        backups = BackupManager(bdir, home=home, workspace=ws, dry_run=args.dry_run, product_roots=configured_product_roots(inv_by_prof, ws, home))
        comb_act, comb_warn, comb_bak, fcode = [], [], [], 0
        for prof, pinv in inv_by_prof.items():
            sp, sc = execute_inventories_to_targets([pinv], [prof], backup_manager=backups, **exec_kw)
            comb_act.extend(sp["actions"])
            comb_warn.extend(sp["warnings"])
            comb_bak.extend(b for b in sp["backups"] if b not in comb_bak)
            fcode = max(fcode, sc)
        return {
            "ok": True, "command": "import-device", "version": SCHEMA_VERSION, "dry_run": args.dry_run,
            "target": "same", "redact_secrets": args.redact_secrets, **_migration_action_report(comb_act),
            "backups": comb_bak, "warnings": comb_warn,
            "verification": {"manifest_sha256": "verified", "native_ide_runtime": "not-run"},
        }, fcode

    targets = list(dict.fromkeys(resolve_profile(t) for t in raw_t.split(",") if t.strip()))
    payload, code = execute_inventories_to_targets(list(inv_by_prof.values()), targets, is_bundle_import=True, **exec_kw)
    payload["command"], payload["version"] = "import-device", SCHEMA_VERSION
    return payload, code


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
