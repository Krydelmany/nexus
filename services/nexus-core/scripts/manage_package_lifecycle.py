#!/usr/bin/env python3
"""Local C2 package storage only: no installation, approval or execution."""

import argparse
from pathlib import Path
import sys

CORE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE_ROOT))

from package_lifecycle import PackageRepository
from package_lifecycle.repository import DEFAULT_ROOT


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    commands.add_parser("reconcile")
    for name in ("stage", "get", "verify", "retire", "history"):
        command = commands.add_parser(name)
        command.add_argument("--package-id", required=True)
        command.add_argument("--version", required=True)
        if name == "stage":
            command.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    repository = PackageRepository(args.root)
    result = repository.open()
    if result.status == "ok":
        if args.command == "stage":
            result = repository.stage(args.source, package_id=args.package_id, package_version=args.version)
        elif args.command == "list":
            result = repository.list()
        elif args.command != "reconcile":
            result = getattr(repository, args.command)(args.package_id, args.version)
    print(result.model_dump_json(indent=2))
    return 0 if result.status == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
