from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    DiscoveredDocItem = DiscoveredEnvFile = DiscoveredRule = DiscoveredSkill = ProfileInventory = SCHEMA_VERSION = None
    SUBKIND_OWNER_PROFILE = SafetyRefusalError = USER_ONLY_DOC_CATEGORIES = USER_ONLY_DOC_SUBKINDS = _MAX_MANIFEST_ENTRIES = _lexical_abs = None
    checked_doc_name = configured_product_roots = get_nested_dict = is_project_dotenv = normalize_mcp_entry = parse_dotenv_secrets = None
    parse_frontmatter = resolve_profile = sha256_bytes = validate_contained = None

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

def _wf():
    import mc_workflows as wf
    return wf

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
    if manifest_size > _wf()._MAX_MANIFEST_JSON_BYTES:
        raise SafetyRefusalError(
            "manifest_too_large",
            f"Transfer manifest.json exceeds maximum allowed size ({manifest_size} > {_wf()._MAX_MANIFEST_JSON_BYTES} bytes)",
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
    _wf()._require_nonempty_csv(raw_cats, code="invalid_categories", message="Specify one or more category names or 'all' for --categories.")
    wanted_categories = _wf().parse_categories(raw_cats)
    in_dir, manifest, entries, verified = _load_and_verify_bundle(args.input)
    ws, home = _wf()._resolve_ws_home(args)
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
            if not _wf().is_excluded_asset(bp, in_dir / f"files/{prof}/{esc}/skills/{name}"):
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
        backups = _wf().BackupManager(bdir, home=home, workspace=ws, dry_run=args.dry_run, product_roots=configured_product_roots(inv_by_prof, ws, home))
        comb_act, comb_warn, comb_bak, fcode = [], [], [], 0
        for prof, pinv in inv_by_prof.items():
            sp, sc = _wf().execute_inventories_to_targets([pinv], [prof], backup_manager=backups, **exec_kw)
            comb_act.extend(sp["actions"])
            comb_warn.extend(sp["warnings"])
            comb_bak.extend(b for b in sp["backups"] if b not in comb_bak)
            fcode = max(fcode, sc)
        return {
            "ok": True, "command": "import-device", "version": SCHEMA_VERSION, "dry_run": args.dry_run,
            "target": "same", "redact_secrets": args.redact_secrets, **_wf()._migration_action_report(comb_act),
            "backups": comb_bak, "warnings": comb_warn,
            "verification": {"manifest_sha256": "verified", "native_ide_runtime": "not-run"},
        }, fcode

    targets = list(dict.fromkeys(resolve_profile(t) for t in raw_t.split(",") if t.strip()))
    payload, code = _wf().execute_inventories_to_targets(list(inv_by_prof.values()), targets, is_bundle_import=True, **exec_kw)
    payload["command"], payload["version"] = "import-device", SCHEMA_VERSION
    return payload, code
