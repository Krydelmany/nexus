"""Grava as skins de referência (reference_skins/*.html) na biblioteca de skins.

Cada arquivo começa com um comentário de metadados:

    <!-- nexus-skin
    name: Vinil
    widget_type: media_player
    description: Disco de vinil que gira enquanto a música toca.
    -->

Rodar de novo atualiza o HTML das skins que já existem (mesmo nome e tipo) em vez
de duplicá-las, e tira da biblioteca as skins de referência aposentadas (só as
cópias intactas; uma skin do usuário com o mesmo nome fica). Não chama nenhum LLM.

    cd services/nexus-core && python scripts/seed_skins.py
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import skins_store  # noqa: E402

REFERENCE_DIR = ROOT / "reference_skins"
SUPPORTED_TYPES = {"media_player", "system_monitor", "button_grid"}
_HEADER_RE = re.compile(r"\A\s*<!--\s*nexus-skin\s*\n(.*?)-->\s*", re.DOTALL)

# Skins de referência que saíram (visual genérico, fora do painel). Uma cópia é
# reconhecida pelo HTML original (sha256, fim de linha normalizado) ou pela
# descrição original — o que bater primeiro.
RETIRED: list[dict] = [
    {"name": "Aurora", "widget_type": "media_player",
     "sha256": "734938aada4fd2922cd488aa93a8378251f288a1d24ce63be4cc7414a568e1e0",
     "description": "Fundo de aurora em movimento que se tinge com a capa do álbum, com equalizador animado."},
    {"name": "Neon", "widget_type": "button_grid",
     "sha256": "c6c0d3b8ca47019ff880e35dade202e3a0c801deb6837e19035926b15f309ebd",
     "description": "Botões escuros com contorno de neon, uma cor por botão e brilho ao tocar."},
    {"name": "Vidro", "widget_type": "button_grid",
     "sha256": "4303b1a76015f153728abed4d3287aa9a3ba6387d73b64b5bad42b4586168bfa",
     "description": "Botões de vidro fosco sobre um fundo de cores suaves em movimento."},
    {"name": "Radar", "widget_type": "system_monitor",
     "sha256": "d0c42cf8a2fc9383b8543d4ef8a5cec75c0fe5ccf668b5e18b4d13086dcbd266",
     "description": "Dois anéis de progresso para CPU e memória, com histórico em gráfico e consumo de rede e disco."},
]


def html_sha256(html: str) -> str:
    normalized = html.replace("\r\n", "\n").strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _is_retired_copy(entry: dict) -> bool:
    for retired in RETIRED:
        if entry.get("name") != retired["name"] or entry.get("widget_type") != retired["widget_type"]:
            continue
        if entry.get("description") == retired["description"]:
            return True
        full = skins_store.get_skin(entry["id"]) or {}
        if html_sha256(full.get("html") or "") == retired["sha256"]:
            return True
    return False


def retire() -> list[str]:
    """Apaga da biblioteca as cópias intactas das skins aposentadas. Retorna os nomes."""
    removed: list[str] = []
    for entry in skins_store.list_skins():
        if _is_retired_copy(entry) and skins_store.delete_skin(entry["id"]):
            removed.append(entry["name"])
    return removed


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
    for name in retire():
        print(f"  {name:<10} aposentada: removida da biblioteca")
    print(f"{len(results)} skins na biblioteca.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
