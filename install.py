"""Copy only the reviewed Skill payload to an explicit host location. No downloads."""

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

NAME = "astra-delegate"
BASE = Path(__file__).resolve().parent
PAYLOAD = BASE / "skills" / NAME
HOST = {"codex": ".agents", "claude": ".claude"}
FILES = (
    "SKILL.md",
    "agents/openai.yaml",
    "references/learning.md",
    "references/commands.md",
    "references/evaluation.md",
    "references/practice.md",
    "scripts/astra.py",
    "scripts/kit/__init__.py",
    "scripts/kit/fields.py",
    "scripts/kit/memory.py",
    "scripts/kit/resolve.py",
    "scripts/kit/evaluate.py",
    "scripts/kit/vault.py",
)


def valid_source(path):
    return path.resolve() == path and path.is_file() and path.stat().st_nlink == 1


def destination(host, root):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Select an existing, non-linked project directory.")
    base = root.resolve()
    dest = base / HOST[host] / "skills" / NAME
    if dest.resolve() != dest:
        raise ValueError("Refusing a linked destination.")
    return dest


def same(dest):
    if not dest.is_dir() or dest.is_symlink():
        return False
    for part in FILES:
        target = dest / part
        if not valid_source(target) or target.read_bytes() != (PAYLOAD / part).read_bytes():
            return False
    return not any(
        p.is_symlink() or (not p.is_dir() and p.relative_to(dest).as_posix() not in FILES)
        for p in dest.rglob("*")
    )


def install(host, root, dry):
    if not all(valid_source(PAYLOAD / f) for f in FILES):
        raise ValueError("The distributed skill is incomplete or includes links.")
    dest = destination(host, root)
    if os.path.lexists(dest):
        if same(dest):
            return "already installed"
        raise ValueError("Destination differs. Back it up and move it aside before updating.")
    if dry:
        return "ready"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=dest.parent) as job:
        tmp = Path(job) / NAME
        for part in FILES:
            out = tmp / part
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(PAYLOAD / part, out)
        if not same(tmp) or os.path.lexists(dest):
            raise ValueError("Destination changed or copy verification failed.")
        tmp.rename(dest)
    if not same(dest):
        raise ValueError("Please inspect the installed files.")
    return "installed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=HOST)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--project", type=Path, metavar="EXISTING_DIR")
    mode.add_argument("--user", action="store_true", help="Install for the current user")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        if sys.version_info < (3, 9):  # noqa: UP036 - give older interpreters a useful error
            raise ValueError("Python 3.9+ is required.")
        status = install(args.host, Path.home() if args.user else args.project, args.dry_run)
        print(json.dumps({"host": args.host, "result": status, "files": len(FILES)}))
        return 0
    except ValueError as exc:
        print(exc, file=sys.stderr)
    except (OSError, RuntimeError):
        print("Cannot install. Check local permissions, disk space and links.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
