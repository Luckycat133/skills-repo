#!/usr/bin/env python3
"""Maintainer-only packaging; never reads or modifies user IDE configuration."""
from __future__ import annotations

import argparse
from collections.abc import Iterator
import hashlib
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
from tempfile import TemporaryDirectory
import unicodedata
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "agent-skills-setup"
EXECUTABLE_REL_PATHS = frozenset({
    "scripts/migrate_context.py",
})
SIBLING_SCRIPT_REL_PATHS = frozenset({
    'scripts/mc_discovery.py',
    'scripts/mc_fs_safety.py',
    'scripts/mc_mcp_serialize.py',
    'scripts/mc_parsers.py',
    'scripts/mc_rt_bundle_crypto.py',
    'scripts/mc_rt_bundle_io.py',
    'scripts/mc_rt_cli.py',
    'scripts/mc_rt_constants.py',
    'scripts/mc_rt_doc_apply.py',
    'scripts/mc_rt_doctor.py',
    'scripts/mc_rt_fs_locks.py',
    'scripts/mc_rt_inventory.py',
    'scripts/mc_rt_mcp_apply.py',
    'scripts/mc_rt_profiles.py',
    'scripts/mc_rt_redaction.py',
    'scripts/mc_rt_rule_apply.py',
    'scripts/mc_rt_rules_scan.py',
    'scripts/mc_workflows.py',
    'scripts/mc_workflows_bundle.py',
    'scripts/mc_workflows_ops.py',
    'scripts/mc_writers.py',
    'scripts/mc_writers_sync.py',
    'scripts/mc_writers_targets.py',
})
WINDOWS_FORBIDDEN_CHARS = frozenset('<>:"/\\|?*')
WINDOWS_DEVICE_NAMES = frozenset({"CON", "PRN", "AUX", "NUL"}) | frozenset(
    kind + number for kind in ("COM", "LPT") for number in "123456789¹²³"
)
REQUIRED_ROOT_FILES = frozenset({
    "LICENSE",
    "SKILL.md",
    "scripts/migrate_context.py",
    *SIBLING_SCRIPT_REL_PATHS,
    "references/products.md",
    "references/instructions.md",
    "references/mcp.md",
    "references/other-context.md",
    "references/device-transfer.md",
})


def _is_admitted_relpath(rel: str) -> bool:
    if rel in REQUIRED_ROOT_FILES or rel in SIBLING_SCRIPT_REL_PATHS:
        return True
    parts = Path(rel).parts
    return len(parts) >= 2 and parts[0] in ("references", "assets") and rel.endswith(".md")


def _verify_portable_paths(relative_paths: list[str]) -> None:
    """Reject spelling aliases and nonportable suffixes, including in directories."""
    seen: dict[tuple[str, ...], tuple[str, ...]] = {}
    for relative in relative_paths:
        parts = PurePosixPath(relative).parts
        if any(char in WINDOWS_FORBIDDEN_CHARS or ord(char) < 32
               for part in parts for char in part):
            raise ValueError(f"nonportable package path (forbidden Windows character): {relative!r}")
        if any(part.endswith((".", " ")) for part in parts):
            raise ValueError(f"nonportable package path (trailing dot or space): {relative!r}")
        if any(part.partition(".")[0].rstrip(" ").upper() in WINDOWS_DEVICE_NAMES for part in parts):
            raise ValueError(f"nonportable package path (reserved Windows device name): {relative!r}")
        portable = tuple(
            unicodedata.normalize("NFC", unicodedata.normalize("NFC", part).casefold())
            for part in parts
        )
        for length in range(1, len(parts) + 1):
            original = parts[:length]
            previous = seen.setdefault(portable[:length], original)
            if previous != original:
                raise ValueError(
                    "portable package path collision: "
                    f"{'/'.join(previous)!r} and {'/'.join(original)!r}"
                )


def _iter_package_files(directory: Path, skill: Path) -> Iterator[Path]:
    # Unlike rglob, iterdir propagates scan errors instead of silently omitting
    # unreadable subtrees. Use lstat so unreadable/non-regular entries also fail.
    for path in sorted(directory.iterdir(), key=lambda entry: entry.name):
        mode = path.lstat().st_mode
        if stat.S_ISLNK(mode):
            raise ValueError(f"symlink is not allowed: {path}")
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            raise ValueError(
                f"bytecode cache is not allowed in Skill package: {path} "
                "(remove __pycache__ and run Python with -B)"
            )
        if stat.S_ISDIR(mode):
            yield from _iter_package_files(path, skill)
            continue
        if not stat.S_ISREG(mode):
            raise ValueError(f"non-regular package entry: {path}")
        rel = path.relative_to(skill).as_posix()
        if not _is_admitted_relpath(rel):
            raise ValueError(f"unexpected package file: {rel}")
        yield path


def package_files(skill: Path = SKILL) -> list[Path]:
    if skill.is_symlink() or not skill.is_dir():
        raise ValueError("Skill root must be an ordinary directory")
    files = list(_iter_package_files(skill, skill))
    relative_paths = [path.relative_to(skill).as_posix() for path in files]
    missing = REQUIRED_ROOT_FILES - set(relative_paths)
    if missing:
        raise ValueError(f"missing required package files: {sorted(missing)}")
    _verify_portable_paths(relative_paths)
    return files


def _source_stamp(st: os.stat_result) -> tuple[int, int, int, int, int]:
    # Ignore atime, which may change just because we read an input.
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def _opened_source_stamp(path: Path, fd: int) -> tuple[int, int, int, int, int]:
    # On Windows, os.fstat(fd) uses CRT _fstat64 (st_ino=0, drive-index st_dev,
    # 1-second timestamps) while path.stat() uses Win32 metadata. Combine
    # path.stat() with the open descriptor's st_size on Windows; on POSIX
    # os.fstat(fd) and path.stat() share identical kernel metadata.
    opened = os.fstat(fd)
    if os.name != "nt":
        return _source_stamp(opened)
    current = path.stat()
    return current.st_dev, current.st_ino, opened.st_size, current.st_mtime_ns, current.st_ctime_ns


def build(output: Path, skill: Path = SKILL) -> str:
    files = package_files(skill)
    stamps = {path: _source_stamp(path.stat()) for path in files}
    output = output.absolute()
    if output == skill.resolve() or skill.resolve() in output.resolve().parents:
        raise ValueError("Output must be outside the Skill source")
    if output.exists() or output.is_symlink():
        raise ValueError("Refusing to replace an existing output; choose a new path")
    if not output.parent.is_dir():
        raise ValueError("Output parent must already exist")
    with TemporaryDirectory(dir=output.parent) as directory:
        candidate = Path(directory) / "package.zip"
        with zipfile.ZipFile(candidate, "w") as archive:
            for path in files:
                rel = path.relative_to(skill).as_posix()
                info = zipfile.ZipInfo("agent-skills-setup/" + rel, (2026, 11, 7, 0, 0, 0))
                info.create_system = 3  # ZIP Unix host identifies the POSIX modes below.
                info.compress_type = zipfile.ZIP_DEFLATED
                mode = 0o100755 if rel in EXECUTABLE_REL_PATHS else 0o100644
                info.external_attr = mode << 16
                with path.open("rb") as source:
                    current_stamp = _opened_source_stamp(path, source.fileno())
                    if current_stamp != stamps[path]:
                        raise ValueError(f"Skill source changed while packaging: {rel!r}; retry")
                    info.file_size = current_stamp[2]
                    with archive.open(info, "w") as entry:
                        shutil.copyfileobj(source, entry)
        with candidate.open("rb") as stream:
            hasher = hashlib.sha256()
            for chunk in iter(lambda: stream.read(65536), b""):
                hasher.update(chunk)
            digest = hasher.hexdigest()
        if package_files(skill) != files or any(_source_stamp(path.stat()) != stamps[path] for path in files):
            raise ValueError("Skill source changed while packaging; retry")
        os.link(candidate, output)
    return digest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        digest = build(args.output)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    print(f"{digest}  {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
