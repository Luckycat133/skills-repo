from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    BackupManager = DiscoveredDocItem = DiscoveredEnvFile = DiscoveredRule = DiscoveredSkill = ProfileInventory = None
    SCHEMA_VERSION = SUBKIND_OWNER_PROFILE = SafetyRefusalError = USER_ONLY_DOC_CATEGORIES = USER_ONLY_DOC_SUBKINDS = _MAX_ARCHIVE_BYTES = None
    _OPENSSL_MAGIC = _WriteCtx = _discover_skills_in_dir = _iter_contained_files = _lexical_abs = _migration_action_report = None
    _prepare_resource_bytes = _read_passphrase = _require_new_transfer_path = _require_nonempty_csv = _resolve_cli_endpoint = _resolve_ws_home = None
    _run_openssl_enc = _safe_extract_tar_gz = _snapshot_profiles_to_dir = _subcommand_outcome_payload = _synthesize_skill_frontmatter = _write_or_compare_target_bytes = None
    _write_skill_to_directory = act = apply_mcp_servers_to_file = apply_private_mode = checked_doc_name = configured_product_roots = None
    discover_profile = ensure_dir = execute_inventories_to_targets = get_nested_dict = is_excluded_asset = is_inside_autoload_dir = None
    is_project_dotenv = normalize_mcp_entry = parse_categories = parse_dotenv_secrets = parse_frontmatter = read_mcp_file = None
    resolve_profile = sha256_bytes = split_key_path = validate_contained = None

import argparse
import contextlib
import hashlib
import hmac
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path
from typing import Any

@contextlib.contextmanager
def _open_transfer_input(
    raw_input: str,
    *,
    expected_sha256: str | None = None,
    decrypt_env: str | None = None,
    decrypt_file: str | None = None,
):
    in_lex = _lexical_abs(raw_input)
    if in_lex.is_symlink():
        raise SafetyRefusalError("invalid_input_dir", f"Transfer input cannot be a symlink: {in_lex}")
    if in_lex.is_dir():
        if expected_sha256:
            raise SafetyRefusalError("expected_sha256_requires_archive", "--expected-sha256 applies only to archive files, not bundle directories.")
        if decrypt_env or decrypt_file:
            raise SafetyRefusalError("decrypt_requires_archive", "Decryption options apply only to encrypted archive files, not bundle directories.")
        yield in_lex.resolve(), {"input_kind": "directory", "archive_sha256": None, "encrypted": False}
        return
    if not in_lex.is_file():
        raise SafetyRefusalError("invalid_input_dir", f"Transfer input must be an ordinary directory or archive file: {in_lex}")

    in_file = in_lex.resolve()
    if in_file.stat().st_size > _MAX_ARCHIVE_BYTES:
        raise SafetyRefusalError(
            "archive_limit_exceeded",
            f"Archive file exceeds maximum allowed size ({_MAX_ARCHIVE_BYTES} bytes).",
        )
    with open(in_file, "rb") as afh:
        magic = afh.read(len(_OPENSSL_MAGIC))
        afh.seek(0)
        actual_sha = hashlib.file_digest(afh, "sha256").hexdigest()
    if expected_sha256:
        want = expected_sha256.strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", want):
            raise SafetyRefusalError("invalid_expected_sha256", "--expected-sha256 must be a 64-character hexadecimal SHA-256 digest.")
        if not hmac.compare_digest(actual_sha, want):
            raise SafetyRefusalError(
                "archive_checksum_mismatch",
                f"Archive SHA-256 mismatch: expected {want[:12]}..., got {actual_sha[:12]}...",
                {"expected_prefix": want[:12], "actual_prefix": actual_sha[:12]},
            )

    passphrase = _read_passphrase(decrypt_env, decrypt_file, action="decrypt")
    looks_encrypted = magic == _OPENSSL_MAGIC
    if looks_encrypted and passphrase is None:
        raise SafetyRefusalError(
            "encrypted_archive_requires_passphrase",
            "Transfer archive is encrypted; supply --decrypt-passphrase-env or --decrypt-passphrase-file.",
        )

    with tempfile.TemporaryDirectory(prefix=".import-unpack-") as tmp:
        apply_private_mode(Path(tmp), 0o700)
        tmp_path = Path(tmp)
        tgz_src = in_file
        if passphrase is not None:
            tgz_src = tmp_path / "decrypted.tar.gz"
            _run_openssl_enc(decrypt=True, src=in_file, dst=tgz_src, passphrase=passphrase)
            apply_private_mode(tgz_src, 0o600)
        extract_dir = tmp_path / "bundle"
        ensure_dir(extract_dir, private=True)
        bundle_root = _safe_extract_tar_gz(tgz_src, extract_dir)
        yield bundle_root, {
            "input_kind": "encrypted_archive" if passphrase is not None else "archive",
            "archive_sha256": actual_sha,
            "encrypted": passphrase is not None,
        }


def _load_and_verify_bundle(raw_input: str | Path) -> tuple[Path, dict[str, Any], list[dict[str, Any]], dict[str, bytes]]:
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
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    entries = manifest.get("entries")
    if not isinstance(entries, list):
        raise SafetyRefusalError("corrupt_manifest", "Invalid entries list in manifest.json")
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
    ws, home = _resolve_ws_home(args)
    pre_backup_raw = getattr(args, "pre_backup_dir", None)
    pre_backup_path: Path | None = None
    if pre_backup_raw:
        pre_lex = _lexical_abs(pre_backup_raw)
        pre_backup_path = pre_lex.resolve(strict=False)
        _require_new_transfer_path(pre_backup_path, raw_lex=pre_lex)
        if is_inside_autoload_dir(pre_backup_path, ws, home):
            raise SafetyRefusalError("unsafe_output_dir", f"Pre-backup folder sits inside an auto-loaded context path: {pre_backup_path}")
        if args.backup_dir and _lexical_abs(args.backup_dir).resolve(strict=False) == pre_backup_path:
            raise SafetyRefusalError("colliding_output_paths", "--pre-backup-dir and --backup-dir must be distinct paths.")

    with _open_transfer_input(
        args.input,
        expected_sha256=getattr(args, "expected_sha256", None),
        decrypt_env=getattr(args, "decrypt_passphrase_env", None),
        decrypt_file=getattr(args, "decrypt_passphrase_file", None),
    ) as (resolved_bundle_dir, input_meta):
        in_dir, manifest, entries, verified = _load_and_verify_bundle(resolved_bundle_dir)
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

        raw_t = (args.target or "same").strip()
        if raw_t.lower() == "same":
            target_profiles = list(dict.fromkeys(inv_by_prof.keys()))
            if not target_profiles:
                target_profiles = sorted(wanted_profiles) if wanted_profiles is not None else effective_profiles
        else:
            target_profiles = list(dict.fromkeys(resolve_profile(t) for t in raw_t.split(",") if t.strip()))

        bdir = Path(args.backup_dir) if args.backup_dir else None
        # Validate BackupManager BEFORE creating pre-backup snapshot so invalid --backup-dir fails cleanly
        same_backups = (
            BackupManager(bdir, home=home, workspace=ws, dry_run=args.dry_run, product_roots=configured_product_roots(target_profiles, ws, home))
            if raw_t.lower() == "same" else
            BackupManager(bdir, home=home, workspace=ws, dry_run=args.dry_run, product_roots=configured_product_roots(target_profiles, ws, home))
        )

        pre_backup_info: dict[str, Any] | None = None
        if pre_backup_path is not None:
            if is_inside_autoload_dir(pre_backup_path, ws, home, configured_product_roots(target_profiles, ws, home)):
                raise SafetyRefusalError("unsafe_output_dir", "Pre-backup folder sits inside an auto-loaded product path")
            if args.dry_run:
                pre_backup_info = {
                    "dir": str(pre_backup_path), "profiles": target_profiles,
                    "exported_count": None, "dry_run_planned": True,
                }
            else:
                snap_count = _snapshot_profiles_to_dir(
                    pre_backup_path, profiles=target_profiles, ws=ws, home=home, scope=args.scope, categories=wanted_categories,
                )
                pre_backup_info = {
                    "dir": str(pre_backup_path), "profiles": target_profiles,
                    "exported_count": snap_count, "dry_run_planned": False,
                }

        exec_kw = dict(workspace=ws, home=home, scope=args.scope, redact_secrets=args.redact_secrets, activate_hooks=args.activate_hooks, allow_broaden_scope=args.allow_broaden_scope, allow_git_tracked_secrets=args.allow_git_tracked_secrets, strict_conflicts=args.strict_conflicts, backup_dir=bdir, dry_run=args.dry_run)
        if raw_t.lower() == "same":
            backups = same_backups
            comb_act, comb_warn, comb_bak, fcode = [], [], [], 0
            for prof, pinv in inv_by_prof.items():
                sp, sc = execute_inventories_to_targets([pinv], [prof], backup_manager=backups, **exec_kw)
                comb_act.extend(sp["actions"])
                comb_warn.extend(sp["warnings"])
                comb_bak.extend(b for b in sp["backups"] if b not in comb_bak)
                fcode = max(fcode, sc)
            out_payload: dict[str, Any] = {
                "ok": True, "command": "import-device", "version": SCHEMA_VERSION, "dry_run": args.dry_run,
                "target": "same", "redact_secrets": args.redact_secrets, **_migration_action_report(comb_act),
                "backups": comb_bak, "warnings": comb_warn,
                "verification": {
                    "manifest_sha256": "verified",
                    "input_kind": input_meta["input_kind"],
                    **({"archive_sha256": input_meta["archive_sha256"]} if input_meta["archive_sha256"] else {}),
                    "native_ide_runtime": "not-run",
                },
            }
            if pre_backup_info is not None:
                out_payload["pre_backup"] = pre_backup_info
            return out_payload, fcode

        payload, code = execute_inventories_to_targets(list(inv_by_prof.values()), target_profiles, is_bundle_import=True, **exec_kw)
        payload["command"], payload["version"] = "import-device", SCHEMA_VERSION
        if isinstance(payload.get("verification"), dict):
            payload["verification"]["input_kind"] = input_meta["input_kind"]
            if input_meta["archive_sha256"]:
                payload["verification"]["archive_sha256"] = input_meta["archive_sha256"]
        if pre_backup_info is not None:
            payload["pre_backup"] = pre_backup_info
        return payload, code


def infer_mcp_style_from_key(key_path: str, fmt: str, path: Path) -> str:
    if fmt == "toml" or path.suffix.lower() == ".toml":
        return "vibe_toml" if ".vibe" in path.parts else "codex_toml"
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


EPILOG_COMMON = """Exit codes:
  0  Success (isolated conflicts or agent_handoff items are reported in stdout JSON).
  2  Invalid CLI usage or safety refusal (symlink escape, existing output path,
     unsafe backup path, or Git-tracked secret target refusal).
  3  Unresolved conflicts, agent_handoff, or deferred items when --strict-conflicts is passed.
  4  Doctor diagnostics detected findings breaching --fail-on-issues or --fail-on error|warning.
"""


def _add_workspace_home_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--workspace", default=".", help="Workspace project directory (default: .).")
    parser.add_argument("--home", default=str(Path.home()), help="User home directory (default: ~).")


def _add_scope_and_categories_args(parser: argparse.ArgumentParser, scope_help: str = "Scope filter.") -> None:
    parser.add_argument("--scope", choices=("project", "user", "all"), default="all", help=scope_help)
    parser.add_argument("--categories", default="all", help="Comma-separated categories or 'all'.")


def _add_write_safety_args(parser: argparse.ArgumentParser, *, include_hooks_and_scope: bool = False) -> None:
    parser.add_argument("--redact-secrets", action="store_true", help="Replace secrets with env placeholders instead of copying out-of-band.")
    if include_hooks_and_scope:
        parser.add_argument("--activate-hooks", action="store_true", help="Activate compatible hooks instead of returning agent_handoff.")
        parser.add_argument("--allow-broaden-scope", action="store_true", help="Merge glob rules into root instructions when target lacks file-glob rules.")
    parser.add_argument("--allow-git-tracked-secrets", action="store_true", help="Allow writing literal secrets into Git-tracked files.")
    parser.add_argument("--strict-conflicts", action="store_true", help="Exit with code 3 when conflicts, deferred, or agent_handoff items remain.")
    parser.add_argument("--backup-dir", default=None, help="Opt-in private 0700 backup directory before overwriting existing files (none created by default).")
    parser.add_argument("--dry-run", action="store_true", help="Preview actions with zero filesystem writes.")


def _add_output_format_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=("json", "pretty", "markdown", "sarif"),
        default=argparse.SUPPRESS,
        help="Output format: json (default), pretty (terminal summary), markdown (PR report), or sarif (SARIF 2.1.0 for doctor).",
    )
    parser.add_argument("--color", dest="force_color", action="store_const", const=True, default=argparse.SUPPRESS, help="Force ANSI colors in pretty output.")
    parser.add_argument("--no-color", dest="force_color", action="store_const", const=False, default=argparse.SUPPRESS, help="Disable ANSI colors in pretty output.")


def _use_ansi_color(force_color: bool | None) -> bool:
    if force_color is True:
        return True
    if force_color is False:
        return False
    if os.environ.get("NO_COLOR") is not None:
        return False
    return bool(getattr(sys.stdout, "isatty", lambda: False)())


def _ansi(text: str, code: str, enabled: bool) -> str:
    return f"\x1b[{code}m{text}\x1b[0m" if enabled else text


def _normalize_sarif_uri(raw_path: str) -> str:
    p = raw_path.replace("\\", "/")
    if p.startswith("$WORKSPACE/"):
        return p[len("$WORKSPACE/") :]
    return p
