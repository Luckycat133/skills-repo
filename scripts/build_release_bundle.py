#!/usr/bin/env python3
"""Build and double-verify the deterministic 3-asset GitHub Release bundle."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import Any
import zipfile

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import package_skill  # noqa: E402

ROOT = SCRIPTS_DIR.parent
SLUG = "agent-skills-setup"
DEFAULT_REPO = "Luckycat133/skills-repo"
VERSION_RE = re.compile(r'^  version: "(0\.\d+\.\d+)"$', re.MULTILINE)
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")

# Defense-in-depth scan over the allowlisted release payload.
# Never log matched text or read files outside the allowlist.
SECRET_MARKERS = (
    re.compile(rb"-----BEGIN (?:RSA |OPENSSH |EC |DSA |ENCRYPTED )?PRIVATE KEY-----"),
    re.compile(rb"\b(?:ghp_|gho_|github_pat_)[A-Za-z0-9_]{25,}\b"),
    re.compile(rb"\bsk-ant-api[0-9]+-[A-Za-z0-9_-]{25,}\b"),
    re.compile(rb"\bAKIA[0-9A-Z]{16}\b"),
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def format_checksums(files: dict[str, bytes]) -> bytes:
    return "".join(f"{sha256_bytes(files[name])}  {name}\n" for name in sorted(files)).encode("utf-8")


def provenance_bytes(repo: str, tag: str, commit: str) -> bytes:
    return f"Repository: {repo}\nTag: {tag}\nCommit: {commit}\n".encode("utf-8")


def detect_skill_version(source_root: Path = ROOT) -> str:
    skill_md = source_root / "skills" / SLUG / "SKILL.md"
    text = skill_md.read_text(encoding="utf-8")
    parts = text.split("---", 2)
    if len(parts) < 3:
        raise ValueError(f"Missing YAML frontmatter in {skill_md}")
    matches = VERSION_RE.findall(parts[1])
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one metadata.version in {skill_md}")
    return matches[0]


def detect_git_commit(source_root: Path = ROOT) -> str:
    resolved_root = source_root.resolve()
    result = subprocess.run(
        ["git", "-C", str(resolved_root), "rev-parse", "--verify", "HEAD^{commit}"],
        capture_output=True, text=True, check=False, timeout=10,
    )
    commit = result.stdout.strip()
    if result.returncode != 0 or not COMMIT_RE.fullmatch(commit):
        raise ValueError(f"Could not determine 40-char git HEAD commit for {resolved_root}")
    return commit


def parse_stamp(raw: str | None) -> tuple[int, int, int, int, int, int]:
    if raw is None:
        now = datetime.now(timezone.utc)
        return (now.year, now.month, now.day, 0, 0, 0)
    match = DATE_RE.fullmatch(raw.strip())
    if not match:
        raise ValueError(f"Expected --stamp in YYYY-MM-DD format, got: {raw!r}")
    year, month, day = (int(group) for group in match.groups())
    # Validate calendar date and ZIP 1980 lower bound.
    datetime(year, month, day, tzinfo=timezone.utc)
    if year < 1980:
        raise ValueError("ZIP timestamps require year >= 1980")
    return (year, month, day, 0, 0, 0)


def read_verified_zip(path: Path) -> dict[str, tuple[bytes, int]]:
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError(f"ZIP member failed CRC: {path.name}")
        result: dict[str, tuple[bytes, int]] = {}
        for member in archive.infolist():
            name = member.filename
            posix = PurePosixPath(name)
            mode = member.external_attr >> 16
            if (
                not re.fullmatch(r"[a-zA-Z0-9._/-]+", name)
                or posix.is_absolute()
                or any(part.startswith(".") for part in posix.parts)
                or str(posix) != name
                or name in result
                or not stat.S_ISREG(mode)
                or (mode & 0o777) not in {0o644, 0o755}
            ):
                raise ValueError(f"Unexpected ZIP member path or type: {name!r}")
            result[name] = (archive.read(member), mode)
    return result


def verify_release_dir(
    output_dir: Path,
    *,
    version: str,
    tag: str,
    commit: str,
    repo: str = DEFAULT_REPO,
) -> dict[str, Any]:
    install_name = f"{SLUG}-{version}.zip"
    bundle_name = f"skills-repo-{tag}-bundle.zip"
    install_path = output_dir / install_name
    bundle_path = output_dir / bundle_name
    sums_path = output_dir / "SHA256SUMS"

    for required_asset in (install_path, bundle_path, sums_path):
        if not required_asset.is_file():
            raise ValueError(f"Missing release asset: {required_asset.name}")

    install = read_verified_zip(install_path)
    envelope = read_verified_zip(bundle_path)
    if any(not name.startswith(f"{SLUG}/") for name in install):
        raise ValueError("Installable ZIP contains a non-Skill member")
    required_members = {f"{SLUG}/SKILL.md", f"{SLUG}/LICENSE", f"{SLUG}/scripts/migrate_context.py"}
    if not required_members <= install.keys():
        raise ValueError("Installable ZIP is missing required Skill files")
    if set(envelope) != set(install) | {"llms.txt", "SOURCE.txt", "SHA256SUMS"}:
        raise ValueError("Release bundle does not contain the exact installable Skill + provenance set")
    if any(envelope[name] != member for name, member in install.items()):
        raise ValueError("Release bundle does not preserve canonical Skill bytes/modes")
    executables = sorted(name for name, (_, mode) in envelope.items() if mode & 0o111)
    if executables != [f"{SLUG}/scripts/migrate_context.py"]:
        raise ValueError(f"Only the canonical helper may be executable; found: {executables}")

    ver_re = re.escape(version).encode("ascii")
    if not re.search(rb'^  version: "' + ver_re + rb'"$', install[f"{SLUG}/SKILL.md"][0], re.MULTILINE):
        raise ValueError("Skill SKILL.md version does not match release version")
    if not re.search(rb'^SCHEMA_VERSION = "' + ver_re + rb'"$', install[f"{SLUG}/scripts/migrate_context.py"][0], re.MULTILINE):
        raise ValueError("migrate_context.py SCHEMA_VERSION does not match release version")
    if f"Source version: {version}.".encode("utf-8") not in envelope["llms.txt"][0]:
        raise ValueError("llms.txt Source version does not match release version")
    if envelope["SOURCE.txt"][0] != provenance_bytes(repo, tag, commit):
        raise ValueError("SOURCE.txt provenance does not match repository/tag/commit")

    inner = {name: data for name, (data, _) in envelope.items() if name != "SHA256SUMS"}
    if any(pattern.search(data) for data in inner.values() for pattern in SECRET_MARKERS):
        raise ValueError("Unexpected credential-like material in the allowlisted release payload")
    if envelope["SHA256SUMS"][0] != format_checksums(inner):
        raise ValueError("Internal SHA256SUMS does not match unpacked bundle files")

    outer_bytes = {name: (output_dir / name).read_bytes() for name in (install_name, bundle_name)}
    sums_bytes = sums_path.read_bytes()
    if sums_bytes != format_checksums(outer_bytes):
        raise ValueError("External SHA256SUMS does not match both release ZIPs")

    return {
        "skill_file_count": len(install),
        "inner_checksum_count": len(inner),
        "assets": {
            install_name: {
                "path": str(install_path),
                "bytes": len(outer_bytes[install_name]),
                "sha256": sha256_bytes(outer_bytes[install_name]),
            },
            bundle_name: {
                "path": str(bundle_path),
                "bytes": len(outer_bytes[bundle_name]),
                "sha256": sha256_bytes(outer_bytes[bundle_name]),
            },
            "SHA256SUMS": {
                "path": str(sums_path),
                "bytes": len(sums_bytes),
                "sha256": sha256_bytes(sums_bytes),
            },
        },
    }


def _build_once(
    source_root: Path,
    staging_dir: Path,
    *,
    version: str,
    tag: str,
    commit: str,
    stamp: tuple[int, int, int, int, int, int],
    repo: str,
) -> dict[str, Any]:
    install_name = f"{SLUG}-{version}.zip"
    bundle_name = f"skills-repo-{tag}-bundle.zip"
    skill_dir = source_root / "skills" / SLUG
    llms_path = source_root / "llms.txt"
    if not llms_path.is_file():
        raise ValueError(f"Missing llms.txt at {llms_path}")

    package_skill.build(staging_dir / install_name, skill=skill_dir)
    payload = read_verified_zip(staging_dir / install_name)
    payload["llms.txt"] = (llms_path.read_bytes(), 0o100644)
    payload["SOURCE.txt"] = (provenance_bytes(repo, tag, commit), 0o100644)
    payload["SHA256SUMS"] = (
        format_checksums({name: data for name, (data, _) in payload.items()}),
        0o100644,
    )

    with zipfile.ZipFile(staging_dir / bundle_name, "x") as archive:
        for name, (data, mode) in sorted(payload.items()):
            info = zipfile.ZipInfo(name, stamp)
            info.create_system = 3
            info.external_attr = mode << 16
            info.compress_type = zipfile.ZIP_STORED
            archive.writestr(info, data)

    outer = {name: (staging_dir / name).read_bytes() for name in (install_name, bundle_name)}
    (staging_dir / "SHA256SUMS").write_bytes(format_checksums(outer))
    return verify_release_dir(staging_dir, version=version, tag=tag, commit=commit, repo=repo)


def build_release(
    output_dir: Path,
    *,
    source_root: Path = ROOT,
    version: str | None = None,
    tag: str | None = None,
    commit: str | None = None,
    stamp: tuple[int, int, int, int, int, int] | None = None,
    repo: str = DEFAULT_REPO,
) -> dict[str, Any]:
    source_root = source_root.resolve()
    skill_root = (source_root / "skills" / SLUG).resolve()
    output_dir = output_dir.expanduser().absolute()
    if output_dir == skill_root or skill_root in output_dir.resolve(strict=False).parents:
        raise ValueError("Output directory must be outside the Skill source")
    if output_dir.is_symlink():
        raise ValueError("Output directory cannot be a symlink")
    resolved_output = output_dir.resolve(strict=False)
    if resolved_output == skill_root or skill_root in resolved_output.parents:
        raise ValueError("Output directory must be outside the Skill source")
    if output_dir.exists():
        if not output_dir.is_dir():
            raise ValueError("Output path exists and is not a directory")
        if any(output_dir.iterdir()):
            raise ValueError("Refusing to write into non-empty output directory; choose a new or empty path")
    elif not output_dir.parent.is_dir():
        raise ValueError("Output parent directory must already exist")

    resolved_version = version or detect_skill_version(source_root)
    resolved_tag = tag or f"v{resolved_version}"
    resolved_commit = commit or detect_git_commit(source_root)
    if not COMMIT_RE.fullmatch(resolved_commit):
        raise ValueError(f"Commit must be a 40-character lowercase hex SHA, got: {resolved_commit!r}")
    resolved_stamp = stamp or parse_stamp(None)

    changelog = source_root / "CHANGELOG.md"
    if changelog.is_file() and f"## [{resolved_version}]" not in changelog.read_text(encoding="utf-8"):
        raise ValueError(f"CHANGELOG.md does not contain a '## [{resolved_version}]' section")

    with TemporaryDirectory() as stage_a_raw, TemporaryDirectory() as stage_b_raw:
        stage_a, stage_b = Path(stage_a_raw), Path(stage_b_raw)
        summary_a = _build_once(
            source_root, stage_a, version=resolved_version, tag=resolved_tag,
            commit=resolved_commit, stamp=resolved_stamp, repo=repo,
        )
        summary_b = _build_once(
            source_root, stage_b, version=resolved_version, tag=resolved_tag,
            commit=resolved_commit, stamp=resolved_stamp, repo=repo,
        )
        digests_a = {name: meta["sha256"] for name, meta in summary_a["assets"].items()}
        digests_b = {name: meta["sha256"] for name, meta in summary_b["assets"].items()}
        if digests_a != digests_b:
            raise ValueError("Non-reproducible release build detected across isolated staging runs")

        output_dir.mkdir(exist_ok=True)
        for asset_name in summary_a["assets"]:
            target = output_dir / asset_name
            if target.exists() or target.is_symlink():
                raise ValueError(f"Refusing to overwrite existing release asset: {target}")
            shutil.copyfile(stage_a / asset_name, target)

    verified = verify_release_dir(
        output_dir, version=resolved_version, tag=resolved_tag, commit=resolved_commit, repo=repo,
    )
    return {
        "ok": True,
        "repository": repo,
        "version": resolved_version,
        "tag": resolved_tag,
        "commit": resolved_commit,
        "stamp": f"{resolved_stamp[0]:04d}-{resolved_stamp[1]:02d}-{resolved_stamp[2]:02d}",
        "reproducible_double_build": True,
        "output_dir": str(output_dir),
        **verified,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir", required=True, type=Path,
        help="New or empty directory outside skills/agent-skills-setup/ to receive the 3 release assets.",
    )
    parser.add_argument("--source-root", default=ROOT, type=Path, help="Repository root (default: auto-detected).")
    parser.add_argument("--version", default=None, help="Release version (default: metadata.version in SKILL.md).")
    parser.add_argument("--tag", default=None, help="Release tag (default: v<version>).")
    parser.add_argument("--commit", default=None, help="Immutable 40-char commit SHA (default: git HEAD).")
    parser.add_argument("--stamp", default=None, help="Deterministic bundle UTC date YYYY-MM-DD (default: today UTC).")
    parser.add_argument("--repo", default=DEFAULT_REPO, help=f"GitHub repository slug (default: {DEFAULT_REPO}).")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        stamp = parse_stamp(args.stamp)
        result = build_release(
            args.output_dir,
            source_root=args.source_root,
            version=args.version,
            tag=args.tag,
            commit=args.commit,
            stamp=stamp,
            repo=args.repo,
        )
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
