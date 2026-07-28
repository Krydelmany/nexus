from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path
from typing import Iterable

from .models import (
    BuildError,
    CheckResult,
    CheckStatus,
    ExclusionRecord,
    FileRecord,
    GeneratedSource,
    GitSnapshot,
)


_OWNER = "nexus-notebooklm-pack"
_SCHEMA = 1
_WINDOWS_HOME_RE = re.compile(
    r"(?i)(?:[A-Z]:[/\\]+Users[/\\]+[^/\\\r\n]+)"
)
_POSIX_HOME_RE = re.compile(r"/(?:home|Users)/[^/\s]+")


def _ordered(values: Iterable[str]) -> tuple[str, ...]:
    return tuple(
        sorted(
            {value.replace("\\", "/") for value in values},
            key=lambda value: (value.casefold(), value),
        )
    )


def _feed(digest: object, label: str, values: Iterable[str]) -> None:
    update = getattr(digest, "update")
    update(label.encode("utf-8"))
    update(b"\0")
    for value in _ordered(values):
        update(value.encode("utf-8"))
        update(b"\0")


def compute_build_id(snapshot: GitSnapshot) -> str:
    digest = hashlib.sha256()
    _feed(digest, "tracked", snapshot.tracked_files)
    _feed(digest, "modified", snapshot.modified_files)
    _feed(digest, "deleted", snapshot.deleted_files)
    _feed(digest, "untracked-relevant", snapshot.untracked_relevant)
    _feed(digest, "untracked-excluded", snapshot.untracked_excluded)
    for path in _ordered(snapshot.deleted_files):
        digest.update(path.encode("utf-8"))
        digest.update(b"\0DELETED\0")
    for path in _ordered(snapshot.untracked_excluded):
        digest.update(path.encode("utf-8"))
        digest.update(b"\0EXCLUDED\0")
    for path, file_hash in sorted(
        (
            (path.replace("\\", "/"), file_hash)
            for path, file_hash in snapshot.file_hashes.items()
        ),
        key=lambda item: (item[0].casefold(), item[0]),
    ):
        digest.update(path.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_hash.encode("ascii"))
        digest.update(b"\0")
    digest.update(b"dirty\0" if snapshot.dirty else b"clean\0")
    short_head = snapshot.head[:12] or "no-head"
    state = "dirty" if snapshot.dirty else "clean"
    return f"{short_head}-{digest.hexdigest()[:12]}-{state}"


def _check_payload(check: CheckResult) -> dict[str, object]:
    return {
        "command": list(check.command),
        "cwd": check.cwd,
        "duration_ms": check.duration_ms,
        "exit_code": check.exit_code,
        "name": check.name,
        "status": check.status.value,
        "summary": check.summary,
    }


def _sanitize_text(value: str, repo_root: Path) -> str:
    sanitized = value.replace(str(repo_root), "<REPO_ROOT>")
    sanitized = sanitized.replace(str(Path.home()), "<USER_HOME>")
    sanitized = _WINDOWS_HOME_RE.sub("<USER_HOME>", sanitized)
    return _POSIX_HOME_RE.sub("<USER_HOME>", sanitized)


def _sanitize(value: object, repo_root: Path) -> object:
    if isinstance(value, str):
        return _sanitize_text(value, repo_root)
    if isinstance(value, dict):
        return {
            str(_sanitize(key, repo_root)): _sanitize(item, repo_root)
            for key, item in value.items()
        }
    if isinstance(value, (tuple, list)):
        return [_sanitize(item, repo_root) for item in value]
    return value


def build_manifest(
    snapshot: GitSnapshot,
    records: tuple[FileRecord, ...],
    exclusions: tuple[ExclusionRecord, ...],
    sources: tuple[GeneratedSource, ...],
    checks: tuple[CheckResult, ...],
    conflicts: tuple[dict[str, object], ...],
) -> dict[str, object]:
    upload_hashes = {
        source.name: hashlib.sha256(source.content.encode("utf-8")).hexdigest()
        for source in sources
    }
    coverage_by_path: dict[str, dict[str, object]] = {}
    for record in records:
        coverage_by_path[record.path.replace("\\", "/")] = {
            "dossier": record.dossier,
            "path": record.path.replace("\\", "/"),
            "status": "included",
        }
    for exclusion in exclusions:
        coverage_by_path[exclusion.path.replace("\\", "/")] = {
            "path": exclusion.path.replace("\\", "/"),
            "pattern": exclusion.pattern.replace("\\", "/"),
            "reason": exclusion.reason,
            "status": "excluded",
        }
    for path in snapshot.deleted_files:
        normalized = path.replace("\\", "/")
        coverage_by_path.setdefault(
            normalized, {"path": normalized, "status": "deleted"}
        )
    for path in snapshot.untracked_relevant:
        normalized = path.replace("\\", "/")
        coverage_by_path.setdefault(
            normalized, {"path": normalized, "status": "unclassified"}
        )
    manifest = {
        "owner": _OWNER,
        "schema": _SCHEMA,
        "version": 1,
        "build_id": compute_build_id(snapshot),
        "repository_root": "<REPO_ROOT>",
        "git": {
            "branch": snapshot.branch,
            "dirty": snapshot.dirty,
            "head": snapshot.head,
            "tracked_files": list(_ordered(snapshot.tracked_files)),
            "modified_files": list(_ordered(snapshot.modified_files)),
            "deleted_files": list(_ordered(snapshot.deleted_files)),
            "untracked_relevant": list(_ordered(snapshot.untracked_relevant)),
            "untracked_excluded": list(_ordered(snapshot.untracked_excluded)),
            "file_hashes": {
                path: snapshot.file_hashes[path]
                for path in _ordered(snapshot.file_hashes)
            },
        },
        "files": [
            {
                "dossier": record.dossier,
                "language": record.language,
                "path": record.path.replace("\\", "/"),
                "sha256": record.sha256,
                "size_bytes": record.size_bytes,
                "subsystem": record.subsystem,
                "tracked": record.tracked,
            }
            for record in sorted(
                records, key=lambda item: (item.path.casefold(), item.path)
            )
        ],
        "exclusions": [
            {
                "path": exclusion.path.replace("\\", "/"),
                "pattern": exclusion.pattern.replace("\\", "/"),
                "reason": exclusion.reason,
                "tracked": exclusion.tracked,
            }
            for exclusion in sorted(
                exclusions, key=lambda item: (item.path.casefold(), item.path)
            )
        ],
        "sources": [
            {
                "name": source.name,
                "sha256": upload_hashes[source.name],
                "size_bytes": len(source.content.encode("utf-8")),
                "source_ids": list(source.source_ids),
                "word_count": len(source.content.split()),
            }
            for source in sources
        ],
        "upload_hashes": upload_hashes,
        "checks": [_check_payload(check) for check in checks],
        "conflicts": list(conflicts),
        "coverage_paths": [
            coverage_by_path[path]
            for path in sorted(
                coverage_by_path, key=lambda value: (value.casefold(), value)
            )
        ],
    }
    sanitized = _sanitize(manifest, snapshot.root)
    assert isinstance(sanitized, dict)
    return sanitized


def _string_map(payload: object) -> dict[str, str]:
    if not isinstance(payload, dict):
        return {}
    return {
        str(key): str(value)
        for key, value in payload.items()
        if isinstance(key, str) and isinstance(value, str)
    }


def diff_manifests(
    previous: dict[str, object] | None,
    current: dict[str, object],
) -> dict[str, object]:
    previous_git = previous.get("git") if previous else None
    current_git = current.get("git")
    before = (
        _string_map(previous_git.get("file_hashes"))
        if isinstance(previous_git, dict)
        else {}
    )
    after = (
        _string_map(current_git.get("file_hashes"))
        if isinstance(current_git, dict)
        else {}
    )
    before_names = set(before)
    after_names = set(after)
    added = sorted(after_names - before_names, key=lambda value: (value.casefold(), value))
    removed = sorted(before_names - after_names, key=lambda value: (value.casefold(), value))
    changed = sorted(
        (
            name
            for name in before_names & after_names
            if before[name] != after[name]
        ),
        key=lambda value: (value.casefold(), value),
    )
    before_sources = _string_map(previous.get("upload_hashes")) if previous else {}
    after_sources = _string_map(current.get("upload_hashes"))
    before_source_names = set(before_sources)
    after_source_names = set(after_sources)
    source_added = sorted(
        after_source_names - before_source_names,
        key=lambda value: (value.casefold(), value),
    )
    source_removed = sorted(
        before_source_names - after_source_names,
        key=lambda value: (value.casefold(), value),
    )
    source_changed = sorted(
        (
            name
            for name in before_source_names & after_source_names
            if before_sources[name] != after_sources[name]
        ),
        key=lambda value: (value.casefold(), value),
    )
    affected = sorted(
        {
            name.partition("_")[0]
            for name in (*source_added, *source_removed, *source_changed)
            if name
        },
        key=lambda value: (value.casefold(), value),
    )
    return {
        "previous_build_id": previous.get("build_id") if previous else None,
        "current_build_id": current.get("build_id"),
        "added": added,
        "removed": removed,
        "changed": changed,
        "affected_chapters": affected,
        "source_added": source_added,
        "source_removed": source_removed,
        "source_changed": source_changed,
    }


def _json_text(payload: object) -> str:
    return json.dumps(
        payload, ensure_ascii=False, indent=2, sort_keys=True
    ) + "\n"


def _reject_symlink_components(path: Path) -> None:
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for component in absolute.parts[1:]:
        current /= component
        try:
            metadata = current.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise BuildError("Falha ao validar caminho de relatório") from exc
        if stat.S_ISLNK(metadata.st_mode):
            raise BuildError("Caminho de relatório não pode ser simbólico")


def _strict_descendant(boundary: Path, target: Path) -> tuple[Path, Path]:
    absolute_boundary = Path(os.path.abspath(boundary))
    absolute_target = Path(os.path.abspath(target))
    _reject_symlink_components(absolute_boundary)
    try:
        absolute_target.relative_to(absolute_boundary)
    except ValueError as exc:
        raise BuildError("Relatório fora do candidato") from exc
    if absolute_target == absolute_boundary:
        raise BuildError("Relatório exige descendente estrito")
    _reject_symlink_components(absolute_target.parent)
    try:
        resolved_boundary = absolute_boundary.resolve(strict=True)
        resolved_parent = absolute_target.parent.resolve(strict=True)
        resolved_parent.relative_to(resolved_boundary)
    except (OSError, ValueError) as exc:
        raise BuildError("Relatório fora do candidato") from exc
    return absolute_boundary, absolute_target


def ensure_safe_directory(boundary: Path, directory: Path) -> Path:
    _, safe_directory = _strict_descendant(boundary, directory)
    try:
        metadata = safe_directory.lstat()
    except FileNotFoundError:
        try:
            safe_directory.mkdir()
        except OSError as exc:
            raise BuildError("Falha ao criar diretório de relatório") from exc
        _, safe_directory = _strict_descendant(boundary, safe_directory)
        try:
            metadata = safe_directory.lstat()
        except OSError as exc:
            raise BuildError("Falha ao validar diretório de relatório") from exc
    except OSError as exc:
        raise BuildError("Falha ao validar diretório de relatório") from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise BuildError("Diretório de relatório inválido")
    return safe_directory


def write_text_safely(boundary: Path, path: Path, content: str) -> None:
    _, safe_path = _strict_descendant(boundary, path)
    encoded = content.encode("utf-8", errors="strict")
    flags = os.O_WRONLY
    try:
        before = safe_path.lstat()
    except FileNotFoundError:
        before = None
        flags |= os.O_CREAT | os.O_EXCL
    except OSError as exc:
        raise BuildError("Falha ao validar arquivo de relatório") from exc
    if before is not None:
        if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
            raise BuildError("Arquivo de relatório inválido")
        flags |= getattr(os, "O_NOFOLLOW", 0)

    descriptor: int | None = None
    try:
        descriptor = os.open(safe_path, flags, 0o600)
        _strict_descendant(boundary, safe_path)
        after_path = safe_path.lstat()
        after_open = os.fstat(descriptor)
        if (
            stat.S_ISLNK(after_path.st_mode)
            or not stat.S_ISREG(after_path.st_mode)
            or not stat.S_ISREG(after_open.st_mode)
            or (after_path.st_dev, after_path.st_ino)
            != (after_open.st_dev, after_open.st_ino)
        ):
            raise BuildError("Arquivo de relatório mudou durante a escrita")
        os.ftruncate(descriptor, 0)
        offset = 0
        while offset < len(encoded):
            written = os.write(descriptor, encoded[offset:])
            if written <= 0:
                raise OSError("escrita incompleta")
            offset += written
    except BuildError:
        raise
    except OSError as exc:
        raise BuildError("Falha ao escrever arquivo de relatório") from exc
    finally:
        if descriptor is not None:
            os.close(descriptor)


def _outcome(checks: object) -> str:
    if not isinstance(checks, list):
        return "FAIL"
    allowed = {
        CheckStatus.PASS.value,
        CheckStatus.NOT_APPLICABLE.value,
        CheckStatus.NOT_VERIFIED_EXTERNAL.value,
    }
    return "PASS" if all(
        isinstance(item, dict) and item.get("status") in allowed
        for item in checks
    ) else "FAIL"


def write_reports(
    candidate: Path,
    manifest: dict[str, object],
    changes: dict[str, object],
) -> None:
    _reject_symlink_components(candidate)
    reports = candidate / "reports"
    reports = ensure_safe_directory(candidate, reports)
    manifest = _sanitize(manifest, Path("<REPO_ROOT>"))
    changes = _sanitize(changes, Path("<REPO_ROOT>"))
    assert isinstance(manifest, dict)
    assert isinstance(changes, dict)
    checks = manifest.get("checks", [])
    outcome = _outcome(checks)
    git = manifest.get("git") if isinstance(manifest.get("git"), dict) else {}
    assert isinstance(git, dict)
    changed_areas = changes.get("affected_chapters", [])
    summary = [
        "# Resumo do pacote NotebookLM\n",
        "\n",
        f"- Resultado: `{outcome}`\n",
        f"- Build: `{manifest.get('build_id', '')}`\n",
        f"- HEAD: `{git.get('head', '')}`\n",
        f"- Branch: `{git.get('branch', '')}`\n",
        f"- Worktree: `{'dirty' if git.get('dirty') else 'clean'}`\n",
        f"- Fontes físicas: `{len(manifest.get('sources', [])) if isinstance(manifest.get('sources'), list) else 0}`\n",
        "\n",
        "## Verificações\n",
        "\n",
    ]
    for check in checks if isinstance(checks, list) else []:
        if isinstance(check, dict):
            summary.append(
                f"- `{check.get('name', '')}`: `{check.get('status', '')}`\n"
            )
    summary.extend(("\n", "## Áreas alteradas\n", "\n"))
    if isinstance(changed_areas, list) and changed_areas:
        summary.extend(f"- `{area}`\n" for area in changed_areas)
    else:
        summary.append("- Nenhuma fonte alterada em relação ao pacote anterior.\n")
    summary.extend(
        (
            "\n",
            "## Upload\n",
            "\n",
            "Envie todos os arquivos de `current/upload/` ao notebook privado e substitua integralmente o conjunto anterior.\n",
        )
    )

    source_rows = manifest.get("sources", [])
    files = manifest.get("files", [])
    exclusions = manifest.get("exclusions", [])
    coverage = {
        "files": files if isinstance(files, list) else [],
        "exclusions": exclusions if isinstance(exclusions, list) else [],
        "paths": (
            manifest.get("coverage_paths")
            if isinstance(manifest.get("coverage_paths"), list)
            else []
        ),
        "sources": source_rows if isinstance(source_rows, list) else [],
    }
    conflict_rows = manifest.get("conflicts", [])
    conflicts_md = ["# Conflitos conhecidos\n", "\n"]
    if isinstance(conflict_rows, list) and conflict_rows:
        for conflict in conflict_rows:
            if not isinstance(conflict, dict):
                continue
            conflicts_md.extend(
                (
                    f"## {conflict.get('id', 'sem-id')}\n",
                    "\n",
                    f"- Status: `{conflict.get('status', '')}`\n",
                    f"- Decisão: {conflict.get('decision', '')}\n",
                    f"- Evidência escolhida: `{conflict.get('evidence', '')}`\n",
                    "\n",
                )
            )
    else:
        conflicts_md.append("- Nenhum conflito aberto registrado.\n")

    exclusion_md = ["# Exclusões\n", "\n", "| Caminho | Regra | Justificativa |\n", "|---|---|---|\n"]
    for item in exclusions if isinstance(exclusions, list) else []:
        if isinstance(item, dict):
            exclusion_md.append(
                f"| `{item.get('path', '')}` | `{item.get('pattern', '')}` | {item.get('reason', '')} |\n"
            )

    changes_md = [
        "# Mudanças desde o pacote anterior\n",
        "\n",
        f"- Build anterior: `{changes.get('previous_build_id') or 'nenhum'}`\n",
        f"- Build atual: `{changes.get('current_build_id') or ''}`\n",
    ]
    for key, title in (
        ("added", "Adicionados"),
        ("removed", "Removidos"),
        ("changed", "Alterados"),
        ("affected_chapters", "Capítulos afetados"),
    ):
        changes_md.extend(("\n", f"## {title}\n", "\n"))
        values = changes.get(key)
        if isinstance(values, list) and values:
            changes_md.extend(f"- `{value}`\n" for value in values)
        else:
            changes_md.append("- Nenhum.\n")

    write_text_safely(candidate, reports / "RESUMO.md", "".join(summary))
    write_text_safely(candidate, reports / "manifest.json", _json_text(manifest))
    write_text_safely(candidate, reports / "changes.md", "".join(changes_md))
    write_text_safely(candidate, reports / "coverage.json", _json_text(coverage))
    write_text_safely(candidate, reports / "conflicts.md", "".join(conflicts_md))
    write_text_safely(candidate, reports / "exclusions.md", "".join(exclusion_md))
    write_text_safely(
        candidate,
        reports / "verification.json",
        _json_text({"checks": checks if isinstance(checks, list) else []}),
    )
