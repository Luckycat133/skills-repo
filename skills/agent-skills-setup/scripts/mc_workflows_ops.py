from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    BackupManager = CANONICAL_PROFILES = Callable = DiscoveredRule = Iterable = PROFILE_ALIASES = None
    ProfileInventory = SCHEMA_VERSION = SafetyRefusalError = _RULE_LEAF_BYTES = _WRITERS = _load_claude_settings_payload = None
    _load_codex_settings_payload = _prepare_resource_bytes = _redact_resource = _resource_contains_secrets = apply_doc_item_to_target = apply_mcp_servers_to_file = None
    apply_rule_to_target = apply_skill_to_target = checked_doc_name = configured_product_roots = ensure_dir = get_profile_paths = None
    hmac_sha256_hex = is_inside_autoload_dir = load_jsonc = parse_dotenv_secrets = render_toml_document = resolve_profile = None
    rule_deferral = serialize_mcp_for_json_style = sha256_bytes = validate_contained = write_managed_file = None

import argparse
import contextlib
import errno
import hashlib
import hmac  # noqa: E402, F401
import json
import os
import shutil
import stat  # noqa: E402, F401
import sys
import tarfile  # noqa: E402, F401
import tempfile
import time  # noqa: E402, F401
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

def _wf():
    import mc_workflows as wf
    return wf

def cmd_inspect(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    if getattr(args, "list_profiles", False):
        return {"ok": True, "command": "inspect", "version": SCHEMA_VERSION, "canonical_profiles": list(CANONICAL_PROFILES), "aliases": PROFILE_ALIASES}, 0
    _wf()._require_nonempty_csv(args.profiles, code="invalid_profiles", message="Specify one or more profile names or 'all' for --profiles.")
    _wf()._require_nonempty_csv(args.categories, code="invalid_categories", message="Specify one or more category names or 'all' for --categories.")
    ws, home = _wf()._resolve_ws_home(args)
    invs = _wf().select_profiles(args.profiles, ws, home, args.scope, _wf().parse_categories(args.categories))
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
                "category": d.category, "name": d.name, "scope": d.scope, "source": _wf().logical_path_str(d.path, ws, home),
                **({"subkind": d.subkind} if d.subkind else {}),
                **({"has_secrets": True, "secrets": d.secrets} if d.secrets else {}),
            }
            for d in inv.doc_items
        ]
        profiles_out.append({
            "profile": inv.profile, "counts": counts,
            "instructions": [{"id": r.slug, "scope": r.scope, "kind": r.kind, "globs": r.globs, "source": _wf().logical_path_str(r.source_path, ws, home)} for r in inv.rules],
            "skills": [{"name": s.name, "scope": s.scope, "sha256_prefix": s.digest[:8], "source": _wf().logical_path_str(s.directory, ws, home)} for s in inv.skills],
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
    except Exception as exc:
        print(f"warning: failed to parse hook config as JSONC: {exc}", file=sys.stderr)
        return {}
    if not isinstance(parsed, dict):
        return {}
    raw_events = _wf()._extract_hook_event_keys(parsed)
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
            entries["instructions"][key] = _wf()._fingerprint_value({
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
                entries["mcp"][key] = _wf()._fingerprint_value({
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
            entries["env_secrets"][key] = _wf()._fingerprint_value({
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
        entries[doc.category][key] = _wf()._fingerprint_value({
            "subkind": doc.subkind, "digest": doc_digest,
            "secret_names": sec_names, "has_secrets": bool(doc.secrets),
        })
    return entries


def cmd_diff(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    src_raw = _wf()._require_nonempty_csv(args.source, code="invalid_source", message="Specify a source profile for --source.")
    src_tokens = [t.strip() for t in src_raw.split(",") if t.strip()]
    if len(src_tokens) != 1:
        raise SafetyRefusalError("invalid_source", "Specify exactly one profile name for --source.")
    src_prof = resolve_profile(src_tokens[0])

    tgt_raw = _wf()._require_nonempty_csv(args.target, code="invalid_target", message="Specify one or more target profiles for --target.")
    tgt_tokens = [t.strip() for t in tgt_raw.split(",") if t.strip()]
    if not tgt_tokens:
        raise SafetyRefusalError("invalid_target", "Specify one or more target profiles for --target.")
    tgt_profs = list(dict.fromkeys(resolve_profile(t) for t in tgt_tokens))

    _wf()._require_nonempty_csv(args.categories, code="invalid_categories", message="Specify one or more category names or 'all' for --categories.")
    wanted_cats = _wf().parse_categories(args.categories)

    ws, home = _wf()._resolve_ws_home(args)
    src_inv = _wf().discover_profile(src_prof, ws, home, args.scope, wanted_cats)
    src_entries = _wf()._inventory_comparable_entries(src_inv, args.scope, wanted_cats)

    targets_out: list[dict[str, Any]] = []
    any_drift = False
    for tp in tgt_profs:
        tgt_inv = _wf().discover_profile(tp, ws, home, args.scope, wanted_cats)
        tgt_entries = _wf()._inventory_comparable_entries(tgt_inv, args.scope, wanted_cats)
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
    backups = backup_manager or _wf().BackupManager(backup_dir, home=home, workspace=workspace, dry_run=dry_run, product_roots=product_roots)
    warnings: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    excluded_all = _wf()._collect_unique_exclusions(invs)

    for tprof in target_profiles:
        tpp = get_profile_paths(tprof, workspace, home)
        active = invs if is_bundle_import else ([i for i in invs if i.profile != tprof] if len(invs) > 1 else invs)

        _wf()._apply_grouped_candidates(
            (r for inv in active for r in inv.rules),
            key_fn=lambda r: (r.scope, r.kind, r.slug),
            eq_fn=lambda a, b: (
                a.body.strip() == b.body.strip()
                and a.globs == b.globs
                and a.description.strip() == b.description.strip()
                and a.is_override == b.is_override
            ),
            conflict_fn=lambda r: _wf().act("instructions", r.slug, "conflict", reason="conflicting_rules_across_sources"),
            apply_fn=lambda r: apply_rule_to_target(
                r, tpp, workspace=workspace, home=home, allow_broaden_scope=allow_broaden_scope,
                redact_secrets=redact_secrets, allow_git_tracked_secrets=allow_git_tracked_secrets,
                backups=backups, warnings=warnings, dry_run=dry_run,
            ),
            target_profile=tprof, out_actions=actions,
        )

        _wf()._apply_grouped_candidates(
            (s for inv in active for s in inv.skills),
            key_fn=lambda s: (s.scope, s.name),
            eq_fn=lambda a, b: a.digest == b.digest,
            conflict_fn=lambda s: _wf().act("skills", s.name, "conflict", reason="conflicting_skill_variants_across_sources"),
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
                        actions.append(_wf().act("mcp", srv.name, "deferred", target_profile=tprof, reason=f"{tprof} has no verified {msc}-scope MCP file", has_secrets=hs, secrets=sl))
                    continue
            for r in apply_mcp_servers_to_file(
                in_mcp, dst_path=dmp, dst_key_path=dmk, dst_style=dms, dst_fmt="auto", redact_secrets=redact_secrets,
                allow_git_tracked_secrets=allow_git_tracked_secrets, claude_local_fallback_file=(tpp.user_mcp if (tprof == "claude-code" and msc == "project") else None),
                workspace=workspace, auth_root=tpp.contained_root(dmp, "project" if msc == "project" and dmp == tpp.proj_mcp else "user", workspace, home), backups=backups, warnings=warnings, dry_run=dry_run,
            ):
                r["target_profile"] = tprof
                actions.append(r)

        _wf()._apply_grouped_candidates(
            (item for inv in active for item in inv.doc_items),
            key_fn=lambda d: (d.category, d.scope, d.name),
            eq_fn=lambda a, b: (a.content, a.executable) == (b.content, b.executable),
            conflict_fn=lambda d: _wf().act(d.category, d.name, "conflict", reason="conflicting_documents_across_sources"),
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
                _wf()._ensure_private_if_needed(dst_env, has_secrets=hs, dry_run=dry_run)
                actions.append(_wf().act("env_secrets", ef.name, "noop", dst_env, has_secrets=hs, secrets=sec_list))
            elif dst_env.exists() and (not dst_env.is_file() or dst_env.read_text(encoding="utf-8") != out_env):
                actions.append(_wf().act("env_secrets", ef.name, "conflict", dst_env, has_secrets=bool(sec_list), secrets=sec_list))
            else:
                write_managed_file(dst_env, out_env.encode("utf-8"), has_secrets=hs, allow_git_tracked_secrets=allow_git_tracked_secrets, auth_root=workspace, backups=backups, warnings=warnings, dry_run=dry_run)
                actions.append(_wf().act("env_secrets", ef.name, "migrated", dst_env, has_secrets=hs, secrets=sec_list))

    report = _wf()._migration_action_report(actions)
    unresolved = report["conflicts"] or report["parked_or_deferred"]
    return {
        "ok": True, "dry_run": dry_run, "redact_secrets": redact_secrets, **report,
        "backups": [str(p) for p in backups.backed_up.values()], "warnings": warnings, "excluded": excluded_all,
        "verification": {"level": "structural_and_syntax_only", "native_ide_runtime": "not-run"},
    }, (3 if (strict_conflicts and unresolved) else 0)


def cmd_migrate(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    ws, home = _wf()._resolve_ws_home(args)
    targets = list(dict.fromkeys(resolve_profile(t) for t in args.target.split(",") if t.strip()))
    if not targets:
        raise SafetyRefusalError("invalid_target", "At least one --target profile is required.")
    _wf()._require_nonempty_csv(args.source, code="invalid_source", message="Specify a profile name or 'all' for --source.")
    _wf()._require_nonempty_csv(args.categories, code="invalid_categories", message="Specify one or more category names or 'all' for --categories.")
    invs = _wf().select_profiles(args.source, ws, home, args.scope, _wf().parse_categories(args.categories))
    payload, code = _wf().execute_inventories_to_targets(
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
            excluded_all.append({"path": _wf().logical_path_str(r.source_path, ws, home), "reason": reason})
            continue
        rule_data, rule_sec, _ = _prepare_resource_bytes(r.body.encode("utf-8"), redact_secrets)
        stage(f"files/{prof}/{r.scope}/instructions/{_wf()._rule_transfer_leaf(idx, r)}", rule_data, {
            "profile": prof, "category": "instructions", "scope": r.scope, "id": r.slug,
            "rule_kind": r.kind, "normalized_body": True, "globs": r.globs, "description": r.description,
            "logical_source": _wf().logical_path_str(r.source_path, ws, home),
            "has_secrets": rule_sec and not redact_secrets, "secrets": [],
            **({"is_override": True} if r.is_override else {}),
        })
    for sk in inv.skills:
        auth_s = sk.auth_root or (ws if sk.scope == "project" else home)
        for p_file, rel_p, is_ex in _wf()._iter_skill_files(sk.directory, auth_s, sk.name):
            irel = rel_p.as_posix()
            raw_b = p_file.read_bytes()
            data_b, raw_sec, _ = _prepare_resource_bytes(raw_b, redact_secrets)
            _, dotenv_secrets = parse_dotenv_secrets(raw_b.decode("utf-8", errors="replace"))
            stage(f"files/{prof}/{sk.scope}/skills/{sk.name}/{irel}", data_b, {
                "profile": prof, "category": "skills", "scope": sk.scope, "id": sk.name, "skill_rel_path": irel,
                "logical_source": _wf().logical_path_str(p_file, ws, home), "has_secrets": raw_sec and not redact_secrets, "secrets": dotenv_secrets,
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
            stage(f"files/{prof}/{msc}/mcp/selected-mcp.json", _wf()._json_utf8_bytes({"mcpServers": emap}), {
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
                doc_data = _wf()._json_utf8_bytes(_load_claude_settings_payload(d.content, redact_secrets=True)[0] or {})
            elif d.subkind == "codex_toml_settings":
                doc_data = render_toml_document(_load_codex_settings_payload(d.content, redact_secrets=True)[0]).encode("utf-8")
            elif d.subkind == "antigravity_config_settings":
                doc_data = _WRITERS._redact_json_container_payload(d.content, container_key="userSettings")
            elif d.subkind == "antigravity_cli_settings":
                doc_data = _WRITERS._redact_json_container_payload(d.content)
            elif doc_has_secrets:
                doc_data = _redact_resource(d.content)
            doc_has_secrets = _resource_contains_secrets(doc_data)
        stage(rel, doc_data, {
            "profile": prof, "category": d.category, "scope": d.scope, "id": d.name,
            "logical_source": _wf().logical_path_str(d.path, ws, home), "executable": bool(d.executable),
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
        _wf()._require_new_transfer_path(out_dir)
        _move_pending_transfer(pending, out_dir)


def cmd_export_device(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    ws, home = _wf()._resolve_ws_home(args)
    if args.output:
        out_dir = Path(args.output).expanduser().resolve(strict=False)
    else:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out_dir = home / f"context-transfer-{ts}"
        if out_dir.exists() or out_dir.is_symlink():
            out_dir = home / f"context-transfer-{ts}-{os.getpid()}"
    _wf()._require_new_transfer_path(out_dir)
    if is_inside_autoload_dir(out_dir, ws, home):
        raise SafetyRefusalError("unsafe_output_dir", f"Transfer folder sits inside an auto-loaded context path: {out_dir}")

    _wf()._require_nonempty_csv(args.profiles, code="invalid_profiles", message="Specify one or more profile names or 'all' for --profiles.")
    _wf()._require_nonempty_csv(args.categories, code="invalid_categories", message="Specify one or more category names or 'all' for --categories.")
    invs = _wf().select_profiles(args.profiles, ws, home, args.scope, _wf().parse_categories(args.categories))
    selected_profiles = CANONICAL_PROFILES if args.profiles.strip().lower() == "all" else [p.strip() for p in args.profiles.split(",") if p.strip()]
    if is_inside_autoload_dir(out_dir, ws, home, configured_product_roots(selected_profiles, ws, home)):
        raise SafetyRefusalError("unsafe_output_dir", "Transfer folder sits inside an auto-loaded product path")
    entries: list[dict[str, Any]] = []
    excluded_all = _wf()._collect_unique_exclusions(invs)
    seen_env: set[str] = set()

    def _stage(rel: str, data: bytes, meta: dict[str, Any], exec_bit: bool = False) -> None:
        mode = 0o700 if exec_bit else 0o600
        if not args.dry_run:
            _wf().atomic_write_bytes(pending / rel, data, mode=mode, private_parent=True, dry_run=False)
        entries.append({"bundle_path": rel, "sha256": sha256_bytes(data), "mode": oct(mode), **meta})

    with _wf()._pending_transfer(out_dir, dry_run=args.dry_run) as pending:
        for inv in invs:
            _wf()._stage_inventory_for_export(inv, ws=ws, home=home, redact_secrets=args.redact_secrets, stage=_stage, excluded_all=excluded_all, seen_env=seen_env)

        by_cat: dict[str, int] = {}
        for m in entries:
            by_cat[m["category"]] = by_cat.get(m["category"], 0) + 1

        manifest = {"schema_version": 1, "tool_version": SCHEMA_VERSION, "scope": args.scope, "redact_secrets": args.redact_secrets, "profiles": [i.profile for i in invs], "entries": entries, "excluded": excluded_all}
        if not args.dry_run:
            _wf().atomic_write_bytes(pending / "MIGRATION.md", _wf()._render_transfer_markdown(out_dir, invs, entries, excluded_all, by_cat, scope=args.scope, redact_secrets=args.redact_secrets), mode=0o600, private_parent=True, dry_run=False)
            _wf().atomic_write_bytes(pending / "manifest.json", _wf()._json_utf8_bytes(manifest), mode=0o600, private_parent=True, dry_run=False)

    return {
        "ok": True, "command": "export-device", "version": SCHEMA_VERSION, "dry_run": args.dry_run,
        "redact_secrets": args.redact_secrets, "output_dir": str(out_dir), "exported_count": len(entries),
        "totals": {"profiles": len(invs), "exported_count": len(entries), "excluded_count": len(excluded_all), "by_category": by_cat},
        "profiles": [i.profile for i in invs],
        "entries": [{"bundle_path": m["bundle_path"], "profile": m["profile"], "category": m["category"], "scope": m["scope"], "has_secrets": m["has_secrets"], "secrets": m["secrets"], "sha256_prefix": m["sha256"][:8]} for m in entries],
        "excluded": excluded_all,
    }, 0
