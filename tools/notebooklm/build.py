from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import load_pack_config
from .consistency import (
    check_chapter_evidence,
    check_required_symbols,
    evaluate_known_conflicts,
    extract_repository_facts,
)
from .freshness import FreshnessState, check_freshness, write_review_state
from .git_inventory import (
    classify_exclusions,
    classify_files,
    collect_snapshot,
    extract_imports,
)
from .models import (
    BuildError,
    CheckResult,
    CheckStatus,
    ExclusionRecord,
    FileRecord,
    GeneratedSource,
    GitSnapshot,
    PackConfig,
)
from .publishing import (
    guard_output_path,
    prepare_candidate,
    publish_failure,
    publish_success,
    read_current_manifest,
)
from .render_sources import (
    render_chapter,
    render_dossier,
    render_repository_map,
    render_verification_source,
    split_source,
    validate_source_catalog,
)
from .reporting import (
    build_manifest,
    compute_build_id,
    diff_manifests,
    ensure_safe_directory,
    write_reports,
    write_text_safely,
)
from .security import SecurityFinding, scan_report_files, scan_upload
from .verification import external_boundary_checks, run_project_checks


_TOOL_ROOT = Path(__file__).resolve().parent
_REPO_ROOT = _TOOL_ROOT.parents[1]
_PACK_PATH = _TOOL_ROOT / "pack.json"
_REVIEWS_PATH = _TOOL_ROOT / "chapter_reviews.json"
_CONFLICTS_PATH = _TOOL_ROOT / "known_conflicts.json"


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


def _load_json_object(path: Path, label: str) -> dict[str, object]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8", errors="strict"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BuildError(f"{label} inválido") from exc
    if not isinstance(payload, dict):
        raise BuildError(f"{label} inválido")
    return payload


def _source(name: str, content: str) -> GeneratedSource:
    return GeneratedSource(
        name=name,
        content=content,
        word_count=len(content.split()),
        size_bytes=len(content.encode("utf-8")),
        source_ids=(name,),
    )


def _template_context(
    snapshot: GitSnapshot,
    build_id: str,
    *,
    physical_source_count: int = 0,
    verification_summary: str = "NOT_RUN",
) -> dict[str, str]:
    return {
        "BUILD_ID": build_id,
        "HEAD": snapshot.head,
        "BRANCH": snapshot.branch or "(detached HEAD)",
        "WORKTREE_STATE": "dirty" if snapshot.dirty else "clean",
        "PHYSICAL_SOURCE_COUNT": str(physical_source_count),
        "SOURCE_COUNT": str(physical_source_count),
        "VERIFICATION_SUMMARY": verification_summary,
    }


def _imports_for_records(
    repo_root: Path, records: tuple[FileRecord, ...]
) -> dict[str, tuple[str, ...]]:
    imports: dict[str, tuple[str, ...]] = {}
    for record in records:
        path = repo_root.joinpath(*record.path.split("/"))
        try:
            content = path.read_text(encoding="utf-8", errors="strict")
        except (OSError, UnicodeDecodeError) as exc:
            raise BuildError(f"Falha ao ler arquivo classificado: {record.path}") from exc
        imports[record.path] = extract_imports(record.path, content)
    return imports


def _assemble_sources(
    *,
    repo_root: Path,
    config: PackConfig,
    snapshot: GitSnapshot,
    records: tuple[FileRecord, ...],
    exclusions: tuple[ExclusionRecord, ...],
    build_id: str,
) -> tuple[GeneratedSource, ...]:
    facts = extract_repository_facts(repo_root)
    facts["config"] = config
    facts["imports"] = _imports_for_records(repo_root, records)
    by_name: dict[str, GeneratedSource] = {}
    context = _template_context(snapshot, build_id)
    for chapter in config.chapters:
        if chapter.output == "00_MANIFESTO_E_POLITICA_DE_VERDADE.md":
            continue
        template = _TOOL_ROOT / chapter.template.removeprefix("tools/notebooklm/")
        content = render_chapter(template, context)
        by_name[chapter.output] = _source(chapter.output, content)

    map_name = "02_ARVORE_E_MAPA_DO_REPOSITORIO.md"
    by_name[map_name] = _source(
        map_name,
        render_repository_map(snapshot, records, exclusions, facts),
    )
    for dossier in config.dossiers:
        by_name[dossier.output] = render_dossier(dossier, records, repo_root)
    return tuple(
        by_name[name]
        for name in config.source_names
        if name in by_name and name != "03_ESTADO_DE_VERIFICACAO.md"
    )


def _finalize_sources(
    *,
    precheck_sources: tuple[GeneratedSource, ...],
    checks: tuple[CheckResult, ...],
    config: PackConfig,
    snapshot: GitSnapshot,
    build_id: str,
) -> tuple[GeneratedSource, ...]:
    logical: dict[str, GeneratedSource] = {
        source.name: source for source in precheck_sources
    }
    verification_name = "03_ESTADO_DE_VERIFICACAO.md"
    logical[verification_name] = _source(
        verification_name, render_verification_source(checks)
    )

    grouped: dict[str, tuple[GeneratedSource, ...]] = {}
    for name in config.source_names:
        if name == "00_MANIFESTO_E_POLITICA_DE_VERDADE.md":
            continue
        source = logical.get(name)
        if source is None:
            raise BuildError(f"Fonte lógica ausente antes da finalização: {name}")
        grouped[name] = split_source(
            source,
            max_words=config.limits.max_words_per_source,
            max_bytes=config.limits.max_bytes_per_source,
        )

    physical_count = 1 + sum(len(parts) for parts in grouped.values())
    local_statuses = [
        check.status.value
        for check in checks
        if check.status is not CheckStatus.NOT_VERIFIED_EXTERNAL
    ]
    verification_summary = (
        "PASS" if local_statuses and set(local_statuses) == {"PASS"} else "FAIL"
    )
    manifest_spec = next(
        (
            chapter
            for chapter in config.chapters
            if chapter.output == "00_MANIFESTO_E_POLITICA_DE_VERDADE.md"
        ),
        None,
    )
    if manifest_spec is None:
        raise BuildError("Template do manifesto ausente")
    manifest_content = render_chapter(
        _TOOL_ROOT / manifest_spec.template.removeprefix("tools/notebooklm/"),
        _template_context(
            snapshot,
            build_id,
            physical_source_count=physical_count,
            verification_summary=verification_summary,
        ),
    )
    grouped[manifest_spec.output] = (_source(manifest_spec.output, manifest_content),)

    ordered = tuple(
        source
        for name in config.source_names
        for source in grouped.get(name, ())
    )
    validate_source_catalog(ordered, config)
    return ordered


def _snapshot_changed(first: GitSnapshot, second: GitSnapshot) -> bool:
    return first != second


def _write_upload(
    output_root: Path,
    candidate: Path,
    sources: tuple[GeneratedSource, ...],
) -> None:
    upload = guard_output_path(output_root, candidate / "upload")
    try:
        upload.mkdir()
    except OSError as exc:
        raise BuildError("Falha ao criar diretório de upload") from exc
    guard_output_path(output_root, upload)
    for source in sources:
        path = guard_output_path(output_root, upload / source.name)
        try:
            with path.open("x", encoding="utf-8", errors="strict", newline="\n") as handle:
                handle.write(source.content)
        except OSError as exc:
            raise BuildError(f"Falha ao escrever fonte: {source.name}") from exc


def _safe_error(message: str, repo_root: Path) -> str:
    safe = message.replace(str(repo_root), "<REPO_ROOT>")
    safe = safe.replace(str(Path.home()), "<USER_HOME>")
    return safe


def _write_failure_summary(
    candidate: Path,
    build_id: str,
    message: str,
    *,
    output_root: Path | None = None,
) -> None:
    if output_root is not None:
        guard_output_path(output_root, candidate)
        guard_output_path(output_root, candidate / "reports")
    reports = ensure_safe_directory(candidate, candidate / "reports")
    if output_root is not None:
        guard_output_path(output_root, reports)
        guard_output_path(output_root, reports / "RESUMO.md")
    write_text_safely(
        candidate,
        reports / "RESUMO.md",
        "# Falha do pacote NotebookLM\n\n"
        "- Resultado: `FAIL`\n"
        f"- Build: `{build_id}`\n"
        f"- Motivo: {message}\n",
    )


def _checks_allow_publication(checks: tuple[CheckResult, ...]) -> bool:
    local = tuple(
        check
        for check in checks
        if check.status is not CheckStatus.NOT_VERIFIED_EXTERNAL
    )
    return bool(local) and all(check.status is CheckStatus.PASS for check in local)


def run_build(args: argparse.Namespace) -> int:
    output_root = (
        Path(args.output)
        if getattr(args, "output", None) is not None
        else Path.home() / "Documents" / "Nexus — NotebookLM"
    )
    candidate: Path | None = None
    build_id: str | None = None
    security_findings: tuple[SecurityFinding, ...] = ()
    try:
        # 1–2: configuração e snapshot Git.
        config = load_pack_config(_PACK_PATH)
        snapshot = collect_snapshot(_REPO_ROOT, config)
        build_id = compute_build_id(snapshot)
        previous_manifest = read_current_manifest(output_root)
        previous_build_id = (
            str(previous_manifest["build_id"])
            if previous_manifest is not None
            else None
        )
        candidate = prepare_candidate(output_root, build_id)

        # 3–4: fronteira de arquivos e cobertura.
        records = classify_files(snapshot, config)
        exclusions = classify_exclusions(snapshot, config)

        # 5: freshness explicitamente revisado.
        reviews = _load_reviews(_REVIEWS_PATH)
        freshness = check_freshness(
            _REPO_ROOT, config.chapters, reviews, snapshot
        )
        stale = tuple(
            item for item in freshness if item.state is not FreshnessState.CURRENT
        )
        if stale:
            raise BuildError(
                f"CHAPTER_REVIEW_REQUIRED: {stale[0].chapter_id}:{stale[0].state.value}"
            )

        # 6–7: capítulos (exceto 00 final), mapas e dossiês.
        precheck_sources = _assemble_sources(
            repo_root=_REPO_ROOT,
            config=config,
            snapshot=snapshot,
            records=records,
            exclusions=exclusions,
            build_id=build_id,
        )

        # 8: verificações e resnapshot obrigatório.
        project_checks = run_project_checks(
            _REPO_ROOT,
            config,
            skip=bool(getattr(args, "skip_project_checks", False)),
        )
        postcheck_snapshot = collect_snapshot(_REPO_ROOT, config)
        if _snapshot_changed(snapshot, postcheck_snapshot):
            raise BuildError("WORKTREE_CHANGED_DURING_BUILD")
        checks = (*project_checks, *external_boundary_checks())
        if not _checks_allow_publication(checks):
            raise BuildError("PROJECT_CHECKS_NOT_PASSED")

        # 9: consistência estática e conflitos conhecidos.
        check_required_symbols(_REPO_ROOT, config.required_symbols)
        check_chapter_evidence(_REPO_ROOT, config.chapters)
        facts = extract_repository_facts(_REPO_ROOT)
        conflicts = evaluate_known_conflicts(
            _load_json_object(_CONFLICTS_PATH, "Registro de conflitos"),
            facts,
        )

        # 10–11: fonte real de verificação, 00 final, segurança e catálogo.
        sources = _finalize_sources(
            precheck_sources=precheck_sources,
            checks=checks,
            config=config,
            snapshot=snapshot,
            build_id=build_id,
        )
        security_findings = scan_upload(sources)
        if security_findings:
            raise BuildError("Pacote bloqueado pelo scanner de segurança")

        # 12–13: mudanças, upload e relatórios.
        manifest = build_manifest(
            snapshot, records, exclusions, sources, checks, conflicts
        )
        changes = diff_manifests(previous_manifest, manifest)
        _write_upload(output_root, candidate, sources)
        write_reports(candidate, manifest, changes)

        # Sub-gate final: os próprios relatórios também são conteúdo privado.
        security_findings = scan_report_files(candidate / "reports")
        if security_findings:
            raise BuildError("Relatórios bloqueados pelo scanner de segurança")

        # 14: promoção atômica.
        current = publish_success(
            output_root, candidate, build_id, previous_build_id
        )
        print("PASS: pacote NotebookLM publicado")
        print(f"Build: {build_id}")
        print(f"Fontes: {len(sources)}")
        print(f"Upload: {current / 'upload'}")
        print(f"Resumo: {current / 'reports' / 'RESUMO.md'}")
        return 0
    except BuildError as exc:
        safe_message = _safe_error(str(exc), _REPO_ROOT)
        print(f"FAIL: {safe_message}")
        if candidate is not None and build_id is not None and candidate.exists():
            try:
                if not security_findings:
                    _write_failure_summary(
                        candidate,
                        build_id,
                        safe_message,
                        output_root=output_root,
                    )
                failed = publish_failure(
                    output_root,
                    candidate,
                    build_id,
                    security_findings=security_findings,
                )
                print(f"Falha: {failed}")
            except BuildError as preservation_error:
                print(
                    "Falha ao preservar candidato: "
                    f"{_safe_error(str(preservation_error), _REPO_ROOT)}"
                )
        return 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command == "review":
        return _run_review(args)
    return run_build(args)


if __name__ == "__main__":
    raise SystemExit(main())
