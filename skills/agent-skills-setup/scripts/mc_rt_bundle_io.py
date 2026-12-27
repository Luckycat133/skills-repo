from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    ARG_SECRET_RE = BEARER_LITERAL_RE = CANONICAL_PROFILES = INLINE_SECRET_RE = ProfileInventory = PurePosixPath = None
    PureWindowsPath = SCHEMA_VERSION = SafetyRefusalError = URL_QUERY_SECRET_RE = URL_USERINFO_RE = _BoundedReader = None
    _MAX_ARCHIVE_BYTES = _MAX_ARCHIVE_MEMBERS = _OPENSSL_PBKDF2_ITER = _collect_unique_exclusions = _json_utf8_bytes = _lexical_abs = None
    _render_transfer_markdown = _require_nonempty_csv = _require_private_windows_path = _resolve_ws_home = _stage_inventory_for_export = _strip_single_trailing_newline = None
    apply_private_mode = atomic_write_bytes = configured_product_roots = ensure_dir = is_inside_autoload_dir = logical_path_str = None
    parse_categories = select_profiles = sha256_bytes = validate_contained = None

import argparse
import contextlib
import gzip
import io
import os
import shutil
import stat
import subprocess
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

def _read_passphrase(env_name: str | None, file_path: str | None, *, action: str) -> str | None:
    if env_name and file_path:
        raise SafetyRefusalError(
            "conflicting_passphrase_options",
            f"Specify at most one passphrase source for {action} (--{action}-passphrase-env or --{action}-passphrase-file).",
        )
    cleaned: str | None = None
    if env_name:
        val = os.environ.get(env_name)
        if val is None:
            raise SafetyRefusalError("missing_passphrase", f"Passphrase environment variable '{env_name}' is not set.")
        cleaned = _strip_single_trailing_newline(val)
        if not cleaned:
            raise SafetyRefusalError("missing_passphrase", f"Passphrase environment variable '{env_name}' is empty.")
    elif file_path:
        p_lex = _lexical_abs(file_path)
        if p_lex.is_symlink() or not p_lex.is_file():
            raise SafetyRefusalError("invalid_passphrase_file", f"Passphrase file must be a regular non-symlink file: {p_lex}")
        if os.name == "nt":
            _require_private_windows_path(p_lex)
        else:
            st = p_lex.lstat()
            if (st.st_mode & 0o077) != 0:
                raise SafetyRefusalError(
                    "unsafe_passphrase_file_mode",
                    f"Passphrase file must have private owner-only permissions (0600): {p_lex}",
                )
        cleaned = _strip_single_trailing_newline(p_lex.read_text(encoding="utf-8"))
        if not cleaned:
            raise SafetyRefusalError("missing_passphrase", f"Passphrase file is empty: {p_lex}")
    if cleaned is not None and any(ch in cleaned for ch in ("\n", "\r", "\x00")):
        raise SafetyRefusalError(
            "invalid_passphrase",
            "Passphrase must be a single line and cannot contain embedded newlines or NUL bytes.",
        )
    return cleaned


def _run_openssl_enc(*, decrypt: bool, src: Path, dst: Path, passphrase: str) -> None:
    openssl_bin = shutil.which("openssl")
    if not openssl_bin:
        raise SafetyRefusalError("openssl_unavailable", "OpenSSL binary 'openssl' is required for archive encryption/decryption.")
    cmd = [
        openssl_bin, "enc",
        *(["-d"] if decrypt else []),
        "-aes-256-cbc", "-pbkdf2", "-iter", _OPENSSL_PBKDF2_ITER,
        *([] if decrypt else ["-salt"]),
        "-in", str(src), "-out", str(dst), "-pass", "stdin",
    ]
    res = subprocess.run(cmd, input=(passphrase + "\n").encode("utf-8"), capture_output=True, check=False)
    if res.returncode != 0:
        code = "archive_decrypt_failed" if decrypt else "archive_encrypt_failed"
        msg = (
            "OpenSSL decryption failed (verify passphrase and archive integrity)."
            if decrypt else "OpenSSL encryption failed."
        )
        raise SafetyRefusalError(code, msg)


def _pack_bundle_tar_gz(bundle_dir: Path, dst_tgz: Path) -> None:
    root = bundle_dir.resolve()
    items: list[tuple[str, Path, bool]] = []
    for cur_root, dirs, files in os.walk(root, followlinks=False):
        rpath = Path(cur_root)
        dirs.sort()
        files.sort()
        for d in dirs:
            dp = rpath / d
            if dp.is_symlink():
                raise SafetyRefusalError("symlink_escape", f"Refusing to archive symlink directory: {dp.name}")
            items.append((dp.relative_to(root).as_posix(), dp, True))
        for f in files:
            fp = rpath / f
            if fp.is_symlink():
                raise SafetyRefusalError("symlink_escape", f"Refusing to archive symlink file: {fp.name}")
            items.append((fp.relative_to(root).as_posix(), fp, False))
    items.sort(key=lambda item: item[0])
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
    fd = os.open(dst_tgz, flags, 0o600)
    with os.fdopen(fd, "wb") as raw_fh:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw_fh, compresslevel=6, mtime=0) as gz_fh:
            with tarfile.open(fileobj=gz_fh, mode="w", format=tarfile.PAX_FORMAT) as tf:
                for rel, path, is_dir in items:
                    ti = tarfile.TarInfo(name=rel)
                    ti.uid = 0
                    ti.gid = 0
                    ti.uname = ""
                    ti.gname = ""
                    ti.mtime = 0
                    if is_dir:
                        ti.type = tarfile.DIRTYPE
                        ti.mode = 0o700
                        tf.addfile(ti)
                    else:
                        st = path.lstat()
                        if not stat.S_ISREG(st.st_mode):
                            raise SafetyRefusalError("symlink_escape", f"Refusing to archive non-regular file: {path.name}")
                        data = path.read_bytes()
                        is_exec = os.name != "nt" and bool(st.st_mode & stat.S_IXUSR)
                        ti.type = tarfile.REGTYPE
                        ti.mode = 0o700 if is_exec else 0o600
                        ti.size = len(data)
                        tf.addfile(ti, io.BytesIO(data))
    apply_private_mode(dst_tgz, 0o600)


def _checked_archive_relpath(raw_name: str) -> Path:
    if not raw_name or "\x00" in raw_name or "\\" in raw_name or ":" in raw_name:
        raise SafetyRefusalError("unsafe_archive_member", f"Archive member uses forbidden path characters: {raw_name!r}")
    if raw_name.startswith("/") or PureWindowsPath(raw_name).drive:
        raise SafetyRefusalError("unsafe_archive_member", f"Archive member uses an absolute or drive-prefixed path: {raw_name}")
    posix_parts = [p for p in PurePosixPath(raw_name).parts if p not in ("", ".")]
    win_parts = [p for p in PureWindowsPath(raw_name).parts if p not in ("", ".")]
    if not posix_parts or ".." in posix_parts or ".." in win_parts:
        raise SafetyRefusalError("unsafe_archive_member", f"Archive member escapes extraction root: {raw_name}")
    return Path(*posix_parts)


def _safe_extract_tar_gz(src_tgz: Path, dst_dir: Path) -> Path:
    dst_root = dst_dir.resolve()
    # Allow slight tar header overhead above _MAX_ARCHIVE_BYTES while strictly bounding gzip decompression
    stream_cap = _MAX_ARCHIVE_BYTES + 32 * 1024 * 1024
    try:
        with open(src_tgz, "rb") as raw_fh:
            with gzip.GzipFile(fileobj=raw_fh, mode="rb") as gz_fh:
                bounded = _BoundedReader(gz_fh, stream_cap)
                with tarfile.open(fileobj=bounded, mode="r|") as tf:
                    member_count = 0
                    total_bytes = 0
                    for m in tf:
                        member_count += 1
                        if member_count > _MAX_ARCHIVE_MEMBERS:
                            raise SafetyRefusalError(
                                "archive_limit_exceeded",
                                f"Archive exceeds maximum allowed member count ({_MAX_ARCHIVE_MEMBERS}).",
                            )
                        if m.type not in (tarfile.REGTYPE, tarfile.AREGTYPE, tarfile.DIRTYPE):
                            raise SafetyRefusalError(
                                "unsafe_archive_member",
                                f"Rejected non-regular archive member '{m.name}'.",
                                {"member": m.name},
                            )
                        if m.isdir() and m.name.rstrip("/") in ("", "."):
                            continue
                        rel = _checked_archive_relpath(m.name)
                        if m.size < 0:
                            raise SafetyRefusalError("unsafe_archive_member", f"Invalid negative size for member '{m.name}'.")
                        total_bytes += m.size
                        if total_bytes > _MAX_ARCHIVE_BYTES:
                            raise SafetyRefusalError(
                                "archive_limit_exceeded",
                                f"Archive exceeds maximum uncompressed size ({_MAX_ARCHIVE_BYTES} bytes).",
                            )
                        target = (dst_root / rel).resolve(strict=False)
                        if not target.is_relative_to(dst_root):
                            raise SafetyRefusalError("unsafe_archive_member", f"Archive member escapes extraction root: {m.name}")
                        validate_contained(target, dst_root, f"archive:{rel.as_posix()}")
                        if m.isdir():
                            ensure_dir(target, private=True)
                        else:
                            fh = tf.extractfile(m)
                            if fh is None:
                                raise SafetyRefusalError("corrupt_archive", f"Unable to read archive member '{m.name}'.")
                            data = fh.read(m.size + 1)
                            if len(data) != m.size:
                                raise SafetyRefusalError("corrupt_archive", f"Archive member size mismatch for '{m.name}'.")
                            mode = 0o700 if (m.mode & 0o100) else 0o600
                            atomic_write_bytes(target, data, mode=mode, private_parent=True, dry_run=False, no_replace=True)
    except SafetyRefusalError:
        raise
    except (tarfile.TarError, gzip.BadGzipFile, EOFError, OSError) as exc:
        raise SafetyRefusalError("corrupt_archive", f"Failed to unpack transfer archive: {exc}") from exc

    if (dst_root / "manifest.json").is_file():
        return dst_root
    subdirs = [p for p in sorted(dst_root.iterdir()) if p.is_dir() and (p / "manifest.json").is_file()]
    if len(subdirs) == 1:
        return subdirs[0]
    raise SafetyRefusalError("missing_manifest", "Transfer archive does not contain a top-level manifest.json.")


def _detect_machine_path_items(invs: list[ProfileInventory], home: Path, home_lex: Path | None = None) -> list[dict[str, str]]:
    """Report only non-secret item IDs that embed the source $HOME path (never raw values)."""
    home_variants = tuple(dict.fromkeys(
        s for s in (str(home), str(home_lex) if home_lex is not None else "")
        if s and s != "/"
    ))
    if not home_variants:
        return []
    hits: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for inv in invs:
        for sc in ("project", "user"):
            for srv in inv.mcp_servers[sc]:
                candidates = [srv.command or "", *(a for a in srv.args if not _arg_contains_secret(a))]
                if any(hv in c for c in candidates for hv in home_variants):
                    key = (inv.profile, "mcp", srv.name)
                    if key not in seen:
                        seen.add(key)
                        hits.append({"profile": inv.profile, "category": "mcp", "id": srv.name})
        for d in inv.doc_items:
            if d.category == "settings" and not d.secrets:
                try:
                    txt = d.content.decode("utf-8", errors="ignore")
                except Exception:
                    txt = ""
                if any(hv in txt for hv in home_variants):
                    key = (inv.profile, d.category, d.name)
                    if key not in seen:
                        seen.add(key)
                        hits.append({"profile": inv.profile, "category": d.category, "id": d.name})
    return hits


def _arg_contains_secret(arg: str) -> bool:
    return bool(
        ARG_SECRET_RE.match(arg)
        or INLINE_SECRET_RE.search(arg)
        or BEARER_LITERAL_RE.search(arg)
        or URL_USERINFO_RE.match(arg)
        or URL_QUERY_SECRET_RE.search(arg)
    )


def _render_handoff_prompt(
    *,
    invs: list[ProfileInventory],
    entries: list[dict[str, Any]],
    by_cat: dict[str, int],
    scope: str,
    redact_secrets: bool,
    bundle_ref: str,
    archive_path: Path | None,
    archive_sha256: str | None,
    encrypted: bool,
    machine_path_hits: list[dict[str, str]],
) -> bytes:
    prof_csv = ",".join(i.profile for i in invs) or "all"
    archive_name = archive_path.name if archive_path is not None else Path(bundle_ref).name
    cat_summary = ", ".join(f"{k}={v}" for k, v in sorted(by_cat.items())) or "none"
    enc_note = "encrypted (passphrase supplied out-of-band, never printed)" if encrypted else "plain 0700/0600 bundle"
    secret_note = "redacted" if redact_secrets else "out-of-band 0600"

    lines = [
        f"# Handoff: {archive_name} (`{bundle_ref}`)",
        f"- Profiles: `{prof_csv}` | Scope: `{scope}` | Items: `{len(entries)}` ({cat_summary}) | {enc_note} | Secrets: {secret_note}",
        f"- Install/use **`agent-skills-setup`** from `Luckycat133/skills-repo` (`v{SCHEMA_VERSION}+`, full copy, no symlinks).",
        "- Preview with `--dry-run`, then snapshot existing target configs with `--pre-backup-dir` (plus `--backup-dir` for file backups) before importing.",
        "- Merge non-destructively without overwriting conflicts; never print secrets or passphrases.",
        "- Summarize imported counts, conflicts, `agent_handoff` hooks, and run `doctor --scope user --summary`.",
    ]
    if machine_path_hits:
        lines.append("- Machine-path hits (verify paths on destination):"
        )
        lines.extend(f"  - `{h['profile']}` / `{h['category']}` / `{h['id']}`" for h in machine_path_hits)
    lines.append("")
    return "\n".join(lines).encode("utf-8")


def _require_new_transfer_path(out_dir: Path, raw_lex: Path | None = None) -> None:
    for cand in (raw_lex, out_dir):
        if cand is not None and (cand.is_symlink() or cand.exists()):
            raise SafetyRefusalError("output_already_exists", f"Refusing to overwrite existing transfer path: {cand}")


def _snapshot_profiles_to_dir(
    out_dir: Path, *, profiles: list[str], ws: Path, home: Path, scope: str, categories: set[str],
) -> int:
    _require_new_transfer_path(out_dir)
    if is_inside_autoload_dir(out_dir, ws, home, configured_product_roots(profiles, ws, home)):
        raise SafetyRefusalError("unsafe_output_dir", f"Pre-backup folder sits inside an auto-loaded context path: {out_dir}")
    invs = select_profiles(",".join(profiles), ws, home, scope, categories)
    entries: list[dict[str, Any]] = []
    excluded_all = _collect_unique_exclusions(invs)
    seen_env: set[str] = set()

    with _pending_transfer(out_dir, dry_run=False) as pending:
        def _stage(rel: str, data: bytes, meta: dict[str, Any], exec_bit: bool = False) -> None:
            mode = 0o700 if exec_bit else 0o600
            atomic_write_bytes(pending / rel, data, mode=mode, private_parent=True, dry_run=False)
            entries.append({"bundle_path": rel, "sha256": sha256_bytes(data), "mode": oct(mode), **meta})

        for inv in invs:
            _stage_inventory_for_export(inv, ws=ws, home=home, redact_secrets=False, stage=_stage, excluded_all=excluded_all, seen_env=seen_env)
        by_cat: dict[str, int] = {}
        for m in entries:
            by_cat[m["category"]] = by_cat.get(m["category"], 0) + 1
        manifest = {
            "schema_version": 1, "tool_version": SCHEMA_VERSION, "scope": scope,
            "redact_secrets": False, "profiles": [i.profile for i in invs],
            "entries": entries, "excluded": excluded_all,
        }
        atomic_write_bytes(
            pending / "MIGRATION.md",
            _render_transfer_markdown(out_dir, invs, entries, excluded_all, by_cat, scope=scope, redact_secrets=False),
            mode=0o600, private_parent=True, dry_run=False,
        )
        atomic_write_bytes(pending / "manifest.json", _json_utf8_bytes(manifest), mode=0o600, private_parent=True, dry_run=False)
    return len(entries)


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
        pending.rename(out_dir)


def cmd_export_device(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    ws, home = _resolve_ws_home(args)
    archive_raw = getattr(args, "archive", None)
    enc_env = getattr(args, "encrypt_passphrase_env", None)
    enc_file = getattr(args, "encrypt_passphrase_file", None)
    handoff_raw = getattr(args, "handoff_prompt", None)

    if (enc_env or enc_file) and not archive_raw:
        raise SafetyRefusalError("encrypt_requires_archive", "Encryption options require --archive <path>.")
    passphrase = _read_passphrase(enc_env, enc_file, action="encrypt")
    encrypted = passphrase is not None

    archive_path: Path | None = None
    if archive_raw:
        archive_lex = _lexical_abs(archive_raw)
        archive_path = archive_lex.resolve(strict=False)
        _require_new_transfer_path(archive_path, raw_lex=archive_lex)
        if is_inside_autoload_dir(archive_path, ws, home):
            raise SafetyRefusalError("unsafe_output_dir", f"Transfer archive sits inside an auto-loaded context path: {archive_path}")

    handoff_path: Path | None = None
    if handoff_raw:
        handoff_lex = _lexical_abs(handoff_raw)
        handoff_path = handoff_lex.resolve(strict=False)
        _require_new_transfer_path(handoff_path, raw_lex=handoff_lex)
        if is_inside_autoload_dir(handoff_path, ws, home):
            raise SafetyRefusalError("unsafe_output_dir", f"Handoff prompt sits inside an auto-loaded context path: {handoff_path}")

    write_folder = bool(args.output) or archive_path is None
    if args.output:
        out_lex = _lexical_abs(args.output)
        out_dir = out_lex.resolve(strict=False)
    else:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out_dir = home / f"context-transfer-{ts}"
        if out_dir.exists() or out_dir.is_symlink():
            out_dir = home / f"context-transfer-{ts}-{os.getpid()}"
        out_lex = out_dir
    if write_folder:
        _require_new_transfer_path(out_dir, raw_lex=out_lex)
        if is_inside_autoload_dir(out_dir, ws, home):
            raise SafetyRefusalError("unsafe_output_dir", f"Transfer folder sits inside an auto-loaded context path: {out_dir}")

    output_targets = [p for p in (out_dir if write_folder else None, archive_path, handoff_path) if p is not None]
    if len(set(output_targets)) != len(output_targets):
        raise SafetyRefusalError("colliding_output_paths", "Output folder, --archive, and --handoff-prompt must be distinct paths.")

    _require_nonempty_csv(args.profiles, code="invalid_profiles", message="Specify one or more profile names or 'all' for --profiles.")
    _require_nonempty_csv(args.categories, code="invalid_categories", message="Specify one or more category names or 'all' for --categories.")
    invs = select_profiles(args.profiles, ws, home, args.scope, parse_categories(args.categories))
    selected_profiles = CANONICAL_PROFILES if args.profiles.strip().lower() == "all" else [p.strip() for p in args.profiles.split(",") if p.strip()]
    prod_roots = configured_product_roots(selected_profiles, ws, home)
    if write_folder and is_inside_autoload_dir(out_dir, ws, home, prod_roots):
        raise SafetyRefusalError("unsafe_output_dir", "Transfer folder sits inside an auto-loaded product path")
    if archive_path is not None and is_inside_autoload_dir(archive_path, ws, home, prod_roots):
        raise SafetyRefusalError("unsafe_output_dir", "Transfer archive sits inside an auto-loaded product path")
    if handoff_path is not None and is_inside_autoload_dir(handoff_path, ws, home, prod_roots):
        raise SafetyRefusalError("unsafe_output_dir", "Handoff prompt sits inside an auto-loaded product path")

    entries: list[dict[str, Any]] = []
    excluded_all = _collect_unique_exclusions(invs)
    seen_env: set[str] = set()
    machine_path_hits = _detect_machine_path_items(invs, home, _lexical_abs(args.home))
    portable_archive_ref = (
        logical_path_str(archive_path, ws, home) if archive_path is not None else logical_path_str(out_dir, ws, home)
    )

    def _build_bundle(pending: Path) -> dict[str, int]:
        def _stage(rel: str, data: bytes, meta: dict[str, Any], exec_bit: bool = False) -> None:
            mode = 0o700 if exec_bit else 0o600
            if not args.dry_run:
                atomic_write_bytes(pending / rel, data, mode=mode, private_parent=True, dry_run=False)
            entries.append({"bundle_path": rel, "sha256": sha256_bytes(data), "mode": oct(mode), **meta})

        for inv in invs:
            _stage_inventory_for_export(inv, ws=ws, home=home, redact_secrets=args.redact_secrets, stage=_stage, excluded_all=excluded_all, seen_env=seen_env)

        by_cat: dict[str, int] = {}
        for m in entries:
            by_cat[m["category"]] = by_cat.get(m["category"], 0) + 1

        manifest = {"schema_version": 1, "tool_version": SCHEMA_VERSION, "scope": args.scope, "redact_secrets": args.redact_secrets, "profiles": [i.profile for i in invs], "entries": entries, "excluded": excluded_all}
        if not args.dry_run:
            md_target_ref = out_dir if write_folder else Path(portable_archive_ref)
            atomic_write_bytes(pending / "MIGRATION.md", _render_transfer_markdown(md_target_ref, invs, entries, excluded_all, by_cat, scope=args.scope, redact_secrets=args.redact_secrets), mode=0o600, private_parent=True, dry_run=False)
            atomic_write_bytes(
                pending / "HANDOFF-PROMPT.md",
                _render_handoff_prompt(
                    invs=invs, entries=entries, by_cat=by_cat, scope=args.scope, redact_secrets=args.redact_secrets,
                    bundle_ref=portable_archive_ref, archive_path=archive_path, archive_sha256=None,
                    encrypted=encrypted, machine_path_hits=machine_path_hits,
                ),
                mode=0o600, private_parent=True, dry_run=False,
            )
            atomic_write_bytes(pending / "manifest.json", _json_utf8_bytes(manifest), mode=0o600, private_parent=True, dry_run=False)
        return by_cat

    archive_sha256: str | None = None
    archive_bytes: int | None = None

    def _emit_archive(bundle_src: Path) -> None:
        nonlocal archive_sha256, archive_bytes
        if archive_path is None or args.dry_run:
            return
        # Always stage plaintext tarball inside a private local OS temp dir (NEVER archive_path.parent,
        # which may be iCloud Drive / Dropbox / Google Drive!). Only publish the final ciphertext/archive.
        with tempfile.TemporaryDirectory(prefix=".archive-local-") as atmp:
            apply_private_mode(Path(atmp), 0o700)
            tmp_tgz = Path(atmp) / "bundle.tar.gz"
            _pack_bundle_tar_gz(bundle_src, tmp_tgz)
            final_tmp = tmp_tgz
            if passphrase is not None:
                tmp_enc = Path(atmp) / "bundle.tar.gz.enc"
                _run_openssl_enc(decrypt=False, src=tmp_tgz, dst=tmp_enc, passphrase=passphrase)
                apply_private_mode(tmp_enc, 0o600)
                final_tmp = tmp_enc
            raw_bytes = final_tmp.read_bytes()
            archive_sha256 = sha256_bytes(raw_bytes)
            archive_bytes = len(raw_bytes)
            _require_new_transfer_path(archive_path)
            atomic_write_bytes(archive_path, raw_bytes, mode=0o600, private_parent=False, dry_run=False, no_replace=True)

    if write_folder:
        with _pending_transfer(out_dir, dry_run=args.dry_run) as pending:
            by_cat = _build_bundle(pending)
        if archive_path is not None and not args.dry_run:
            _emit_archive(out_dir)
    else:
        if args.dry_run:
            by_cat = _build_bundle(out_dir)
        else:
            with tempfile.TemporaryDirectory(prefix=".export-stage-") as stmp:
                apply_private_mode(Path(stmp), 0o700)
                stage_root = Path(stmp) / "bundle"
                ensure_dir(stage_root / "files", private=True)
                by_cat = _build_bundle(stage_root)
                _emit_archive(stage_root)

    if handoff_path is not None and not args.dry_run:
        prompt_bytes = _render_handoff_prompt(
            invs=invs, entries=entries, by_cat=by_cat, scope=args.scope, redact_secrets=args.redact_secrets,
            bundle_ref=portable_archive_ref,
            archive_path=archive_path, archive_sha256=archive_sha256,
            encrypted=encrypted, machine_path_hits=machine_path_hits,
        )
        atomic_write_bytes(handoff_path, prompt_bytes, mode=0o600, private_parent=False, dry_run=False, no_replace=True)

    payload: dict[str, Any] = {
        "ok": True, "command": "export-device", "version": SCHEMA_VERSION, "dry_run": args.dry_run,
        "redact_secrets": args.redact_secrets,
        "output_dir": str(out_dir) if write_folder else None,
        "exported_count": len(entries),
        "totals": {"profiles": len(invs), "exported_count": len(entries), "excluded_count": len(excluded_all), "by_category": by_cat},
        "profiles": [i.profile for i in invs],
        "entries": [{"bundle_path": m["bundle_path"], "profile": m["profile"], "category": m["category"], "scope": m["scope"], "has_secrets": m["has_secrets"], "secrets": m["secrets"], "sha256_prefix": m["sha256"][:8]} for m in entries],
        "excluded": excluded_all,
        "machine_path_warnings": machine_path_hits,
    }
    if archive_path is not None:
        payload["archive_path"] = str(archive_path)
        payload["archive_sha256"] = archive_sha256
        payload["archive_bytes"] = archive_bytes
        payload["encrypted"] = encrypted
    if handoff_path is not None:
        payload["handoff_prompt_path"] = str(handoff_path)
    return payload, 0
