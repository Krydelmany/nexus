"""Grava as skins de referência (reference_skins/*.html) na biblioteca de skins.

Cada arquivo começa com um comentário de metadados:

    <!-- nexus-skin
    name: Vinil
    widget_type: media_player
    description: Disco de vinil que gira enquanto a música toca.
    -->

Rodar de novo atualiza o HTML das skins que já existem (mesmo nome e tipo) em vez
de duplicá-las. Não chama nenhum LLM.

    cd services/nexus-core && python scripts/seed_skins.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import skins_store  # noqa: E402

REFERENCE_DIR = ROOT / "reference_skins"
SUPPORTED_TYPES = {"media_player", "system_monitor", "button_grid"}
_HEADER_RE = re.compile(r"\A\s*<!--\s*nexus-skin\s*\n(.*?)-->\s*", re.DOTALL)


def parse_skin_file(text: str) -> dict:
    """Separa os metadados do HTML. Levanta ValueError se faltar algo obrigatório."""
    match = _HEADER_RE.match(text)
    if not match:
        raise ValueError("comentário '<!-- nexus-skin ... -->' ausente no início do arquivo")
    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip()
    for required in ("name", "widget_type"):
        if not meta.get(required):
            raise ValueError(f"metadado '{required}' ausente")
    if meta["widget_type"] not in SUPPORTED_TYPES:
        raise ValueError(f"widget_type '{meta['widget_type']}' não suporta skin")
    html = text[match.end():].strip()
    if not html:
        raise ValueError("HTML vazio")
    return {
        "name": meta["name"],
        "widget_type": meta["widget_type"],
        "description": meta.get("description") or None,
        "html": html,
    }


def seed(directory: Path = REFERENCE_DIR) -> list[tuple[str, str, str]]:
    """Grava todas as skins do diretório. Retorna (arquivo, nome, resultado)."""
    results: list[tuple[str, str, str]] = []
    for path in sorted(directory.glob("*.html")):
        skin = parse_skin_file(path.read_text(encoding="utf-8"))
        _, outcome = skins_store.upsert_skin(
            skin["name"], skin["widget_type"], skin["html"], skin["description"],
        )
        results.append((path.name, skin["name"], outcome))
    return results


def main() -> int:
    try:
        results = seed()
    except ValueError as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1
    labels = {"created": "criada", "updated": "atualizada", "unchanged": "sem mudanças"}
    for filename, name, outcome in results:
        print(f"  {name:<10} ({filename}): {labels[outcome]}")
    print(f"{len(results)} skins na biblioteca.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
