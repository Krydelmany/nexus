from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import load_pack_config
from .freshness import check_freshness, write_review_state
from .git_inventory import collect_snapshot
from .models import BuildError


_TOOL_ROOT = Path(__file__).resolve().parent
_REPO_ROOT = _TOOL_ROOT.parents[1]
_PACK_PATH = _TOOL_ROOT / "pack.json"
_REVIEWS_PATH = _TOOL_ROOT / "chapter_reviews.json"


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


def _load_reviews(path: Path) -> dict[str, object]:
    try:
        document = json.loads(path.read_text(encoding="utf-8", errors="strict"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BuildError(f"Estado de revisão inválido: {path.name}") from exc
    if not isinstance(document, dict):
        raise BuildError(f"Estado de revisão inválido: {path.name}")
    return document


def _run_review(args: argparse.Namespace) -> int:
    if args.all and args.chapter:
        raise BuildError("Use somente --chapter ou --all")
    if not args.all and not args.chapter:
        raise BuildError("review exige --chapter ou --all explícito")

    config = load_pack_config(_PACK_PATH)
    known_ids = tuple(spec.chapter_id for spec in config.chapters)
    requested = known_ids if args.all else tuple(dict.fromkeys(args.chapter))
    unknown = tuple(chapter_id for chapter_id in requested if chapter_id not in known_ids)
    if unknown:
        raise BuildError(f"Capítulo desconhecido: {unknown[0]}")

    snapshot = collect_snapshot(_REPO_ROOT, config)
    reviews = _load_reviews(_REVIEWS_PATH)
    results = check_freshness(_REPO_ROOT, config.chapters, reviews, snapshot)
    by_id = {result.chapter_id: result for result in results}
    for chapter_id in requested:
        result = by_id[chapter_id]
        print(f"Capítulo {chapter_id}: {result.state.value}")
        if result.changed_dependencies:
            for dependency in result.changed_dependencies:
                print(f"  - {dependency}")
        else:
            print("  - sem dependências alteradas")
    write_review_state(_REVIEWS_PATH, results, requested)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command == "review":
        return _run_review(args)
    # A conexão do pipeline completo pertence às próximas tasks. Em particular,
    # build jamais escreve chapter_reviews.json: revisão é sempre comando explícito.
    raise BuildError(f"Comando ainda não conectado: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
