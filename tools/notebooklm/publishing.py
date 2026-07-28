from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
from pathlib import Path

from .models import BuildError
from .security import SecurityFinding


_OWNER = "nexus-notebooklm-pack"
_SCHEMA = 1
_ROOT_MARKER = ".nexus-notebooklm-root.json"
_BUILD_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$")
_REPO_ROOT = Path(__file__).resolve().parents[2]


def _json_text(payload: object) -> str:
    return json.dumps(
        payload, ensure_ascii=False, indent=2, sort_keys=True
    ) + "\n"


def _absolute(path: Path) -> Path:
    return Path(os.path.abspath(path))


def _reject_symlink_components(path: Path) -> None:
    absolute = _absolute(path)
    current = Path(absolute.anchor)
    for component in absolute.parts[1:]:
        current /= component
        try:
            metadata = current.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise BuildError("Falha ao validar caminho de publicação") from exc
        if stat.S_ISLNK(metadata.st_mode):
            raise BuildError(f"Caminho simbólico não permitido: {current.name}")


def _resolved(path: Path) -> Path:
    try:
        return path.resolve(strict=False)
    except OSError as exc:
        raise BuildError("Falha ao resolver caminho de publicação") from exc


def _same_path(first: Path, second: Path) -> bool:
    return os.path.normcase(str(_resolved(first))) == os.path.normcase(
        str(_resolved(second))
    )


def _validate_build_id(build_id: str) -> None:
    if not _BUILD_ID_RE.fullmatch(build_id):
        raise BuildError("Build id inválido para publicação")


def _validate_output_location(output_root: Path) -> Path:
    absolute = _absolute(output_root)
    _reject_symlink_components(absolute)
    resolved = _resolved(absolute)
    home = Path.home()
    forbidden = {
        _resolved(home),
        _resolved(home / "Documents"),
        _resolved(_REPO_ROOT),
        _resolved(Path(resolved.anchor)),
    }
    if resolved in forbidden:
        raise BuildError("Destino de saída perigoso")
    return absolute


def _strict_descendant(output_root: Path, target: Path) -> Path:
    root = _validate_output_location(output_root)
    absolute_target = _absolute(target)
    try:
        absolute_target.relative_to(root)
    except ValueError as exc:
        raise BuildError("Mutação fora do destino do gerador") from exc
    if absolute_target == root:
        raise BuildError("Mutação exige descendente estrito do destino")
    _reject_symlink_components(absolute_target)
    resolved_root = _resolved(root)
    resolved_target = _resolved(absolute_target)
    try:
        resolved_target.relative_to(resolved_root)
    except ValueError as exc:
        raise BuildError("Mutação fora do destino do gerador") from exc
    if resolved_target == resolved_root:
        raise BuildError("Mutação exige descendente estrito do destino")
    return absolute_target


def _read_json(path: Path, *, label: str) -> dict[str, object]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8", errors="strict"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BuildError(f"{label} inválido") from exc
    if not isinstance(payload, dict):
        raise BuildError(f"{label} inválido")
    return payload


def _valid_owner(payload: dict[str, object]) -> bool:
    return payload.get("owner") == _OWNER and payload.get("schema") == _SCHEMA


def _validate_current(output_root: Path) -> dict[str, object] | None:
    current = _strict_descendant(output_root, output_root / "current")
    if not current.exists():
        return None
    if not current.is_dir():
        raise BuildError("current inválido")
    manifest_path = _strict_descendant(
        output_root, current / "reports" / "manifest.json"
    )
    manifest = _read_json(manifest_path, label="Manifesto de current")
    build_id = manifest.get("build_id")
    if not _valid_owner(manifest) or not isinstance(build_id, str) or not build_id:
        raise BuildError("current não pertence ao gerador")
    return manifest


def ensure_output_root(output_root: Path) -> None:
    root = _validate_output_location(output_root)
    if root.exists() and not root.is_dir():
        raise BuildError("Destino de saída não é diretório")
    if not root.exists():
        parent = root.parent
        _reject_symlink_components(parent)
        try:
            root.mkdir(parents=True)
        except OSError as exc:
            raise BuildError("Falha ao criar destino de saída") from exc

    marker = _strict_descendant(root, root / _ROOT_MARKER)
    entries = tuple(root.iterdir())
    if not entries:
        try:
            marker.write_text(
                _json_text({"owner": _OWNER, "schema": _SCHEMA}),
                encoding="utf-8",
                errors="strict",
                newline="\n",
            )
        except OSError as exc:
            raise BuildError("Falha ao marcar destino de saída") from exc
        return
    if not marker.is_file() or marker.is_symlink():
        raise BuildError("Destino não pertence ao gerador")
    payload = _read_json(marker, label="Marcador do destino")
    if payload != {"owner": _OWNER, "schema": _SCHEMA}:
        raise BuildError("Destino não pertence ao gerador")


def prepare_candidate(output_root: Path, build_id: str) -> Path:
    _validate_build_id(build_id)
    ensure_output_root(output_root)
    _validate_current(output_root)
    staging = _strict_descendant(output_root, output_root / ".staging")
    candidate = _strict_descendant(output_root, staging / build_id)
    if candidate.exists():
        raise BuildError("Candidato já existe")
    try:
        staging.mkdir(parents=True, exist_ok=True)
        _strict_descendant(output_root, staging)
        candidate.mkdir()
    except OSError as exc:
        raise BuildError("Falha ao preparar candidato") from exc
    return candidate


def _manifest(package: Path, output_root: Path) -> dict[str, object]:
    manifest_path = _strict_descendant(
        output_root, package / "reports" / "manifest.json"
    )
    manifest = _read_json(manifest_path, label="Manifesto do pacote")
    if not _valid_owner(manifest) or not isinstance(manifest.get("build_id"), str):
        raise BuildError("Pacote não pertence ao gerador")
    return manifest


def read_current_manifest(output_root: Path) -> dict[str, object] | None:
    ensure_output_root(output_root)
    return _validate_current(output_root)


def guard_output_path(output_root: Path, target: Path) -> Path:
    ensure_output_root(output_root)
    return _strict_descendant(output_root, target)


def _actual_upload_hashes(package: Path, output_root: Path) -> dict[str, str]:
    upload = _strict_descendant(output_root, package / "upload")
    if not upload.exists():
        return {}
    if not upload.is_dir():
        raise BuildError("Upload do pacote inválido")
    hashes: dict[str, str] = {}
    for path in sorted(upload.iterdir(), key=lambda item: (item.name.casefold(), item.name)):
        _strict_descendant(output_root, path)
        if path.is_symlink() or not path.is_file():
            raise BuildError("Upload contém entrada inválida")
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def _declared_hashes(manifest: dict[str, object]) -> dict[str, str]:
    raw = manifest.get("upload_hashes")
    if not isinstance(raw, dict) or not all(
        isinstance(key, str) and isinstance(value, str)
        for key, value in raw.items()
    ):
        raise BuildError("Hashes de upload inválidos")
    return dict(raw)


def _remove_owned_candidate(output_root: Path, candidate: Path) -> None:
    safe_candidate = _strict_descendant(output_root, candidate)
    expected_staging = _strict_descendant(output_root, output_root / ".staging")
    if safe_candidate.parent != expected_staging:
        raise BuildError("Candidato fora de staging")
    try:
        shutil.rmtree(safe_candidate)
    except OSError as exc:
        raise BuildError("Falha ao remover candidato do gerador") from exc


def _candidate_in_staging(output_root: Path, candidate: Path) -> Path:
    safe_candidate = _strict_descendant(output_root, candidate)
    staging = _strict_descendant(output_root, output_root / ".staging")
    if safe_candidate.parent != staging:
        raise BuildError("Candidato fora de staging")
    return safe_candidate


def publish_success(
    output_root: Path,
    candidate: Path,
    build_id: str,
    previous_build_id: str | None,
) -> Path:
    _validate_build_id(build_id)
    ensure_output_root(output_root)
    safe_candidate = _candidate_in_staging(output_root, candidate)
    candidate_manifest = _manifest(safe_candidate, output_root)
    if candidate_manifest.get("build_id") != build_id:
        raise BuildError("Build id do candidato não confere")
    current = _strict_descendant(output_root, output_root / "current")
    current_manifest = _validate_current(output_root)

    if current_manifest is not None:
        current_build_id = str(current_manifest["build_id"])
        if previous_build_id != current_build_id:
            raise BuildError("current mudou durante a publicação")
        if current_build_id == build_id:
            candidate_hashes = _declared_hashes(candidate_manifest)
            current_hashes = _declared_hashes(current_manifest)
            if (
                candidate_hashes == current_hashes
                and _actual_upload_hashes(safe_candidate, output_root)
                == candidate_hashes
                and _actual_upload_hashes(current, output_root) == current_hashes
            ):
                _remove_owned_candidate(output_root, safe_candidate)
                return current
            raise BuildError("colisão de build id com conteúdo diferente")
    elif previous_build_id is not None:
        raise BuildError("Build anterior informado sem current")

    archived: Path | None = None
    if current_manifest is not None:
        archive_root = _strict_descendant(output_root, output_root / "archive")
        archived = _strict_descendant(output_root, archive_root / str(previous_build_id))
        if archived.exists():
            raise BuildError("Arquivo de histórico já existe")
        try:
            archive_root.mkdir(parents=True, exist_ok=True)
            _strict_descendant(output_root, archive_root)
            current.replace(archived)
        except OSError as exc:
            raise BuildError("Falha ao arquivar current") from exc

    try:
        _strict_descendant(output_root, safe_candidate)
        safe_candidate.replace(current)
    except OSError as exc:
        if archived is not None and archived.exists() and not current.exists():
            try:
                _strict_descendant(output_root, archived)
                archived.replace(current)
            except OSError as rollback_exc:
                raise BuildError(
                    "Falha ao promover candidato e ao restaurar current"
                ) from rollback_exc
        raise BuildError("Falha ao promover candidato; current restaurado") from exc
    return current


def _write_security_failure(
    failed: Path,
    build_id: str,
    findings: tuple[SecurityFinding, ...],
) -> None:
    reports = failed / "reports"
    reports.mkdir()
    safe_findings = [
        {
            "line": finding.line,
            "message": finding.message,
            "rule": finding.rule,
            "source": finding.source,
        }
        for finding in findings
    ]
    summary = [
        "# Falha do pacote NotebookLM\n",
        "\n",
        "- Resultado: `FAIL`\n",
        f"- Build: `{build_id}`\n",
        "- Motivo: pacote bloqueado pelo scanner de segurança.\n",
        "\n",
        "## Achados sanitizados\n",
        "\n",
    ]
    summary.extend(
        f"- `{item['source']}:{item['line']}` — `{item['rule']}` — {item['message']}\n"
        for item in safe_findings
    )
    (reports / "RESUMO.md").write_text(
        "".join(summary), encoding="utf-8", errors="strict", newline="\n"
    )
    (reports / "security.json").write_text(
        _json_text({"findings": safe_findings}),
        encoding="utf-8",
        errors="strict",
        newline="\n",
    )


def publish_failure(
    output_root: Path,
    candidate: Path,
    build_id: str,
    *,
    security_findings: tuple[SecurityFinding, ...] = (),
) -> Path:
    _validate_build_id(build_id)
    ensure_output_root(output_root)
    _validate_current(output_root)
    safe_candidate = _candidate_in_staging(output_root, candidate)
    failed_root = _strict_descendant(output_root, output_root / "failed")
    failed = _strict_descendant(output_root, failed_root / build_id)
    if failed.exists():
        raise BuildError("Diretório de falha já existe")
    try:
        failed_root.mkdir(parents=True, exist_ok=True)
        _strict_descendant(output_root, failed_root)
        if security_findings:
            _remove_owned_candidate(output_root, safe_candidate)
            failed.mkdir()
            _write_security_failure(failed, build_id, security_findings)
        else:
            safe_candidate.replace(failed)
            reports = failed / "reports"
            reports.mkdir(parents=True, exist_ok=True)
            summary = reports / "RESUMO.md"
            if not summary.exists():
                summary.write_text(
                    "# Falha do pacote NotebookLM\n\n"
                    "- Resultado: `FAIL`\n"
                    f"- Build: `{build_id}`\n",
                    encoding="utf-8",
                    errors="strict",
                    newline="\n",
                )
    except OSError as exc:
        raise BuildError("Falha ao preservar candidato") from exc
    return failed
