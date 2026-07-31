from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path, PurePath, PurePosixPath
from typing import Iterable

from .config import glob_matches
from .git_inventory import _validated_worktree_path, render_tree
from .models import (
    BuildError,
    CheckResult,
    DossierSpec,
    ExclusionRecord,
    FileRecord,
    GeneratedSource,
    GitSnapshot,
    PackConfig,
)


_TOKEN_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
_WORD_RE = re.compile(r"\S+")
_FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,})(.*)$")
_H2_RE = re.compile(r"^ {0,3}##[ \t]+\S")
_MARKDOWN_STRUCTURE_RE = re.compile(
    r"(?m)^ {0,3}(?:#{1,6}[ \t]+\S|`{3,})"
)
_PLAIN_FILE_BOUNDARY_RE = re.compile(r"(?m)^={80}\r?\n(?=ARQUIVO: )")
_PART_RE_TEMPLATE = r"^{stem}_PARTE_(\d{{2,}}){suffix}$"
_META_PREFIXES = {"00", "01", "02", "03"}
_HARD_MAX_SOURCES = 45
_HARD_MAX_WORDS = 450_000
_HARD_MAX_BYTES = 180 * 1024 * 1024
_LANGUAGES = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".css": "css",
    ".html": "html",
    ".json": "json",
    ".ps1": "powershell",
    ".sh": "bash",
    ".txt": "text",
}
_EXTERNAL_BOUNDARIES = (
    "Gemini real",
    "Raspberry Pi",
    "SMTC",
    "webhooks/apps",
    "dispositivo físico de toque",
)
_DROP = object()


@dataclass(frozen=True)
class _PathSanitizer:
    exact_paths: tuple[str, ...]
    patterns: tuple[str, ...]

    @classmethod
    def from_exclusions(
        cls, exclusions: tuple[ExclusionRecord, ...]
    ) -> _PathSanitizer:
        return cls(
            exact_paths=tuple(
                sorted(
                    {item.path.replace("\\", "/") for item in exclusions},
                    key=lambda item: (item.casefold(), item),
                )
            ),
            patterns=tuple(
                sorted(
                    {item.pattern.replace("\\", "/") for item in exclusions},
                    key=lambda item: (item.casefold(), item),
                )
            ),
        )

    def excludes_text(self, value: str) -> bool:
        normalized = value.replace("\\", "/")
        candidates = tuple(
            candidate.rstrip(":,.!?")
            for candidate in re.findall(
                r"[^\s`'\"<>\[\]{}(),;|:]+", normalized
            )
            if candidate.rstrip(":,.!?")
        )
        if any(candidate in self.exact_paths for candidate in candidates):
            return True
        return any(
            glob_matches(candidate, pattern)
            for candidate in candidates
            for pattern in self.patterns
        )

    def sanitize(self, value: object) -> object:
        if isinstance(value, str):
            return _DROP if self.excludes_text(value) else value
        if isinstance(value, PurePath):
            return _DROP if self.excludes_text(value.as_posix()) else value
        if isinstance(value, dict):
            sanitized: dict[object, object] = {}
            for key, item in value.items():
                safe_key = self.sanitize(key)
                safe_item = self.sanitize(item)
                if safe_key is _DROP or safe_item is _DROP:
                    continue
                sanitized[safe_key] = safe_item
            return sanitized
        if isinstance(value, tuple):
            return tuple(
                safe
                for item in value
                if (safe := self.sanitize(item)) is not _DROP
            )
        if isinstance(value, list):
            return [
                safe
                for item in value
                if (safe := self.sanitize(item)) is not _DROP
            ]
        if isinstance(value, (set, frozenset)):
            return tuple(
                sorted(
                    (
                        safe
                        for item in value
                        if (safe := self.sanitize(item)) is not _DROP
                    ),
                    key=lambda item: (str(item).casefold(), str(item)),
                )
            )
        return value


def _metrics(content: str, *, source_name: str) -> tuple[int, int]:
    try:
        encoded = content.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise BuildError(f"Conteúdo não é UTF-8 válido: {source_name}") from exc
    return len(_WORD_RE.findall(content)), len(encoded)


def _generated(
    name: str, content: str, *, source_ids: tuple[str, ...]
) -> GeneratedSource:
    word_count, size_bytes = _metrics(content, source_name=name)
    return GeneratedSource(
        name=name,
        content=content,
        word_count=word_count,
        size_bytes=size_bytes,
        source_ids=source_ids,
    )


def render_chapter(template: Path, context: dict[str, str]) -> str:
    try:
        content = template.read_text(encoding="utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise BuildError(f"Template não é UTF-8 válido: {template.name}") from exc
    except OSError as exc:
        raise BuildError(f"Falha ao ler template: {template}") from exc

    def replace(match: re.Match[str]) -> str:
        token = match.group(1)
        if token not in context:
            return match.group(0)
        value = context[token]
        if not isinstance(value, str):
            raise BuildError(f"Valor de token deve ser texto: {token}")
        return value

    rendered = _TOKEN_RE.sub(replace, content)
    unresolved = sorted(set(_TOKEN_RE.findall(rendered)))
    if unresolved:
        raise BuildError(f"Token não resolvido: {', '.join(unresolved)}")
    return rendered


def _language_for(record: FileRecord) -> str:
    normalized = record.path.replace("\\", "/")
    if normalized.endswith(".json.example"):
        return "json"
    return _LANGUAGES.get(PurePosixPath(normalized).suffix, record.language or "text")


def _decode_record(record: FileRecord, root: Path) -> str:
    path, exists = _validated_worktree_path(root, record.path)
    if not exists:
        raise BuildError(f"Arquivo inexistente no snapshot: {record.path}")
    try:
        return path.read_bytes().decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise BuildError(f"Arquivo não é UTF-8 válido: {record.path}") from exc
    except OSError as exc:
        raise BuildError(f"Falha ao ler arquivo classificado: {record.path}") from exc


def _numbered_plain_text(content: str) -> str:
    """Expose every source line as searchable text without Markdown code fences."""
    source_lines = content.splitlines()
    if not source_lines:
        return "CONTEUDO VAZIO\n"
    width = max(6, len(str(len(source_lines))))
    return "".join(
        f"L{index:0{width}d} | {line}\n"
        for index, line in enumerate(source_lines, start=1)
    )


def _stem_and_suffix(name: str) -> tuple[str, str]:
    suffix = Path(name).suffix
    if suffix not in {".md", ".txt"}:
        raise BuildError(f"Extensão de fonte não suportada: {name}")
    return name[: -len(suffix)], suffix


def render_dossier(
    spec: DossierSpec, records: tuple[FileRecord, ...], root: Path
) -> GeneratedSource:
    assigned = tuple(
        sorted(
            (record for record in records if record.dossier == spec.output),
            key=lambda record: (record.path.casefold(), record.path),
        )
    )
    if not spec.output.endswith(".txt"):
        raise BuildError(f"Dossiê de código deve usar .txt: {spec.output}")
    lines = [
        f"DOSSIE DE CODIGO: {spec.subsystem}\n",
        f"FONTE LOGICA: {spec.output}\n",
        f"ARQUIVOS CLASSIFICADOS: {len(assigned)}\n",
        "FORMATO: texto simples com linhas numeradas; sem cercas Markdown geradas\n",
        "\n",
    ]
    for record in assigned:
        content = _decode_record(record, root)
        lines.extend(
            (
                "=" * 80 + "\n",
                f"ARQUIVO: {record.path}\n",
                f"SHA-256: {record.sha256}\n",
                f"BYTES: {record.size_bytes}\n",
                f"LINGUAGEM: {_language_for(record)}\n",
                f"SUBSISTEMA: {record.subsystem}\n",
                "SNAPSHOT: worktree atual\n",
                "INICIO DO CONTEUDO\n",
                _numbered_plain_text(content),
                "FIM DO CONTEUDO\n",
                f"FIM DO ARQUIVO: {record.path}\n",
                "=" * 80 + "\n",
                "\n",
            )
        )
    return _generated(spec.output, "".join(lines), source_ids=(spec.output,))


def _fence_close(line: str, opening_length: int) -> bool:
    match = re.match(r"^ {0,3}(`+)[ \t]*$", line)
    return match is not None and len(match.group(1)) >= opening_length


def _top_level_section_offsets(content: str) -> tuple[int, ...]:
    offsets: list[int] = []
    offset = 0
    opening_length: int | None = None
    for complete_line in content.splitlines(keepends=True):
        line = complete_line.rstrip("\r\n")
        if opening_length is not None:
            if _fence_close(line, opening_length):
                opening_length = None
        else:
            fence = _FENCE_OPEN_RE.match(line)
            if fence is not None:
                opening_length = len(fence.group(1))
            elif _H2_RE.match(line):
                offsets.append(offset)
        offset += len(complete_line)
    if opening_length is not None:
        raise BuildError("Fence Markdown não fechado; divisão segura impossível")
    return tuple(offsets)


def _section_units(content: str) -> tuple[str, ...]:
    starts = _top_level_section_offsets(content)
    if not starts:
        if _MARKDOWN_STRUCTURE_RE.search(content):
            return (content,)
        matches = tuple(_WORD_RE.finditer(content))
        if not matches:
            return (content,)
        units: list[str] = []
        start = 0
        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) else len(content)
            units.append(content[start:end])
            start = end
        return tuple(units)

    boundaries = ([0] if starts[0] != 0 else []) + list(starts) + [len(content)]
    return tuple(
        content[boundaries[index] : boundaries[index + 1]]
        for index in range(len(boundaries) - 1)
        if boundaries[index] != boundaries[index + 1]
    )


def _plain_dossier_units(content: str) -> tuple[str, ...]:
    """Keep each rendered source file atomic when a TXT dossier is split."""
    starts = tuple(match.start() for match in _PLAIN_FILE_BOUNDARY_RE.finditer(content))
    if not starts:
        return _section_units(content)
    boundaries = [0, *starts[1:], len(content)]
    return tuple(
        content[boundaries[index] : boundaries[index + 1]]
        for index in range(len(boundaries) - 1)
        if boundaries[index] != boundaries[index + 1]
    )


def _within_limits(content: str, max_words: int, max_bytes: int, name: str) -> bool:
    word_count, size_bytes = _metrics(content, source_name=name)
    return word_count <= max_words and size_bytes <= max_bytes


def split_source(
    source: GeneratedSource, *, max_words: int, max_bytes: int
) -> tuple[GeneratedSource, ...]:
    if max_words <= 0 or max_bytes <= 0:
        raise BuildError("Limites de divisão devem ser positivos")
    _metrics(source.content, source_name=source.name)
    if _within_limits(source.content, max_words, max_bytes, source.name):
        return (
            _generated(
                source.name,
                source.content,
                source_ids=source.source_ids,
            ),
        )
    if source.name.partition("_")[0] in _META_PREFIXES:
        raise BuildError(
            f"Fonte de navegação {source.name} não pode ser dividida; excede o limite"
        )

    is_plain_dossier = bool(
        source.name.endswith(".txt")
        and _PLAIN_FILE_BOUNDARY_RE.search(source.content)
    )
    has_sections = bool(_MARKDOWN_STRUCTURE_RE.search(source.content))
    units = (
        _plain_dossier_units(source.content)
        if is_plain_dossier
        else _section_units(source.content)
    )
    chunks: list[str] = []
    current = ""
    for unit in units:
        if not _within_limits(unit, max_words, max_bytes, source.name):
            kind = "Arquivo" if is_plain_dossier else "Seção" if has_sections else "Trecho"
            raise BuildError(
                f"{kind} indivisível excede o limite em {source.name}"
            )
        candidate = current + unit
        if current and not _within_limits(
            candidate, max_words, max_bytes, source.name
        ):
            chunks.append(current)
            current = unit
        else:
            current = candidate
    if current:
        chunks.append(current)
    if len(chunks) < 2:
        raise BuildError(f"Fonte excede o limite e não possui divisão segura: {source.name}")

    stem, suffix = _stem_and_suffix(source.name)
    logical_ids = source.source_ids or (source.name,)
    return tuple(
        _generated(
            f"{stem}_PARTE_{index:02d}{suffix}",
            chunk,
            source_ids=logical_ids,
        )
        for index, chunk in enumerate(chunks, start=1)
    )


def _markdown_cell(value: object) -> str:
    return str(value).replace("\r", " ").replace("\n", " ").replace("|", r"\|")


def _fact_value(facts: dict[str, object], *names: str) -> object:
    for name in names:
        if name in facts:
            return facts[name]
    return ()


def _fact_lines(value: object) -> list[str]:
    if value is None or value == () or value == [] or value == {}:
        return ["- Não informado no snapshot estático.\n"]
    if isinstance(value, dict):
        return [
            f"- `{_markdown_cell(key)}`: {_markdown_cell(_stable_value(item))}\n"
            for key, item in sorted(
                value.items(), key=lambda pair: (str(pair[0]).casefold(), str(pair[0]))
            )
        ]
    if isinstance(value, (tuple, list, set, frozenset)):
        items: Iterable[object] = value
        if isinstance(value, (set, frozenset)):
            items = sorted(value, key=lambda item: (str(item).casefold(), str(item)))
        return [f"- {_markdown_cell(_stable_value(item))}\n" for item in items]
    return [f"- {_markdown_cell(_stable_value(value))}\n"]


def _stable_value(value: object) -> str:
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(", ", ": "))
    if isinstance(value, (tuple, list)):
        return " | ".join(_stable_value(item) for item in value)
    return str(value)


def _pack_config(facts: dict[str, object]) -> PackConfig | None:
    candidate = facts.get("config", facts.get("pack_config"))
    return candidate if isinstance(candidate, PackConfig) else None


def render_repository_map(
    snapshot: GitSnapshot,
    records: tuple[FileRecord, ...],
    exclusions: tuple[ExclusionRecord, ...],
    facts: dict[str, object],
) -> str:
    sanitizer = _PathSanitizer.from_exclusions(exclusions)
    safe_tracked = tuple(
        path
        for path in snapshot.tracked_files
        if not sanitizer.excludes_text(path)
    )
    config = _pack_config(facts)
    critical_files = sanitizer.sanitize(
        config.critical_files
        if config is not None
        else _fact_value(facts, "critical_files")
    )
    critical_flows = sanitizer.sanitize(
        config.critical_flows
        if config is not None
        else _fact_value(facts, "critical_flows")
    )
    worktree_state = "com alterações" if snapshot.dirty else "limpo"
    lines = [
        "# Árvore e mapa do repositório\n",
        "\n",
        "Este documento descreve evidência estática do snapshot. Ele **não é um grafo de chamadas dinâmico** e não prova execução em runtime.\n",
        "\n",
        "## Identidade do snapshot\n",
        "\n",
        f"- HEAD: `{snapshot.head}`\n",
        f"- Branch: `{snapshot.branch or '(detached HEAD)'}`\n",
        f"- Worktree: `{worktree_state}`\n",
        "\n",
        "## Árvore rastreada sanitizada\n",
        "\n",
        "A árvore abaixo omite integralmente caminhos excluídos ou proibidos.\n",
        "\n",
        "```text\n",
        render_tree(safe_tracked) or "(vazia)\n",
        "```\n",
        "\n",
        "## Alertas de arquivos relevantes não rastreados\n",
        "\n",
    ]
    safe_untracked = tuple(
        path
        for path in snapshot.untracked_relevant
        if not sanitizer.excludes_text(path)
    )
    if safe_untracked:
        lines.extend(
            f"- `{path}` — não rastreado\n"
            for path in sorted(
                safe_untracked, key=lambda item: (item.casefold(), item)
            )
        )
    else:
        lines.append("- Nenhum arquivo relevante não rastreado.\n")

    lines.extend(
        (
            "\n",
            "## Arquivos classificados\n",
            "\n",
            "| Arquivo | Linguagem | Subsistema | Dossiê | Estado Git | SHA-256 |\n",
            "|---|---|---|---|---|---|\n",
        )
    )
    safe_records = tuple(
        record
        for record in records
        if not sanitizer.excludes_text(record.path)
    )
    for record in sorted(
        safe_records, key=lambda item: (item.path.casefold(), item.path)
    ):
        state = "rastreado" if record.tracked else "não rastreado"
        lines.append(
            f"| `{_markdown_cell(record.path)}` | `{_markdown_cell(record.language)}` "
            f"| `{_markdown_cell(record.subsystem)}` | `{_markdown_cell(record.dossier)}` "
            f"| {state} | `{record.sha256}` |\n"
        )

    grouped_exclusions = Counter(
        (record.pattern, record.reason, record.tracked) for record in exclusions
    )
    lines.extend(
        (
            "\n",
            "## Exclusões configuradas\n",
            "\n",
            "Somente regra, justificativa, estado e contagem são exibidos; caminhos excluídos não são reproduzidos.\n",
            "\n",
            "| Regra | Justificativa | Estado | Contagem |\n",
            "|---|---|---|---:|\n",
        )
    )
    for (pattern, reason, tracked), count in sorted(
        grouped_exclusions.items(),
        key=lambda item: (
            item[0][0].casefold(),
            item[0][0],
            item[0][1].casefold(),
            item[0][2],
        ),
    ):
        state = "rastreado" if tracked else "não rastreado"
        lines.append(
            f"| `{_markdown_cell(pattern)}` | {_markdown_cell(reason)} | {state} | {count} |\n"
        )
    if not grouped_exclusions:
        lines.append("| — | Nenhuma exclusão observada | — | 0 |\n")

    lines.extend(("\n", "## Responsabilidades dos arquivos críticos\n", "\n"))
    if isinstance(critical_files, dict):
        for path, responsibility in sorted(
            critical_files.items(),
            key=lambda item: (str(item[0]).casefold(), str(item[0])),
        ):
            lines.append(
                f"- `{_markdown_cell(path)}` — {_markdown_cell(responsibility)}\n"
            )
    else:
        lines.append("- Não informado no snapshot estático.\n")

    fact_sections = (
        (
            "Entrypoints",
            sanitizer.sanitize(
                _fact_value(facts, "entrypoints")
                or (
                    "services/nexus-core/main.py:socket_app",
                    "apps/device/src/main.tsx",
                    "apps/desktop/src/main.tsx",
                )
            ),
        ),
        (
            "Endpoints REST e SSE",
            sanitizer.sanitize(
                _fact_value(
                    facts,
                    "rest_endpoints",
                    "rest_routes",
                    "api_routes",
                    "endpoints",
                )
            ),
        ),
        (
            "Eventos Socket.IO",
            sanitizer.sanitize(
                _fact_value(
                    facts, "socket_events", "socketio_events", "socket_handlers"
                )
            ),
        ),
        (
            "Classes e namespaces de plugins",
            sanitizer.sanitize(
                _fact_value(facts, "plugins", "plugin_classes", "plugin_registry")
            ),
        ),
        (
            "Tipos de widget",
            sanitizer.sanitize(_fact_value(facts, "widget_types")),
        ),
        (
            "Tabela de imports",
            sanitizer.sanitize(_fact_value(facts, "imports", "import_table")),
        ),
    )
    for heading, value in fact_sections:
        lines.extend(("\n", f"## {heading}\n", "\n"))
        lines.extend(_fact_lines(value))

    lines.extend(("\n", "## Mapas compactos dos 18 fluxos críticos\n", "\n"))
    if isinstance(critical_flows, (tuple, list)):
        for flow in sorted(
            critical_flows,
            key=lambda item: int(item.get("id", 0)) if isinstance(item, dict) else 0,
        ):
            if not isinstance(flow, dict):
                continue
            flow_id = flow.get("id", "?")
            title = flow.get("title", "Sem título")
            entrypoint = flow.get("entrypoint", "Não informado")
            steps = flow.get("steps", ())
            evidence = flow.get("evidence", ())
            runtime_status = flow.get("runtime_status", "NOT_RUN")
            lines.extend(
                (
                    f"### Fluxo {flow_id} — {_markdown_cell(title)}\n",
                    "\n",
                    f"- Entrypoint: `{_markdown_cell(entrypoint)}`\n",
                    f"- Etapas: {_markdown_cell(' → '.join(map(str, steps)))}\n",
                    f"- Evidências: {_markdown_cell(', '.join(map(str, evidence)))}\n",
                    f"- Estado de runtime: `{_markdown_cell(runtime_status)}`\n",
                    "\n",
                )
            )
    else:
        lines.append("- Fluxos críticos não informados.\n")
    return "".join(lines)


def render_verification_source(checks: tuple[CheckResult, ...]) -> str:
    lines = [
        "# Estado de verificação\n",
        "\n",
        "Os estados abaixo distinguem verificações locais observadas de fronteiras externas não verificadas.\n",
        "\n",
        "## Verificações locais\n",
        "\n",
    ]
    if not checks:
        lines.append("- Nenhuma verificação local registrada.\n")
    for check in checks:
        status = check.status.value if hasattr(check.status, "value") else str(check.status)
        exit_code = "não aplicável" if check.exit_code is None else str(check.exit_code)
        command = " ".join(check.command)
        lines.extend(
            (
                f"### {_markdown_cell(check.name)}\n",
                "\n",
                f"- Status: `{status}`\n",
                f"- Comando: `{_markdown_cell(command)}`\n",
                f"- Diretório: `{_markdown_cell(check.cwd)}`\n",
                f"- Exit code: `{exit_code}`\n",
                "- Detalhes transitórios: disponíveis em `reports/manifest.json`.\n",
                "\n",
            )
        )
    lines.extend(("\n", "## Fronteiras externas\n", "\n"))
    lines.extend(
        f"- {boundary}: `NOT_VERIFIED_EXTERNAL`\n"
        for boundary in _EXTERNAL_BOUNDARIES
    )
    return "".join(lines)


def _logical_for_source(
    source: GeneratedSource, planned: set[str]
) -> tuple[str, bool]:
    if source.source_ids:
        if len(source.source_ids) != 1:
            raise BuildError(
                f"source_ids deve conter um único id lógico: {source.name}"
            )
        logical = source.source_ids[0]
    else:
        logical = source.name
    if logical not in planned:
        raise BuildError(f"Fonte lógica desconhecida em source_ids: {logical}")
    logical_stem, logical_suffix = _stem_and_suffix(logical)
    stem = re.escape(logical_stem)
    is_part = re.match(
        _PART_RE_TEMPLATE.format(stem=stem, suffix=re.escape(logical_suffix)),
        source.name,
    ) is not None
    if source.name != logical and not is_part:
        raise BuildError(
            f"source_ids incompatíveis com o nome físico: {source.name} -> {logical}"
        )
    return logical, is_part


def validate_source_catalog(
    sources: tuple[GeneratedSource, ...], config: PackConfig
) -> None:
    source_limit = min(config.limits.max_sources, _HARD_MAX_SOURCES)
    if len(sources) > source_limit:
        raise BuildError(
            f"Catálogo excede o limite de {source_limit} fontes físicas"
        )
    names = [source.name for source in sources]
    if len(names) != len(set(names)):
        raise BuildError("Nome físico duplicado no catálogo")

    word_limit = min(config.limits.max_words_per_source, _HARD_MAX_WORDS)
    byte_limit = min(config.limits.max_bytes_per_source, _HARD_MAX_BYTES)
    planned = set(config.source_names)
    grouped: dict[str, list[tuple[int, GeneratedSource, bool]]] = {
        name: [] for name in config.source_names
    }
    logical_order: list[int] = []
    order_index = {name: index for index, name in enumerate(config.source_names)}

    for physical_index, item in enumerate(sources):
        if not item.name.endswith((".md", ".txt")):
            raise BuildError(f"Fonte física deve terminar em .md ou .txt: {item.name}")
        word_count, size_bytes = _metrics(item.content, source_name=item.name)
        if word_count > word_limit:
            raise BuildError(
                f"Fonte excede o limite de {word_limit} palavras: {item.name}"
            )
        if size_bytes > byte_limit:
            raise BuildError(
                f"Fonte excede o limite de {byte_limit} bytes: {item.name}"
            )
        logical, is_part = _logical_for_source(item, planned)
        grouped[logical].append((physical_index, item, is_part))
        logical_order.append(order_index[logical])

    if logical_order != sorted(logical_order):
        raise BuildError("Fontes físicas fora da ordem lógica configurada")

    for logical in config.source_names:
        entries = grouped[logical]
        if not entries:
            raise BuildError(f"Fonte lógica ausente: {logical}")
        exact = [entry for entry in entries if entry[1].name == logical]
        parts = [entry for entry in entries if entry[2]]
        if exact:
            if len(entries) != 1:
                raise BuildError(
                    f"Fonte lógica mistura nome original e partes: {logical}"
                )
            source_ids = exact[0][1].source_ids
            if source_ids not in {(), (logical,)}:
                raise BuildError(f"source_ids inválidos para fonte lógica: {logical}")
            continue
        if logical.partition("_")[0] in _META_PREFIXES:
            raise BuildError(f"Fonte de navegação não pode ter partes: {logical}")
        if len(parts) < 2 or len(parts) != len(entries):
            raise BuildError(
                f"Fonte lógica sem conjunto completo de partes: {logical}"
            )
        logical_stem, logical_suffix = _stem_and_suffix(logical)
        part_pattern = re.compile(
            _PART_RE_TEMPLATE.format(
                stem=re.escape(logical_stem),
                suffix=re.escape(logical_suffix),
            )
        )
        numbers = [
            int(part_pattern.match(entry[1].name).group(1))  # type: ignore[union-attr]
            for entry in parts
        ]
        expected = list(range(1, len(numbers) + 1))
        if sorted(numbers) != expected:
            raise BuildError(f"Partes com numeração incompleta: {logical}")
        if numbers != expected:
            raise BuildError(f"Partes fora de ordem: {logical}")
        if any(entry[1].source_ids != (logical,) for entry in parts):
            raise BuildError(f"source_ids inválidos para partes de {logical}")
