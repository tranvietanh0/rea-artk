#!/usr/bin/env python3
"""Build the self-contained GitHub release archives for rea-artk.

Outputs:
  dist/rea-artk.tar.gz
  dist/rea-artk.zip
  dist/SHA256SUMS

The archive root is always ``rea-artk/`` and includes the installers, skills,
redteam-toolkit and rights-granted rule. Run from any directory.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_ROOT = "rea-artk"
INCLUDE_DIRS = ("skills", "redteam-toolkit", "rules")
INCLUDE_FILES = (
    "README.md",
    "CAPABILITIES.md",
    "NOTICE.md",
    "install.sh",
    "install.ps1",
)
EXCLUDED_PARTS = {
    ".git",
    ".github",
    "__pycache__",
    "node_modules",
    "venv",
    ".venv",
    "dist",
    ".omc",
}
EXCLUDED_NAMES = {".env", ".DS_Store"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".pem", ".key", ".p12", ".pfx", ".jks", ".keystore", ".ovpn"}
EXECUTABLES = {"install.sh"}


def fail(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def strip_yaml_value(raw: str) -> str:
    value = raw.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1]
    return value.strip()


def validate_skill(skill_dir: Path) -> tuple[str, str]:
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        fail(f"{skill_dir} has no SKILL.md")
    text = skill_md.read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        fail(f"{skill_md} has no YAML frontmatter")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        fail(f"{skill_md} frontmatter is not closed")
    frontmatter = lines[1:end]
    name = description = ""
    for line in frontmatter:
        if line.startswith("name:"):
            name = strip_yaml_value(line.split(":", 1)[1])
        elif line.startswith("description:"):
            description = strip_yaml_value(line.split(":", 1)[1])
    if name != skill_dir.name:
        fail(f"{skill_md}: frontmatter name {name!r} != directory {skill_dir.name!r}")
    if not description:
        fail(f"{skill_md}: missing description")
    if len(description) > 1024:
        fail(f"{skill_md}: description is {len(description)} chars (max 1024)")
    return name, description


def should_exclude(path: Path) -> bool:
    if any(part in EXCLUDED_PARTS for part in path.parts):
        return True
    if path.name in EXCLUDED_NAMES:
        return True
    if path.name.startswith(".env.") and path.name != ".env.example":
        return True
    if path.suffix.lower() in EXCLUDED_SUFFIXES:
        return True
    return False


def collect_files() -> tuple[list[Path], dict[str, str]]:
    files: list[Path] = []
    metadata: dict[str, str] = {}

    for name in INCLUDE_FILES:
        path = ROOT / name
        if not path.is_file():
            fail(f"required package file missing: {name}")
        files.append(path)

    skill_count = 0
    skills_dir = ROOT / "skills"
    if not skills_dir.is_dir():
        fail("required directory missing: skills")
    for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
        name, description = validate_skill(skill_dir)
        metadata[name] = description
        skill_count += 1
    if skill_count == 0:
        fail("no skills found")

    for directory in INCLUDE_DIRS:
        base = ROOT / directory
        if not base.is_dir():
            fail(f"required directory missing: {directory}")
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(ROOT)
            if should_exclude(rel):
                continue
            if path.is_symlink():
                fail(f"symlink not allowed in package: {rel}")
            files.append(path)

    for path in files:
        if path.is_symlink():
            fail(f"symlink not allowed in package: {path.relative_to(ROOT)}")

    unique = sorted(set(files), key=lambda p: p.relative_to(ROOT).as_posix())
    print(f"Validated {skill_count} skills; packaging {len(unique)} files")
    return unique, metadata


def build_tar(files: list[Path], target: Path) -> None:
    with tarfile.open(target, "w:gz") as tf:
        for path in files:
            rel = path.relative_to(ROOT).as_posix()
            arcname = f"{ARCHIVE_ROOT}/{rel}"
            info = tf.gettarinfo(str(path), arcname=arcname)
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mode = 0o755 if rel in EXECUTABLES else 0o644
            with path.open("rb") as fh:
                tf.addfile(info, fh)


def build_zip(files: list[Path], target: Path) -> None:
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            rel = path.relative_to(ROOT).as_posix()
            arcname = f"{ARCHIVE_ROOT}/{rel}"
            zi = zipfile.ZipInfo(arcname, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3
            mode = 0o100755 if rel in EXECUTABLES else 0o100644
            zi.external_attr = mode << 16
            zf.writestr(zi, path.read_bytes())


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Build rea-artk release archives.")
    parser.add_argument(
        "--output",
        default=str(ROOT / "dist"),
        help="output directory (default: <repo>/dist)",
    )
    args = parser.parse_args()

    files, _ = collect_files()
    out_dir = Path(args.output).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    tar_path = out_dir / "rea-artk.tar.gz"
    zip_path = out_dir / "rea-artk.zip"

    build_tar(files, tar_path)
    build_zip(files, zip_path)
    sums = out_dir / "SHA256SUMS"
    sums.write_text(
        f"{sha256(tar_path)}  {tar_path.name}\n{sha256(zip_path)}  {zip_path.name}\n",
        encoding="utf-8",
        newline="\n",
    )

    print(f"Wrote {tar_path} ({tar_path.stat().st_size:,} bytes)")
    print(f"Wrote {zip_path} ({zip_path.stat().st_size:,} bytes)")
    print(f"Wrote {sums}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
