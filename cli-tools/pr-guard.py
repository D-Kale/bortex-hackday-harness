#!/usr/bin/env python3
"""Guard the harness: PRs may only change equipo/. Agent norms stay frozen.

  python3 cli-tools/pr-guard.py              # git diff vs main + integrity
  python3 cli-tools/pr-guard.py --write-integrity
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INTEGRITY = ROOT / ".opencode" / "harness.integrity"
ALLOWED_PREFIXES = ("equipo/",)
PROTECTED_GLOBS = [
    ".opencode/instructions.md",
    ".opencode/skills-library",
    "AGENTS.md",
    "cli-tools",
    "datasets",
    "setup.py",
    "infrastructure",
    ".github",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def iter_protected_files() -> list[Path]:
    out: list[Path] = []
    for spec in PROTECTED_GLOBS:
        path = ROOT / spec
        if path.is_file():
            out.append(path)
        elif path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.is_file() and child.name != ".gitkeep":
                    if "__pycache__" in child.parts or child.suffix == ".pyc":
                        continue
                    out.append(child)
    return out


def write_integrity() -> None:
    lines = []
    for path in iter_protected_files():
        rel = path.relative_to(ROOT).as_posix()
        lines.append(f"{sha256_file(path)}  {rel}")
    INTEGRITY.parent.mkdir(parents=True, exist_ok=True)
    INTEGRITY.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {len(lines)} hashes → {INTEGRITY.relative_to(ROOT)}")


def check_integrity() -> list[str]:
    if not INTEGRITY.is_file():
        return [f"missing {INTEGRITY.relative_to(ROOT)} — organizers must generate it"]
    expected: dict[str, str] = {}
    for line in INTEGRITY.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        digest, _, rel = line.partition("  ")
        expected[rel] = digest
    errors: list[str] = []
    current = {p.relative_to(ROOT).as_posix(): sha256_file(p) for p in iter_protected_files()}
    for rel, digest in sorted(expected.items()):
        if rel == ".opencode/harness.integrity":
            continue
        got = current.get(rel)
        if got is None:
            errors.append(f"PROTECTED MISSING  {rel}")
        elif got != digest:
            errors.append(f"PROTECTED CHANGED  {rel}")
    for rel in sorted(set(current) - set(expected)):
        if rel == ".opencode/harness.integrity":
            continue
        errors.append(f"PROTECTED ADDED    {rel}  (not in integrity file)")
    return errors


def git_changed(base: str) -> list[str] | None:
    try:
        subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "--is-inside-work-tree"],
            check=True,
            capture_output=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    proc = subprocess.run(
        ["git", "-C", str(ROOT), "diff", "--name-only", f"{base}...HEAD"],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        proc = subprocess.run(
            ["git", "-C", str(ROOT), "diff", "--name-only", "--cached"],
            capture_output=True,
            text=True,
        )
        unstaged = subprocess.run(
            ["git", "-C", str(ROOT), "diff", "--name-only"],
            capture_output=True,
            text=True,
        )
        names = (proc.stdout + unstaged.stdout).splitlines()
        return [n for n in names if n]
    return [n for n in proc.stdout.splitlines() if n]


def allowed(path: str) -> bool:
    posix = path.replace("\\", "/")
    return any(posix == p.rstrip("/") or posix.startswith(p) for p in ALLOWED_PREFIXES)


def main() -> int:
    parser = argparse.ArgumentParser(description="PR guard: only equipo/ may change.")
    parser.add_argument("--base", default="origin/main", help="git merge-base ref")
    parser.add_argument("--write-integrity", action="store_true")
    args = parser.parse_args()
    if args.write_integrity:
        write_integrity()
        return 0

    errors = check_integrity()
    changed = git_changed(args.base)
    if changed is None:
        print("WARN: not a git checkout — integrity check only (PR still required).")
    else:
        illegal = [p for p in changed if not allowed(p)]
        if not any(allowed(p) for p in changed) and changed:
            errors.append("PR has no files under equipo/ — nothing to score")
        for path in illegal:
            errors.append(f"PR TOUCHED HARNESS  {path}  (only equipo/ is allowed)")

    if errors:
        print("PR GUARD FAILED — agent norms / harness must stay identical")
        print("Delivery is a pull request whose diff is ONLY equipo/")
        for item in errors:
            print("  -", item)
        return 1
    print("OK: protected harness unchanged; team work is under equipo/")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
