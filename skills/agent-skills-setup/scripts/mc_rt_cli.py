from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    EPILOG_COMMON = SCHEMA_VERSION = SafetyRefusalError = _add_output_format_args = _add_scope_and_categories_args = _add_workspace_home_args = None
    _add_write_safety_args = _ansi = _normalize_sarif_uri = _time = _use_ansi_color = cmd_copy_files = None
    cmd_diff = cmd_doctor = cmd_export_device = cmd_import_device = cmd_inspect = cmd_list_profiles = None
    cmd_migrate = cmd_patch_mcp = cmd_sync_skills = warn_err = None

import argparse
import json
import tomllib
from typing import Any

def _format_sarif(payload: dict[str, Any]) -> str:
    findings = payload.get("findings") or []
    rule_map: dict[str, dict[str, Any]] = {}
    results: list[dict[str, Any]] = []
    sev_map = {"error": "error", "warning": "warning", "info": "note"}
    for f in findings:
        rid = str(f.get("code") or "finding")
        level = sev_map.get(str(f.get("severity") or "warning"), "warning")
        msg = str(f.get("message") or f.get("suggestion") or rid)
        if rid not in rule_map:
            rule_map[rid] = {
                "id": rid,
                "shortDescription": {"text": rid.replace("_", " ")},
                "defaultConfiguration": {"level": level},
                **({"help": {"text": str(f["hint"])}} if f.get("hint") else {}),
            }
        entry: dict[str, Any] = {
            "ruleId": rid,
            "level": level,
            "message": {"text": msg},
        }
        raw_path = f.get("path")
        if raw_path:
            phys: dict[str, Any] = {"artifactLocation": {"uri": _normalize_sarif_uri(str(raw_path))}}
            try:
                start_line = int(f["line"]) if f.get("line") is not None else 0
            except (TypeError, ValueError):
                start_line = 0
            if start_line >= 1:
                reg: dict[str, Any] = {"startLine": start_line}
                try:
                    start_col = int(f["col"]) if f.get("col") is not None else 0
                except (TypeError, ValueError):
                    start_col = 0
                if start_col >= 1:
                    reg["startColumn"] = start_col
                phys["region"] = reg
            entry["locations"] = [{"physicalLocation": phys}]
        results.append(entry)
    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "agent-skills-setup",
                        "informationUri": "https://github.com/Luckycat133/skills-repo",
                        "version": SCHEMA_VERSION,
                        "rules": list(rule_map.values()),
                    }
                },
                "results": results,
            }
        ],
    }
    return json.dumps(sarif, indent=2, ensure_ascii=False)


def _format_pretty(subcmd: str, payload: dict[str, Any], elapsed_ms: float, *, color: bool) -> str:
    ms_str = f"{elapsed_ms:.0f}ms" if elapsed_ms >= 10 else f"{elapsed_ms:.1f}ms"
    def bold(s: str) -> str: return _ansi(s, "1", color)
    def dim(s: str) -> str: return _ansi(s, "2", color)
    def red(s: str) -> str: return _ansi(s, "1;31", color)
    def yellow(s: str) -> str: return _ansi(s, "1;33", color)
    def cyan(s: str) -> str: return _ansi(s, "1;36", color)
    def green(s: str) -> str: return _ansi(s, "1;32", color)

    lines: list[str] = [f"{bold('agent-skills-setup')} {cyan(subcmd)} {dim(f'(v{SCHEMA_VERSION}, {ms_str})')}"]
    if not payload.get("ok", True):
        lines.append(f"  {red('ERROR')} [{payload.get('error', 'error')}]: {payload.get('message', '')}")
        return "\n".join(lines)

    if subcmd == "doctor":
        c = payload.get("counts", {})
        status = green("HEALTHY") if payload.get("healthy") else red("ISSUES FOUND")
        sup = int(payload.get("suppressed_count") or 0)
        bsl = int(payload.get("baselined_count") or 0)
        extra_meta = ""
        if sup:
            extra_meta += f" | suppressed={sup}"
        if bsl:
            extra_meta += f" | baselined={bsl}"
        lines.append(
            f"  Status: {status} | errors={red(str(c.get('error', 0)))} "
            f"warnings={yellow(str(c.get('warning', 0)))} info={cyan(str(c.get('info', 0)))} "
            f"| profiles={payload.get('profiles_checked', 0)}{extra_meta}"
        )
        for f in payload.get("findings") or []:
            sev = str(f.get("severity", "info"))
            badge = red("✖ ERROR") if sev == "error" else (yellow("▲ WARN ") if sev == "warning" else cyan("i INFO "))
            code_id = str(f.get("code", ""))
            loc = str(f.get("path") or f.get("suggestion") or "")
            extra = f" [{f['server']}: {f['package']}]" if f.get("server") and f.get("package") else ""
            if f.get("pattern"):
                extra += f" [{f['server']}: {f['pattern']}]" if f.get("server") else f" [{f['pattern']}]"
            if f.get("codepoints"):
                extra += f" ({', '.join(f['codepoints'][:4])})"
            lines.append(f"  {badge}  {bold(code_id):<34}  {loc}{extra}")
        return "\n".join(lines)

    if subcmd == "diff":
        drifted = payload.get("drifted", False)
        badge = yellow("DRIFT") if drifted else green("IN SYNC")
        fp_mode = payload.get("fingerprint_mode", "ephemeral_hmac_sha256")
        lines.append(f"  Status: {badge} | source={bold(str(payload.get('source', '')))} | fingerprint={dim(str(fp_mode))}")
        for t in payload.get("targets") or []:
            tc = t.get("counts", {})
            tname = str(t.get("profile") or t.get("target") or "")
            lines.append(
                f"  Target {bold(tname)}: "
                f"identical={green(str(tc.get('identical', 0)))} "
                f"diverged={yellow(str(tc.get('diverged', 0)))} "
                f"only_source={cyan(str(tc.get('only_in_source', 0)))} "
                f"only_target={cyan(str(tc.get('only_in_target', 0)))}"
            )
            for item in t.get("diverged") or []:
                lbl = item.get("key", "") if isinstance(item, dict) else str(item)
                lines.append(f"    {yellow('~ DIVERGED')}   {lbl}")
            for item in t.get("only_in_source") or []:
                lbl = item.get("key", "") if isinstance(item, dict) else str(item)
                lines.append(f"    {cyan('+ SOURCE')}     {lbl}")
            for item in t.get("only_in_target") or []:
                lbl = item.get("key", "") if isinstance(item, dict) else str(item)
                lines.append(f"    {cyan('- TARGET')}     {lbl}")
        return "\n".join(lines)

    if subcmd in ("migrate", "import-device", "sync-skills", "patch-mcp", "copy-files"):
        actions = payload.get("actions") or []
        summary = payload.get("summary") or {}
        dry = " (dry-run)" if payload.get("dry_run") else ""
        parts = [f"{k}={v}" for k, v in summary.items()] if summary else [f"actions={len(actions)}"]
        lines.append(f"  Result{dry}: {green('OK')} | " + " ".join(parts))
        if isinstance(pb := payload.get("pre_backup"), dict):
            pb_state = "planned" if pb.get("dry_run_planned") else f"saved ({pb.get('exported_count', 0)} items)"
            lines.append(f"  Pre-backup: {bold(str(pb.get('dir', '')))} [{pb_state}]")
        for a in actions[:40]:
            outc = str(a.get("outcome", ""))
            tag = green("✓ MIGRATED") if outc == "migrated" else (
                dim("· NOOP    ") if outc == "noop" else (
                    yellow("! HANDOFF ") if outc == "agent_handoff" else red(f"✖ {outc.upper():<8}")
                )
            )
            sec_tag = dim(" [0600 secret]") if a.get("has_secrets") else ""
            dest = a.get("destination") or a.get("intended_target") or a.get("target") or a.get("reason") or ""
            lines.append(f"  {tag}  {a.get('category', '')}:{a.get('id', '')} -> {dest}{sec_tag}")
        return "\n".join(lines)

    if subcmd == "inspect":
        profs = payload.get("profiles") or []
        lines.append(f"  Profiles scanned: {len(profs)} | scope={payload.get('scope', 'all')}")
        for pr in profs:
            cnt = pr.get("counts") or {}
            nonzero = ", ".join(f"{k}={v}" for k, v in cnt.items() if v)
            if nonzero:
                lines.append(f"  {green('●')} {bold(str(pr.get('profile', ''))):<18} {nonzero}")
        return "\n".join(lines)

    if subcmd == "export-device":
        target_label = payload.get("archive_path") or payload.get("output_dir") or payload.get("output") or ""
        extra = ""
        if payload.get("archive_sha256"):
            extra += f" | sha256={str(payload['archive_sha256'])[:12]}..."
        if payload.get("encrypted"):
            extra += " | encrypted=AES-256-CBC"
        if payload.get("handoff_prompt_path"):
            extra += f" | handoff={payload['handoff_prompt_path']}"
        lines.append(
            f"  Bundle: {bold(str(target_label))} | entries={payload.get('exported_count', len(payload.get('entries') or []))} "
            f"| redact_secrets={payload.get('redact_secrets', False)}{extra}"
        )
        return "\n".join(lines)

    lines.append(json.dumps(payload, indent=2, ensure_ascii=False))
    return "\n".join(lines)


def _md_cell(val: Any) -> str:
    return str(val or "").replace("\r", " ").replace("\n", " ").replace("|", "\\|")


def _format_markdown(subcmd: str, payload: dict[str, Any], elapsed_ms: float) -> str:
    ms_str = f"{elapsed_ms:.0f}ms" if elapsed_ms >= 10 else f"{elapsed_ms:.1f}ms"
    lines: list[str] = [f"# agent-skills-setup: `{subcmd}` (`v{SCHEMA_VERSION}`, {ms_str})", ""]
    if not payload.get("ok", True):
        lines.append(f"- **Error**: `{payload.get('error', 'error')}` — {payload.get('message', '')}")
        return "\n".join(lines)

    if subcmd == "doctor":
        c = payload.get("counts", {})
        sup = int(payload.get("suppressed_count") or 0)
        bsl = int(payload.get("baselined_count") or 0)
        extra_md = ""
        if sup:
            extra_md += f" | **Suppressed**: `{sup}`"
        if bsl:
            extra_md += f" | **Baselined**: `{bsl}`"
        lines.append(f"- **Healthy**: `{payload.get('healthy')}` | **Errors**: `{c.get('error', 0)}` | **Warnings**: `{c.get('warning', 0)}` | **Info**: `{c.get('info', 0)}`{extra_md}")
        fnds = payload.get("findings") or []
        if fnds:
            lines.extend(["", "| Severity | Code | Path / Target | Details |", "| --- | --- | --- | --- |"])
            for f in fnds:
                detail = _md_cell(f.get("message") or f.get("suggestion") or "")
                lines.append(f"| `{_md_cell(f.get('severity', ''))}` | `{_md_cell(f.get('code', ''))}` | `{_md_cell(f.get('path', ''))}` | {detail} |")
        return "\n".join(lines)

    if subcmd == "diff":
        lines.append(f"- **Source**: `{payload.get('source', '')}` | **Drifted**: `{payload.get('drifted', False)}` | **Fingerprint Mode**: `{payload.get('fingerprint_mode', '')}`")
        targets = payload.get("targets") or []
        if targets:
            lines.extend(["", "| Target | Identical | Diverged | Only in Source | Only in Target |", "| --- | ---: | ---: | ---: | ---: |"])
            for t in targets:
                tc = t.get("counts", {})
                tname = _md_cell(t.get("profile") or t.get("target") or "")
                lines.append(f"| `{tname}` | {tc.get('identical', 0)} | {tc.get('diverged', 0)} | {tc.get('only_in_source', 0)} | {tc.get('only_in_target', 0)} |")
        return "\n".join(lines)

    if subcmd in ("migrate", "import-device", "sync-skills", "patch-mcp", "copy-files"):
        actions = payload.get("actions") or []
        lines.append(f"- **Dry Run**: `{payload.get('dry_run', False)}` | **Actions**: `{len(actions)}`")
        if actions:
            lines.extend(["", "| Outcome | Category | ID | Target / Reason |", "| --- | --- | --- | --- |"])
            for a in actions[:50]:
                dest = _md_cell(a.get("destination") or a.get("intended_target") or a.get("target") or a.get("reason") or "")
                lines.append(f"| `{_md_cell(a.get('outcome', ''))}` | `{_md_cell(a.get('category', ''))}` | `{_md_cell(a.get('id', ''))}` | `{dest}` |")
        return "\n".join(lines)

    if subcmd == "inspect":
        profs = payload.get("profiles") or []
        lines.append(f"- **Scope**: `{payload.get('scope', 'all')}` | **Profiles scanned**: `{len(profs)}`")
        rows = [(pr.get("profile", ""), ", ".join(f"{k}={v}" for k, v in (pr.get("counts") or {}).items() if v)) for pr in profs]
        active = [(p, d) for p, d in rows if d]
        if active:
            lines.extend(["", "| Profile | Discovered Context |", "| --- | --- |"])
            for p, d in active:
                lines.append(f"| `{p}` | {d} |")
        return "\n".join(lines)

    lines.append("```json")
    lines.append(json.dumps(payload, indent=2, ensure_ascii=False))
    lines.append("```")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    fmt_cls = argparse.RawDescriptionHelpFormatter
    p = argparse.ArgumentParser(
        prog="migrate_context.py", description=__doc__, formatter_class=fmt_cls,
        epilog=(
            "Examples:\n"
            "  python3 scripts/migrate_context.py inspect --workspace . --scope all\n"
            "  python3 scripts/migrate_context.py migrate --source cursor --target claude-code --workspace .\n"
            "  python3 scripts/migrate_context.py migrate --source cursor --target codex --redact-secrets --dry-run\n"
            "  python3 scripts/migrate_context.py export-device --output ~/context-transfer --profiles all\n"
            "  python3 scripts/migrate_context.py import-device --input ~/context-transfer --target same\n"
            "  python3 scripts/migrate_context.py sync-skills --src-profile claude --dst-dir ~/.trae-cn/skills\n"
            "  python3 scripts/migrate_context.py patch-mcp --src-file ~/.junie/mcp/mcp.json --src-key-path mcpServers --dst-file .vscode/mcp.json --dst-key-path servers\n"
            "  python3 scripts/migrate_context.py copy-files --src .forge/commands --dst .qoder/commands\n\n"
            + EPILOG_COMMON
        ),
    )
    _add_output_format_args(p)
    sub = p.add_subparsers(dest="subcommand", required=True)

    def _sub(name: str, help_text: str, example: str, handler: Any) -> argparse.ArgumentParser:
        sp = sub.add_parser(name, help=help_text, epilog=f"Example:\n  {example}\n\n" + EPILOG_COMMON, formatter_class=fmt_cls)
        _add_output_format_args(sp)
        sp.set_defaults(func=handler)
        return sp

    plp = _sub("list-profiles", "List supported canonical profile IDs and aliases as JSON.", "python3 scripts/migrate_context.py list-profiles --search claude", cmd_list_profiles)
    plp.add_argument("--search", default=None, help="Optional case-insensitive filter across profile IDs and aliases.")

    pdoc = _sub("doctor", "Read-only, zero-secret-leak diagnostics for workspace and profile context.", "python3 scripts/migrate_context.py doctor --workspace . --scope all --summary", cmd_doctor)
    _add_workspace_home_args(pdoc)
    pdoc.add_argument("--profiles", default="all", help="Comma-separated profile names or 'all'.")
    pdoc.add_argument("--scope", choices=("project", "user", "all"), default="all", help="Scope to diagnose.")
    pdoc.add_argument("--summary", action="store_true", help="Return counts without full findings list.")
    pdoc.add_argument("--fail-on-issues", action="store_true", help="Exit with code 4 when error-level findings are detected.")
    pdoc.add_argument("--fail-on", choices=("error", "warning"), default=None, help="Fail with exit code 4 on 'error' or 'warning' (and higher) findings.")
    pdoc.add_argument("--ignore-code", action="append", default=None, help="Comma-separated (or repeatable) finding code(s) to suppress.")
    pdoc.add_argument("--baseline", default=None, help="Zero-secret JSON baseline file of accepted finding fingerprints to exclude.")
    pdoc.add_argument("--write-baseline", default=None, help="Write current non-suppressed finding fingerprints to a zero-secret JSON baseline file.")

    pi = _sub("inspect", "Bounded discovery of profiles, context objects, secret key fingerprints, and exclusions.", "python3 scripts/migrate_context.py inspect --workspace . --profiles antigravity,claude-code,codex --summary", cmd_inspect)
    _add_workspace_home_args(pi)
    pi.add_argument("--profiles", default="all", help="Comma-separated profile names or 'all' (run inspect --list-profiles to view all 55).")
    _add_scope_and_categories_args(pi)
    pi.add_argument("--summary", action="store_true", help="Return compact category counts and secret key names instead of every item.")
    pi.add_argument("--list-profiles", action="store_true", help="Return all supported canonical profile IDs and aliases as JSON without scanning.")

    pd = _sub("diff", "Read-only, zero-secret-leak drift comparison between a source profile and target profile(s).", "python3 scripts/migrate_context.py diff --source cursor --target claude-code --scope all", cmd_diff)
    pd.add_argument("--source", required=True, help="Source profile name.")
    pd.add_argument("--target", required=True, help="Comma-separated target profile name(s).")
    _add_workspace_home_args(pd)
    _add_scope_and_categories_args(pd, "Scope to compare.")
    pd.add_argument("--summary", action="store_true", help="Return compact drift counts per target without item lists.")
    pd.add_argument("--fail-on-drift", action="store_true", help="Exit with code 3 when drift is detected.")

    pm = _sub("migrate", "Migrate context (and secrets out-of-band in 0600 mode by default) between profiles.", "python3 scripts/migrate_context.py migrate --source cursor --target claude-code --scope project", cmd_migrate)
    pm.add_argument("--source", required=True, help="Source profile name or 'all'.")
    pm.add_argument("--target", required=True, help="Comma-separated target profile name(s).")
    _add_workspace_home_args(pm)
    _add_scope_and_categories_args(pm, "Scope to migrate.")
    _add_write_safety_args(pm, include_hooks_and_scope=True)

    pe = _sub("export-device", "Prepare a 0700/0600 device-transfer bundle (folder or encrypted single-file archive) plus MIGRATION.md and HANDOFF-PROMPT.md.", "python3 scripts/migrate_context.py export-device --profiles antigravity,trae-cn,claude-code --archive ~/transfer.tar.gz.enc --encrypt-passphrase-env AGENT_SKILLS_PASSPHRASE --handoff-prompt ~/HANDOFF-PROMPT.md", cmd_export_device)
    pe.add_argument("--output", default=None, help="New output folder path (default: ~/context-transfer-<UTC> unless --archive is used; refuses overwrite).")
    pe.add_argument("--archive", default=None, help="Write a deterministic 0600 single-file .tar.gz (or encrypted .tar.gz.enc) archive; omits loose folder if --output is unset.")
    pe.add_argument("--encrypt-passphrase-env", default=None, help="Environment variable holding the OpenSSL AES-256-CBC PBKDF2 passphrase (requires --archive; never echoed).")
    pe.add_argument("--encrypt-passphrase-file", default=None, help="Private non-symlink file holding the OpenSSL AES-256-CBC PBKDF2 passphrase (requires --archive; never echoed).")
    pe.add_argument("--handoff-prompt", default=None, help="Write a zero-secret self-bootstrapping HANDOFF-PROMPT.md descriptor to this new path.")
    _add_workspace_home_args(pe)
    pe.add_argument("--profiles", default="all", help="Comma-separated profile names or 'all'.")
    _add_scope_and_categories_args(pe, "Scope to export.")
    pe.add_argument("--redact-secrets", action="store_true", help="Redact secrets into env placeholders inside the bundle.")
    pe.add_argument("--dry-run", action="store_true", help="Preview bundle as JSON with zero filesystem writes.")

    pimp = _sub("import-device", "Verify SHA-256 checksums and restore or cross-migrate a device-transfer folder or (.tar.gz / .tar.gz.enc) archive.", "python3 scripts/migrate_context.py import-device --input ~/transfer.tar.gz.enc --decrypt-passphrase-env AGENT_SKILLS_PASSPHRASE --pre-backup-dir ~/pre-snapshot --target same", cmd_import_device)
    pimp.add_argument("--input", required=True, help="Transfer folder or .tar.gz / .tar.gz.enc archive created by export-device.")
    pimp.add_argument("--expected-sha256", default=None, help="Expected 64-hex SHA-256 digest of the input archive file (verified before decrypting/unpacking).")
    pimp.add_argument("--decrypt-passphrase-env", default=None, help="Environment variable holding the decryption passphrase for an encrypted archive.")
    pimp.add_argument("--decrypt-passphrase-file", default=None, help="Private non-symlink file holding the decryption passphrase for an encrypted archive.")
    pimp.add_argument("--pre-backup-dir", default=None, help="Snapshot existing destination configs for affected profiles into this new 0700/0600 folder BEFORE modifying any file.")
    pimp.add_argument("--target", default="same", help="'same' (default) or comma-separated target profile(s).")
    pimp.add_argument("--profiles", default="all", help="Comma-separated source profiles from the bundle to restore, or 'all'.")
    _add_workspace_home_args(pimp)
    _add_scope_and_categories_args(pimp, "Scope filter.")
    _add_write_safety_args(pimp, include_hooks_and_scope=True)

    pp = _sub("patch-mcp", "Composable out-of-band MCP server + secret patcher for any JSON/JSONC/TOML client.", "python3 scripts/migrate_context.py patch-mcp --src-file ~/.bob/settings/mcp.json --src-key-path mcpServers --dst-file .codex/config.toml --dst-key-path mcp_servers", cmd_patch_mcp)
    pp.add_argument("--src-file", required=True, help="Source MCP config file.")
    pp.add_argument("--src-key-path", default="mcpServers", help="Dotpath or '/json/pointer' to source MCP map.")
    pp.add_argument("--dst-file", required=True, help="Destination MCP config file.")
    pp.add_argument("--dst-key-path", help="Dotpath or '/json/pointer' to destination MCP map.")
    pp.add_argument("--src-format", choices=("auto", "json", "jsonc", "toml"), default="auto", help="Source format.")
    pp.add_argument("--dst-format", choices=("auto", "json", "toml"), default="auto", help="Destination format.")
    pp.add_argument("--servers", default=None, help="Optional comma-separated server names.")
    _add_workspace_home_args(pp)
    _add_write_safety_args(pp)

    ps = _sub("sync-skills", "Composable SKILL.md folder copier from any profile or directory to any tool's skills dir.", "python3 scripts/migrate_context.py sync-skills --src-profile claude-code --dst-dir ~/.trae-cn/skills", cmd_sync_skills)
    ps.add_argument("--src-dir", default=None, help="Source directory containing <skill>/SKILL.md folders.")
    ps.add_argument("--src-profile", default=None, help="Alternative: discover skills from a built-in profile (e.g. claude-code, antigravity, codex, trae-cn).")
    ps.add_argument("--scope", choices=("project", "user", "all"), default="user", help="Scope filter when --src-profile is used (default: user).")
    ps.add_argument("--dst-dir", required=True, help="Destination skills directory for any cataloged tool.")
    ps.add_argument("--skills", default=None, help="Optional comma-separated skill names to sync.")
    ps.add_argument("--synthesize-frontmatter", action="store_true", help="Synthesize name/description frontmatter when missing in SKILL.md.")
    _add_workspace_home_args(ps)
    _add_write_safety_args(ps)

    pc = _sub("copy-files", "Generic out-of-band full-copy primitive (never symlinks) for any file or directory.", "python3 scripts/migrate_context.py copy-files --src .forge/commands --dst .qoder/commands", cmd_copy_files)
    pc.add_argument("--src", required=True, help="Source file or directory to full-copy.")
    pc.add_argument("--dst", required=True, help="Destination file or directory.")
    _add_workspace_home_args(pc)
    _add_write_safety_args(pc)
    return p


def main(argv: list[str] | None = None) -> int:
    t0 = _time.perf_counter()
    args = build_parser().parse_args(argv)
    out_fmt = getattr(args, "output_format", "json")
    force_color = getattr(args, "force_color", None)
    subcmd = getattr(args, "subcommand", "")
    if out_fmt == "sarif" and subcmd != "doctor":
        err = {
            "ok": False,
            "error": "unsupported_format",
            "message": f"--format sarif is only supported for 'doctor', not '{subcmd}'.",
        }
        print(json.dumps(err, indent=2, ensure_ascii=False))
        return 2
    try:
        payload, code = args.func(args)
    except SafetyRefusalError as exc:
        warn_err(f"ERROR [{exc.code}]: {exc}")
        err_payload = {"ok": False, "error": exc.code, "message": str(exc), "details": exc.details}
        elapsed_ms = (_time.perf_counter() - t0) * 1000.0
        if out_fmt == "pretty":
            print(_format_pretty(subcmd, err_payload, elapsed_ms, color=_use_ansi_color(force_color)))
        elif out_fmt == "markdown":
            print(_format_markdown(subcmd, err_payload, elapsed_ms))
        else:
            print(json.dumps(err_payload, indent=2, ensure_ascii=False))
        return 2
    except (json.JSONDecodeError, tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        loc = f" (line {getattr(exc, 'lineno', '?')}, col {getattr(exc, 'colno', '?')})" if hasattr(exc, "lineno") else ""
        warn_err(f"PARSE ERROR: {exc.__class__.__name__}{loc}")
        print(json.dumps({"ok": False, "error": "parse_error", "message": f"Configuration syntax error{loc}; inspect structure without printing secret values."}, indent=2))
        return 2
    elapsed_ms = (_time.perf_counter() - t0) * 1000.0
    if out_fmt == "sarif":
        print(_format_sarif(payload))
    elif out_fmt == "pretty":
        print(_format_pretty(subcmd, payload, elapsed_ms, color=_use_ansi_color(force_color)))
    elif out_fmt == "markdown":
        print(_format_markdown(subcmd, payload, elapsed_ms))
    else:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    return code
