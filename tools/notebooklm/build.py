from __future__ import annotations

import argparse
from pathlib import Path

from .models import BuildError


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="nexus-notebooklm")
    subparsers = parser.add_subparsers(dest="command", required=True)

    build_parser = subparsers.add_parser("build")
    build_parser.add_argument("--output", type=Path)
    build_parser.add_argument("--skip-project-checks", action="store_true")

    review_parser = subparsers.add_parser("review")
    review_parser.add_argument("--chapter", action="append")
    review_parser.add_argument("--all", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    raise BuildError(f"Comando ainda não conectado: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
