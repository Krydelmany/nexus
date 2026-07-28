from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Iterable

from .config import glob_matches
from .models import BuildError, ChapterSpec, GitSnapshot


class FreshnessState(str, Enum):
    CURRENT = "CURRENT"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    MISSING_DEPENDENCY = "MISSING_DEPENDENCY"
    UNTRACKED_DEPENDENCY = "UNTRACKED_DEPENDENCY"


@dataclass(frozen=True)
class FreshnessResult:
    chapter_id: str
    state: FreshnessState
    expected_fingerprint: str | None
    actual_fingerprint: str | None
    changed_dependencies: tuple[str, ...]


@dataclass(frozen=True)
class EvidenceRef:
    chapter_id: str
    path: str
    symbol: str
    evidence_type: str
    status: str


@dataclass(frozen=True)
class _DependencySet:
    declarations: tuple[str, ...]
    members_by_declaration: tuple[tuple[str, tuple[str, ...]], ...]
    files: tuple[str, ...]
    missing: tuple[str, ...]


def _sort_paths(paths: Iterable[str]) -> tuple[str, ...]:
    return tuple(sorted(set(paths), key=lambda item: (item.casefold(), item)))


def _logical_path(value: str) -> str:
    normalized = value.replace("\\", "/")
    posix = PurePosixPath(normalized)
    windows = PureWindowsPath(value)
    if (
        not normalized
        or windows.drive
        or windows.root
        or posix.is_absolute()
        or any(part in {"", ".", ".."} for part in posix.parts)
    ):
        raise BuildError(f"Dependência fora do repositório: {value}")
    return normalized


def _is_glob(pattern: str) -> bool:
    return "*" in pattern


def _glob_search_root(root: Path, pattern: str) -> Path:
    parts = PurePosixPath(pattern).parts
    literal_parts: list[str] = []
    for part in parts:
        if "*" in part:
            break
        literal_parts.append(part)
    if not literal_parts:
        return root
    candidate = root.joinpath(*literal_parts)
    if candidate.is_file():
        return candidate.parent
    return candidate


def _relative_file_paths(root: Path, search_root: Path) -> tuple[str, ...]:
    if not search_root.exists():
        return ()
    candidates = (search_root,) if search_root.is_file() else search_root.rglob("*")
    files: list[str] = []
    for candidate in candidates:
        try:
            if candidate.is_symlink() or not candidate.is_file():
                continue
            relative = candidate.relative_to(root).as_posix()
        except (OSError, ValueError) as exc:
            raise BuildError("Falha ao enumerar dependências") from exc
        files.append(relative)
    return _sort_paths(files)


def _resolve_dependencies(root: Path, dependencies: tuple[str, ...]) -> _DependencySet:
    root = Path(os.path.abspath(root))
    declarations = tuple(_logical_path(item) for item in dependencies)
    members: list[tuple[str, tuple[str, ...]]] = []
    missing: list[str] = []
    all_files: list[str] = []
    for declaration in declarations:
        if _is_glob(declaration):
            search_root = _glob_search_root(root, declaration)
            matches = tuple(
                path
                for path in _relative_file_paths(root, search_root)
                if glob_matches(path, declaration)
            )
            if not matches:
                missing.append(declaration)
        else:
            candidate = root.joinpath(*PurePosixPath(declaration).parts)
            matches = (declaration,) if candidate.is_file() and not candidate.is_symlink() else ()
            if not matches:
                missing.append(declaration)
        members.append((declaration, matches))
        all_files.extend(matches)
    return _DependencySet(
        declarations=declarations,
        members_by_declaration=tuple(members),
        files=_sort_paths(all_files),
        missing=_sort_paths(missing),
    )


def _read_utf8_bytes(root: Path, logical_path: str) -> bytes:
    path = root.joinpath(*PurePosixPath(logical_path).parts)
    try:
        raw = path.read_bytes()
        raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise BuildError(f"Dependência não é UTF-8: {logical_path}") from exc
    except OSError as exc:
        raise BuildError(f"Falha ao ler dependência: {logical_path}") from exc
    return raw


def _fingerprint_resolved(root: Path, resolved: _DependencySet) -> str:
    digest = hashlib.sha256()
    for declaration, members in resolved.members_by_declaration:
        digest.update(declaration.encode("utf-8"))
        digest.update(b"\0")
        for member in members:
            digest.update(member.encode("utf-8"))
            digest.update(b"\0")
        digest.update(b"\0")
    for logical_path in resolved.files:
        file_digest = hashlib.sha256(_read_utf8_bytes(root, logical_path)).hexdigest()
        digest.update(logical_path.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_digest.encode("ascii"))
        digest.update(b"\0")
    return digest.hexdigest()


def dependency_fingerprint(root: Path, dependencies: tuple[str, ...]) -> str:
    resolved = _resolve_dependencies(root, dependencies)
    if resolved.missing:
        raise BuildError(f"Dependência ausente: {resolved.missing[0]}")
    return _fingerprint_resolved(root, resolved)


def _review_chapters(reviews: dict[str, object]) -> dict[str, object]:
    nested = reviews.get("chapters")
    if isinstance(nested, dict):
        return nested
    return reviews


def _reviewed_fingerprint(reviews: dict[str, object], chapter_id: str) -> str | None:
    record = _review_chapters(reviews).get(chapter_id)
    if isinstance(record, str):
        return record
    if isinstance(record, dict):
        fingerprint = record.get("fingerprint")
        return fingerprint if isinstance(fingerprint, str) else None
    return None


def _matches_any(path: str, declarations: tuple[str, ...]) -> bool:
    return any(
        glob_matches(path, declaration)
        if _is_glob(declaration)
        else path == declaration
        for declaration in declarations
    )


def check_freshness(
    root: Path,
    chapters: tuple[ChapterSpec, ...],
    reviews: dict[str, object],
    snapshot: GitSnapshot,
) -> tuple[FreshnessResult, ...]:
    results: list[FreshnessResult] = []
    untracked = set(snapshot.untracked_relevant)
    modified_or_deleted = _sort_paths((*snapshot.modified_files, *snapshot.deleted_files))
    for spec in chapters:
        declarations = (spec.template, *spec.dependencies)
        resolved = _resolve_dependencies(root, declarations)
        expected = _reviewed_fingerprint(reviews, spec.chapter_id)
        if resolved.missing:
            results.append(
                FreshnessResult(
                    chapter_id=spec.chapter_id,
                    state=FreshnessState.MISSING_DEPENDENCY,
                    expected_fingerprint=expected,
                    actual_fingerprint=None,
                    changed_dependencies=resolved.missing,
                )
            )
            continue

        actual = _fingerprint_resolved(root, resolved)
        untracked_dependencies = _sort_paths(
            path for path in resolved.files if path in untracked
        )
        if untracked_dependencies:
            results.append(
                FreshnessResult(
                    chapter_id=spec.chapter_id,
                    state=FreshnessState.UNTRACKED_DEPENDENCY,
                    expected_fingerprint=expected,
                    actual_fingerprint=actual,
                    changed_dependencies=untracked_dependencies,
                )
            )
            continue

        if expected == actual:
            state = FreshnessState.CURRENT
            changed: tuple[str, ...] = ()
        else:
            state = FreshnessState.REVIEW_REQUIRED
            changed = tuple(
                path
                for path in modified_or_deleted
                if _matches_any(path, resolved.declarations)
            )
            if not changed:
                changed = resolved.files
        results.append(
            FreshnessResult(
                chapter_id=spec.chapter_id,
                state=state,
                expected_fingerprint=expected,
                actual_fingerprint=actual,
                changed_dependencies=changed,
            )
        )
    return tuple(results)


def _load_review_document(path: Path) -> dict[str, object]:
    if not path.exists():
        return {"version": 1, "chapters": {}}
    try:
        document = json.loads(path.read_text(encoding="utf-8", errors="strict"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BuildError(f"Estado de revisão inválido: {path.name}") from exc
    if (
        not isinstance(document, dict)
        or document.get("version") != 1
        or not isinstance(document.get("chapters"), dict)
    ):
        raise BuildError(f"Estado de revisão inválido: {path.name}")
    return document


def write_review_state(
    path: Path,
    results: tuple[FreshnessResult, ...],
    chapter_ids: tuple[str, ...],
) -> None:
    if not chapter_ids:
        raise BuildError("Nenhum capítulo selecionado para revisão")
    by_id = {result.chapter_id: result for result in results}
    if len(by_id) != len(results):
        raise BuildError("Resultados de freshness contêm capítulos duplicados")

    document = _load_review_document(path)
    chapters = document["chapters"]
    assert isinstance(chapters, dict)
    for chapter_id in chapter_ids:
        result = by_id.get(chapter_id)
        if result is None:
            raise BuildError(f"Capítulo desconhecido: {chapter_id}")
        if result.state in {
            FreshnessState.MISSING_DEPENDENCY,
            FreshnessState.UNTRACKED_DEPENDENCY,
        } or result.actual_fingerprint is None:
            raise BuildError(
                f"Capítulo não pode ser revisado no estado {result.state.value}: "
                f"{chapter_id}"
            )
        chapters[chapter_id] = {"fingerprint": result.actual_fingerprint}

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    payload = json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    try:
        temporary.write_text(payload, encoding="utf-8", errors="strict", newline="\n")
        temporary.replace(path)
    except OSError as exc:
        raise BuildError(f"Falha ao escrever estado de revisão: {path.name}") from exc
