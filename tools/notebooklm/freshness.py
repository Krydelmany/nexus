from __future__ import annotations

import hashlib
import json
import os
import stat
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
    return root.joinpath(*literal_parts)


def _validate_root(root: Path) -> Path:
    absolute_root = Path(os.path.abspath(root))
    current = Path(absolute_root.anchor)
    try:
        metadata = current.lstat()
    except OSError as exc:
        raise BuildError(f"Raiz de freshness inválida: {absolute_root}") from exc
    if stat.S_ISLNK(metadata.st_mode):
        raise BuildError(f"Raiz de freshness contém link simbólico: {current}")
    if not stat.S_ISDIR(metadata.st_mode):
        raise BuildError(f"Raiz de freshness não é diretório: {absolute_root}")
    for component in absolute_root.parts[1:]:
        current /= component
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise BuildError(f"Raiz de freshness inválida: {absolute_root}") from exc
        if stat.S_ISLNK(metadata.st_mode):
            raise BuildError(f"Raiz de freshness contém link simbólico: {current}")
        if not stat.S_ISDIR(metadata.st_mode):
            raise BuildError(f"Raiz de freshness não é diretório: {absolute_root}")
    return absolute_root


def _validated_dependency_path(
    root: Path,
    logical_path: str,
) -> tuple[Path, os.stat_result] | None:
    current = root
    parts = PurePosixPath(logical_path).parts
    for index, component in enumerate(parts):
        current /= component
        try:
            metadata = current.lstat()
        except OSError:
            return None
        if stat.S_ISLNK(metadata.st_mode):
            return None
        if index < len(parts) - 1 and not stat.S_ISDIR(metadata.st_mode):
            return None
    return current, metadata


def _relative_file_paths(root: Path, search_root: Path) -> tuple[str, ...]:
    if search_root == root:
        validated_search_root = (root, root.lstat())
    else:
        try:
            logical_search_root = search_root.relative_to(root).as_posix()
        except ValueError as exc:
            raise BuildError("Glob fora da raiz de freshness") from exc
        validated_search_root = _validated_dependency_path(root, logical_search_root)
    if validated_search_root is None:
        return ()
    search_root, metadata = validated_search_root
    if stat.S_ISREG(metadata.st_mode):
        return (search_root.relative_to(root).as_posix(),)
    if not stat.S_ISDIR(metadata.st_mode):
        return ()

    files: list[str] = []
    pending = [search_root]
    while pending:
        directory = pending.pop()
        try:
            children = tuple(directory.iterdir())
        except OSError as exc:
            raise BuildError("Falha ao enumerar dependências") from exc
        for candidate in children:
            try:
                candidate_metadata = candidate.lstat()
            except OSError as exc:
                raise BuildError("Falha ao enumerar dependências") from exc
            if stat.S_ISLNK(candidate_metadata.st_mode):
                continue
            if stat.S_ISDIR(candidate_metadata.st_mode):
                pending.append(candidate)
            elif stat.S_ISREG(candidate_metadata.st_mode):
                files.append(candidate.relative_to(root).as_posix())
    return _sort_paths(files)


def _resolve_dependencies(root: Path, dependencies: tuple[str, ...]) -> _DependencySet:
    root = _validate_root(root)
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
            validated = _validated_dependency_path(root, declaration)
            matches = (
                (declaration,)
                if validated is not None
                and stat.S_ISREG(validated[1].st_mode)
                else ()
            )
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
    validated = _validated_dependency_path(root, logical_path)
    if validated is None or not stat.S_ISREG(validated[1].st_mode):
        raise BuildError(f"Dependência ausente: {logical_path}")
    path = validated[0]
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
