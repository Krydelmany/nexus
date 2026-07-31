from __future__ import annotations

import json
import re
from pathlib import Path, PurePosixPath
from typing import Any

from .models import (
    BuildError,
    BuildLimits,
    ChapterSpec,
    CheckStatus,
    DossierSpec,
    PackConfig,
)


_TOP_LEVEL_KEYS = {
    "version",
    "source_names",
    "limits",
    "chapters",
    "dossiers",
    "forbidden_paths",
    "relevant_roots",
    "relevant_files",
    "relevant_suffixes",
    "exclusion_reasons",
    "critical_files",
    "critical_flows",
    "required_symbols",
    "verification_commands",
}
_CHAPTER_KEYS = {"id", "template", "output", "dependencies", "required_headings"}
_DOSSIER_KEYS = {"output", "subsystem", "include", "exclude"}
_FLOW_KEYS = {"id", "title", "entrypoint", "steps", "evidence", "runtime_status"}
_LIMIT_KEYS = {"max_sources", "max_words_per_source", "max_bytes_per_source"}
_VALIDATION_CASE_KEYS = {
    "id",
    "category",
    "question",
    "required_facts",
    "expected_sources",
    "forbidden_claims",
    "runtime_status",
    "critical",
    "smoke",
}
_VALIDATION_RUNTIME_STATUSES = {
    "IMPLEMENTADO",
    "TESTADO",
    "PLANEJADO",
    "NÃO VERIFICADO EM RUNTIME",
    "FORA DE COBERTURA",
}
_VALIDATION_CATEGORIES = {
    "fundamentos", "fluxos", "arquitetura", "frontend", "seguranca", "operacao", "tcc"
}
_CANONICAL_VALIDATION_QUESTIONS = (
    "O que é um componente React e onde ele aparece no device?",
    "Qual é a diferença entre props, state, effect e ref no Nexus?",
    "O que TypeScript verifica e o que ele não verifica em runtime?",
    "Como `Widget` e `DeviceLayout` conectam frontend e backend?",
    "O que significa `async`/`await` no tick e nas chamadas LLM?",
    "Como o FastAPI registra e valida uma rota do Nexus?",
    "Qual é a diferença entre REST, SSE e Socket.IO neste projeto?",
    "Quais são os entrypoints dos três processos principais?",
    "Como o backend registra plugins no startup?",
    "Como um POST `/api/chat` vira uma resposta?",
    "Como o streaming de chat difere do endpoint REST?",
    "Como um pedido vira widget e chega ao device?",
    "Como funciona a geração HTML em dois estágios?",
    "Quando o Risk Engine aprova automaticamente?",
    "Como `/api/update_config` persiste e transmite o layout?",
    "O que acontece quando device ou desktop reconecta?",
    "Como um `button_press` encontra e executa um comando?",
    "Quando e por que `action_feedback` é emitido?",
    "Como o `tick_loop` escolhe o plugin responsável?",
    "Qual é o contrato obrigatório de `BasePlugin`?",
    "Qual é a diferença entre tool de criação e action de controle?",
    "Como o Command Registry evita botões inexistentes?",
    "Como singleton e `_source_plugin` afetam o layout?",
    "O que `validate_widget` garante e o que TypedDict sozinho não garante?",
    "Como o grid encontra espaço, detecta colisão e aplica gravidade?",
    "Como layout, backup, histórico e rollback são persistidos?",
    "Como os hooks do desktop dividem socket, chat e perfil?",
    "Como o chat restaurado evita um comando órfão?",
    "Como o device escolhe o componente de cada widget?",
    "Por que a ProgressBar do media player usa ref imperativa?",
    "Como o HtmlWidget executa conteúdo e qual limite o iframe impõe?",
    "Quais são as três camadas do sandbox Python?",
    "O que o linter HTML bloqueia ou apenas sinaliza?",
    "Como autenticação, CORS e ações whitelisted se relacionam?",
    "Como o perfil ativo altera novos pedidos e o tema atual?",
    "Como skins são salvas, aplicadas e removidas?",
    "O que métricas e traces conseguem provar?",
    "Que testes executar depois de alterar layout, segurança ou prompt?",
    "Qual é a contribuição técnica defensável do Nexus para o TCC?",
    "Qual é a autonomia de bateria medida do Raspberry Pi do Nexus?",
)
_CRITICAL_VALIDATION_CASE_IDS = set(range(10, 20)) | {31, 32, 33, 34, 38, 39}


def _normalize_posix(value: str) -> str:
    return value.replace("\\", "/")


def glob_matches(path: str, pattern: str) -> bool:
    normalized_path = _normalize_posix(path)
    normalized_pattern = _normalize_posix(pattern)
    expression: list[str] = ["^"]
    index = 0
    while index < len(normalized_pattern):
        character = normalized_pattern[index]
        if character == "*" and normalized_pattern[index : index + 2] == "**":
            index += 2
            if index < len(normalized_pattern) and normalized_pattern[index] == "/":
                expression.append("(?:.*/)?")
                index += 1
            else:
                expression.append(".*")
            continue
        if character == "*":
            expression.append("[^/]*")
        else:
            expression.append(re.escape(character))
        index += 1
    expression.append("$")
    return re.match("".join(expression), normalized_path) is not None


def _required(data: dict[str, Any], key: str) -> Any:
    if key not in data:
        raise BuildError(f"Config key ausente: {key}")
    return data[key]


def _strict_positive_int(data: dict[str, Any], key: str) -> int:
    value = _required(data, key)
    if type(value) is not int or value <= 0:
        raise BuildError(f"Config key deve ser inteiro positivo: {key}")
    return value


def _expect_exact_keys(data: Any, expected: set[str], name: str) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise BuildError(f"Config {name} deve ser objeto")
    actual = set(data)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        raise BuildError(f"Config {name} tem chaves inválidas: ausentes={missing}, extras={extra}")
    return data


def _non_empty_string(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise BuildError(f"Config {name} deve ser texto não vazio")
    return value


def _string_list(value: Any, name: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise BuildError(f"Config {name} deve ser lista")
    return tuple(_non_empty_string(item, name) for item in value)


def _relative_posix_path(value: Any, name: str) -> str:
    text = _non_empty_string(value, name)
    if "\\" in text or ":" in text:
        raise BuildError(f"Config {name} deve usar caminho POSIX relativo: {text}")
    path = PurePosixPath(text)
    if path.is_absolute() or any(part in {".", ".."} for part in path.parts):
        raise BuildError(f"Config {name} deve usar caminho POSIX relativo: {text}")
    return text


def _patterns_with_reasons(
    patterns: tuple[str, ...], reasons: dict[str, str], name: str
) -> None:
    for pattern in patterns:
        reason = reasons.get(pattern)
        if not isinstance(reason, str) or not reason.strip():
            raise BuildError(f"Config {name} sem justificativa: {pattern}")


def _repo_root(path: Path) -> Path:
    try:
        return path.resolve().parents[2]
    except IndexError as exc:
        raise BuildError(f"Config fora de tools/notebooklm: {path}") from exc


def _load_chapters(raw: Any, source_names: tuple[str, ...]) -> tuple[ChapterSpec, ...]:
    if not isinstance(raw, list):
        raise BuildError("Config chapters deve ser lista")
    chapters: list[ChapterSpec] = []
    ids: set[str] = set()
    for item in raw:
        chapter = _expect_exact_keys(item, _CHAPTER_KEYS, "chapter")
        chapter_id = _non_empty_string(chapter["id"], "chapter.id")
        if chapter_id in ids:
            raise BuildError(f"chapter id duplicado: {chapter_id}")
        ids.add(chapter_id)
        output = _non_empty_string(chapter["output"], "chapter.output")
        if not output.endswith(".md"):
            raise BuildError(f"chapter output deve ser .md: {output}")
        if output not in source_names:
            raise BuildError(f"chapter output ausente de source_names: {output}")
        chapters.append(
            ChapterSpec(
                chapter_id=chapter_id,
                template=_relative_posix_path(chapter["template"], "chapter.template"),
                output=output,
                dependencies=tuple(
                    _relative_posix_path(value, "chapter.dependencies")
                    for value in _string_list(chapter["dependencies"], "chapter.dependencies")
                ),
                required_headings=_string_list(
                    chapter["required_headings"], "chapter.required_headings"
                ),
            )
        )
    if len(chapters) != 18:
        raise BuildError("Config deve definir exatamente 18 chapters")
    return tuple(chapters)


def _load_dossiers(raw: Any, source_names: tuple[str, ...]) -> tuple[DossierSpec, ...]:
    if not isinstance(raw, list):
        raise BuildError("Config dossiers deve ser lista")
    dossiers: list[DossierSpec] = []
    for item in raw:
        dossier = _expect_exact_keys(item, _DOSSIER_KEYS, "dossier")
        output = _non_empty_string(dossier["output"], "dossier.output")
        if not output.endswith(".txt"):
            raise BuildError(f"dossier output deve ser .txt: {output}")
        if output not in source_names:
            raise BuildError(f"dossier output ausente de source_names: {output}")
        dossiers.append(
            DossierSpec(
                output=output,
                subsystem=_non_empty_string(dossier["subsystem"], "dossier.subsystem"),
                include=_string_list(dossier["include"], "dossier.include"),
                exclude=_string_list(dossier["exclude"], "dossier.exclude"),
            )
        )
    if len(dossiers) != 5:
        raise BuildError("Config deve definir exatamente 5 dossiers")
    return tuple(dossiers)


def _load_flows(raw: Any, repo_root: Path) -> tuple[dict[str, object], ...]:
    if not isinstance(raw, list) or len(raw) != 18:
        raise BuildError("Config critical_flows deve conter exatamente 18 registros")
    flows: list[dict[str, object]] = []
    ids: set[int] = set()
    for item in raw:
        flow = _expect_exact_keys(item, _FLOW_KEYS, "critical_flow")
        flow_id = flow["id"]
        if type(flow_id) is not int or flow_id < 1 or flow_id > 18 or flow_id in ids:
            raise BuildError("Config critical_flows deve ter ids únicos de 1 a 18")
        ids.add(flow_id)
        evidence = tuple(
            _relative_posix_path(value, "critical_flow.evidence")
            for value in _string_list(flow["evidence"], "critical_flow.evidence")
        )
        if not evidence:
            raise BuildError("Config critical_flow.evidence não pode ser vazio")
        runtime_status = _non_empty_string(flow["runtime_status"], "critical_flow.runtime_status")
        if runtime_status not in {status.value for status in CheckStatus}:
            raise BuildError(f"runtime_status inválido: {runtime_status}")
        steps = _string_list(flow["steps"], "critical_flow.steps")
        if not steps:
            raise BuildError("Config critical_flow.steps não pode ser vazio")
        flows.append(
            {
                "id": flow_id,
                "title": _non_empty_string(flow["title"], "critical_flow.title"),
                "entrypoint": _non_empty_string(
                    flow["entrypoint"], "critical_flow.entrypoint"
                ),
                "steps": steps,
                "evidence": evidence,
                "runtime_status": runtime_status,
            }
        )
    if ids != set(range(1, 19)):
        raise BuildError("Config critical_flows deve ter ids de 1 a 18")
    for flow in flows:
        for evidence_path in flow["evidence"]:
            if not (repo_root / evidence_path).is_file():
                raise BuildError(f"Evidência de fluxo inexistente: {evidence_path}")
    return tuple(flows)


def load_validation_cases(
    path: Path, source_names: tuple[str, ...] | None = None
) -> tuple[dict[str, object], ...]:
    """Load external audit cases without allowing an unchecked source reference."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BuildError(f"Suíte de validação inválida em {path}: {exc}") from exc
    if not isinstance(raw, list):
        raise BuildError("Suíte de validação deve ser uma lista")
    if source_names is None:
        source_names = load_pack_config(path.parent.parent / "pack.json").source_names

    cases: list[dict[str, object]] = []
    ids: set[int] = set()
    for raw_case in raw:
        case = _expect_exact_keys(raw_case, _VALIDATION_CASE_KEYS, "validation case")
        case_id = case["id"]
        if type(case_id) is not int or case_id <= 0 or case_id in ids:
            raise BuildError("validation case id deve ser inteiro positivo e único")
        ids.add(case_id)
        required_facts = _string_list(case["required_facts"], "validation.required_facts")
        expected_sources = _string_list(case["expected_sources"], "validation.expected_sources")
        forbidden_claims = _string_list(case["forbidden_claims"], "validation.forbidden_claims")
        if not required_facts or not expected_sources or not forbidden_claims:
            raise BuildError("validation case não pode ter listas vazias")
        if case_id == 40:
            if required_facts != ("não consta nas fontes",):
                raise BuildError("case 40 deve exigir 'não consta nas fontes'")
        elif len(required_facts) < 2:
            raise BuildError("validation.required_facts deve conter ao menos dois fatos")
        unknown_sources = sorted(set(expected_sources) - set(source_names))
        if unknown_sources:
            raise BuildError(f"validation.expected_sources desconhecidas: {unknown_sources}")
        runtime_status = _non_empty_string(case["runtime_status"], "validation.runtime_status")
        if runtime_status not in _VALIDATION_RUNTIME_STATUSES:
            raise BuildError(f"validation.runtime_status inválido: {runtime_status}")
        if type(case["critical"]) is not bool or type(case["smoke"]) is not bool:
            raise BuildError("validation critical e smoke devem ser booleanos")
        cases.append(
            {
                "id": case_id,
                "category": _non_empty_string(case["category"], "validation.category"),
                "question": _non_empty_string(case["question"], "validation.question"),
                "required_facts": required_facts,
                "expected_sources": expected_sources,
                "forbidden_claims": forbidden_claims,
                "runtime_status": runtime_status,
                "critical": case["critical"],
                "smoke": case["smoke"],
            }
        )
    if len(cases) != 40:
        raise BuildError("Suíte de validação deve conter exatamente 40 casos")
    if [case["id"] for case in cases] != list(range(1, 41)):
        raise BuildError("Suíte de validação deve manter ids canônicos de 1 a 40 em ordem")
    if tuple(case["question"] for case in cases) != _CANONICAL_VALIDATION_QUESTIONS:
        raise BuildError("Suíte de validação contém perguntas canônicas alteradas")
    categories = {case["category"] for case in cases}
    if categories != _VALIDATION_CATEGORIES:
        raise BuildError("Suíte de validação deve cobrir todas as categorias canônicas")
    smoke_categories = {case["category"] for case in cases if case["smoke"]}
    if sum(case["smoke"] for case in cases) < 10 or smoke_categories != categories:
        raise BuildError("Suíte de validação deve ter ao menos 10 smokes cobrindo cada categoria")
    critical_ids = {case["id"] for case in cases if case["critical"]}
    if critical_ids != _CRITICAL_VALIDATION_CASE_IDS:
        raise BuildError("Suíte de validação tem conjunto crítico inválido")
    out_of_coverage = [case for case in cases if case["runtime_status"] == "FORA DE COBERTURA"]
    if len(out_of_coverage) != 1 or out_of_coverage[0]["id"] != 40:
        raise BuildError("Apenas o caso 40 pode estar fora de cobertura")
    return tuple(cases)


def load_pack_config(path: Path) -> PackConfig:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BuildError(f"Config inválida em {path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise BuildError("Config raiz deve ser objeto")
    for key in _TOP_LEVEL_KEYS:
        _required(raw, key)
    raw = _expect_exact_keys(raw, _TOP_LEVEL_KEYS, "raiz")
    source_names = _string_list(_required(raw, "source_names"), "source_names")
    if len(source_names) != len(set(source_names)):
        raise BuildError("source_names contém nomes duplicados")
    if any(not name.endswith((".md", ".txt")) for name in source_names):
        raise BuildError("source_names deve conter somente arquivos .md ou .txt")

    limits_raw = _expect_exact_keys(_required(raw, "limits"), _LIMIT_KEYS, "limits")
    limits = BuildLimits(
        max_sources=_strict_positive_int(limits_raw, "max_sources"),
        max_words_per_source=_strict_positive_int(limits_raw, "max_words_per_source"),
        max_bytes_per_source=_strict_positive_int(limits_raw, "max_bytes_per_source"),
    )
    if limits.max_sources > 45:
        raise BuildError("max_sources excede a margem aprovada de 45")

    reasons_raw = _required(raw, "exclusion_reasons")
    if not isinstance(reasons_raw, dict):
        raise BuildError("Config exclusion_reasons deve ser objeto")
    exclusion_reasons = {
        _non_empty_string(key, "exclusion_reasons chave"): _non_empty_string(
            value, "exclusion_reasons valor"
        )
        for key, value in reasons_raw.items()
    }
    forbidden_paths = _string_list(_required(raw, "forbidden_paths"), "forbidden_paths")
    _patterns_with_reasons(forbidden_paths, exclusion_reasons, "forbidden_paths")

    dossiers = _load_dossiers(_required(raw, "dossiers"), source_names)
    for dossier in dossiers:
        _patterns_with_reasons(dossier.exclude, exclusion_reasons, "dossier.exclude")

    critical_files_raw = _required(raw, "critical_files")
    if not isinstance(critical_files_raw, dict) or not critical_files_raw:
        raise BuildError("Config critical_files deve ser objeto não vazio")
    critical_files = {
        _relative_posix_path(key, "critical_files caminho"): _non_empty_string(
            value, "critical_files responsabilidade"
        )
        for key, value in critical_files_raw.items()
    }

    required_symbols_raw = _required(raw, "required_symbols")
    if not isinstance(required_symbols_raw, dict):
        raise BuildError("Config required_symbols deve ser objeto")
    required_symbols = {
        _relative_posix_path(key, "required_symbols caminho"): _string_list(
            value, "required_symbols valores"
        )
        for key, value in required_symbols_raw.items()
    }

    verification_raw = _required(raw, "verification_commands")
    if not isinstance(verification_raw, list):
        raise BuildError("Config verification_commands deve ser lista")
    verification_commands: list[dict[str, object]] = []
    for command in verification_raw:
        if not isinstance(command, dict):
            raise BuildError("Config verification_commands deve conter objetos")
        if set(command) != {"name", "command", "cwd"}:
            raise BuildError("Config verification_commands tem chaves inválidas")
        verification_commands.append(
            {
                "name": _non_empty_string(command["name"], "verification.name"),
                "command": _string_list(command["command"], "verification.command"),
                "cwd": _relative_posix_path(command["cwd"], "verification.cwd"),
            }
        )
    if len(verification_commands) != 5:
        raise BuildError("Config deve definir exatamente 5 verificações locais")

    relevant_suffixes = _string_list(_required(raw, "relevant_suffixes"), "relevant_suffixes")
    if any(not value.startswith(".") for value in relevant_suffixes):
        raise BuildError("Config sufixos devem começar com ponto")

    return PackConfig(
        version=_strict_positive_int(raw, "version"),
        source_names=source_names,
        limits=limits,
        chapters=_load_chapters(_required(raw, "chapters"), source_names),
        dossiers=dossiers,
        forbidden_paths=forbidden_paths,
        relevant_roots=tuple(
            _relative_posix_path(value, "relevant_roots")
            for value in _string_list(_required(raw, "relevant_roots"), "relevant_roots")
        ),
        relevant_files=tuple(
            _relative_posix_path(value, "relevant_files")
            for value in _string_list(_required(raw, "relevant_files"), "relevant_files")
        ),
        relevant_suffixes=relevant_suffixes,
        exclusion_reasons=exclusion_reasons,
        critical_files=critical_files,
        critical_flows=_load_flows(_required(raw, "critical_flows"), _repo_root(path)),
        required_symbols=required_symbols,
        verification_commands=tuple(verification_commands),
    )
