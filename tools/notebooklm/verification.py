from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

from .models import CheckResult, CheckStatus, PackConfig


_MAX_SUMMARY_LINES = 80
_MAX_SUMMARY_CHARS = 12_000
_FORCED_EMPTY_ENV = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "NEXUS_API_TOKEN")
_REMOVED_ENV_SUFFIXES = ("_TOKEN", "_SECRET", "_PASSWORD", "_WEBHOOK_URL")
_EXTERNAL_BOUNDARIES = (
    "Gemini real",
    "Raspberry Pi",
    "SMTC",
    "webhooks/apps",
    "dispositivo físico de toque",
)


def _path_variants(path: Path) -> tuple[str, ...]:
    resolved = path.resolve(strict=False)
    values = {str(resolved), resolved.as_posix()}
    return tuple(sorted((value for value in values if value), key=len, reverse=True))


def _sanitize(value: str, repo_root: Path) -> str:
    sanitized = value
    for raw in _path_variants(repo_root):
        sanitized = sanitized.replace(raw, "<REPO_ROOT>")
    for raw in _path_variants(Path.home()):
        sanitized = sanitized.replace(raw, "<USER_HOME>")
    return sanitized


def _safe_environment() -> dict[str, str]:
    environment = dict(os.environ)
    for key in tuple(environment):
        normalized = key.upper()
        if normalized.endswith(_REMOVED_ENV_SUFFIXES):
            del environment[key]
    for key in _FORCED_EMPTY_ENV:
        environment[key] = ""
    return environment


def _summary(output: bytes | str | None, repo_root: Path) -> str:
    if isinstance(output, bytes):
        text = output.decode("utf-8", errors="replace")
    else:
        text = output or ""
    lines = [line for line in text.splitlines() if line.strip()][-_MAX_SUMMARY_LINES:]
    return _sanitize("\n".join(lines)[-_MAX_SUMMARY_CHARS:], repo_root)


def resolve_backend_python(repo_root: Path) -> Path:
    relative = (
        Path("services/nexus-core/.venv/Scripts/python.exe")
        if os.name == "nt"
        else Path("services/nexus-core/.venv/bin/python")
    )
    interpreter = repo_root / relative
    if not interpreter.is_file():
        raise FileNotFoundError(f"Interpretador do backend ausente: {interpreter}")
    return interpreter


def run_check(
    *,
    name: str,
    command: tuple[str, ...],
    cwd: Path,
    repo_root: Path,
    timeout_s: int = 900,
) -> CheckResult:
    execution_command = tuple(command)
    execution_cwd = cwd
    started = time.perf_counter_ns()
    try:
        completed = subprocess.run(
            execution_command,
            cwd=execution_cwd,
            env=_safe_environment(),
            shell=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired as exc:
        duration_ms = (time.perf_counter_ns() - started) // 1_000_000
        detail = _summary(exc.output, repo_root)
        message = f"Tempo excedido após {timeout_s}s"
        if detail:
            message = f"{message}\n{detail}"
        return CheckResult(
            name=name,
            command=tuple(_sanitize(part, repo_root) for part in execution_command),
            cwd=_sanitize(str(execution_cwd), repo_root),
            status=CheckStatus.FAIL,
            exit_code=None,
            summary=message[-_MAX_SUMMARY_CHARS:],
            duration_ms=duration_ms,
        )
    except OSError as exc:
        duration_ms = (time.perf_counter_ns() - started) // 1_000_000
        return CheckResult(
            name=name,
            command=tuple(_sanitize(part, repo_root) for part in execution_command),
            cwd=_sanitize(str(execution_cwd), repo_root),
            status=CheckStatus.FAIL,
            exit_code=None,
            summary=_sanitize(f"Falha ao iniciar verificação: {exc}", repo_root),
            duration_ms=duration_ms,
        )

    duration_ms = (time.perf_counter_ns() - started) // 1_000_000
    return CheckResult(
        name=name,
        command=tuple(_sanitize(part, repo_root) for part in execution_command),
        cwd=_sanitize(str(execution_cwd), repo_root),
        status=CheckStatus.PASS if completed.returncode == 0 else CheckStatus.FAIL,
        exit_code=completed.returncode,
        summary=_summary(completed.stdout, repo_root),
        duration_ms=duration_ms,
    )


def _not_run_check(name: str, command: tuple[str, ...], cwd: Path, repo_root: Path) -> CheckResult:
    return CheckResult(
        name=name,
        command=tuple(_sanitize(part, repo_root) for part in command),
        cwd=_sanitize(str(cwd), repo_root),
        status=CheckStatus.NOT_RUN,
        exit_code=None,
        summary="Não executado por --skip-project-checks; candidato não pode ser promovido.",
        duration_ms=0,
    )


def _missing_backend_check(name: str, command: tuple[str, ...], cwd: Path, repo_root: Path) -> CheckResult:
    return CheckResult(
        name=name,
        command=tuple(_sanitize(part, repo_root) for part in command),
        cwd=_sanitize(str(cwd), repo_root),
        status=CheckStatus.FAIL,
        exit_code=None,
        summary="Interpretador obrigatório do backend não encontrado.",
        duration_ms=0,
    )


def run_project_checks(
    repo_root: Path, config: PackConfig, *, skip: bool = False
) -> tuple[CheckResult, ...]:
    results: list[CheckResult] = []
    for configured in config.verification_commands:
        name = str(configured["name"])
        raw_command = tuple(str(item) for item in configured["command"])
        cwd = repo_root / str(configured["cwd"])
        if "{BACKEND_PYTHON}" in raw_command:
            try:
                backend_python = resolve_backend_python(repo_root)
            except FileNotFoundError:
                if skip:
                    results.append(_not_run_check(name, raw_command, cwd, repo_root))
                else:
                    results.append(_missing_backend_check(name, raw_command, cwd, repo_root))
                continue
            command = tuple(
                str(backend_python) if part == "{BACKEND_PYTHON}" else part
                for part in raw_command
            )
        else:
            command = raw_command
        if skip:
            results.append(_not_run_check(name, command, cwd, repo_root))
        else:
            results.append(
                run_check(name=name, command=command, cwd=cwd, repo_root=repo_root)
            )
    return tuple(results)


def external_boundary_checks() -> tuple[CheckResult, ...]:
    return tuple(
        CheckResult(
            name=name,
            command=(),
            cwd="",
            status=CheckStatus.NOT_VERIFIED_EXTERNAL,
            exit_code=None,
            summary="Fronteira externa não verificada por execução local.",
            duration_ms=0,
        )
        for name in _EXTERNAL_BOUNDARIES
    )
