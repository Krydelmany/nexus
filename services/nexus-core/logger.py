"""Configuração de logging do Nexus Core.

Toda a saída narrativa da aplicação vive num único namespace — ``nexus.<módulo>``
— com dois destinos:

- **terminal (stderr)**: texto legível e com cor **apenas** quando o destino é um
  TTY, para que pytest, CI, ``> arquivo`` redirecionado e Docker fiquem limpos;
- **arquivo rotativo** (``logs/nexus_runtime.log``, rotação à meia-noite), sempre
  sem cor.

O stdout nunca é usado: os scripts de ``scripts/`` publicam JSON em stdout como
contrato de máquina e um handler ali quebraria essa saída.

Configuração por variáveis de ambiente:

    NEXUS_LOG_LEVEL         DEBUG|INFO|WARNING|ERROR|CRITICAL (default: INFO)
    NEXUS_LOG_FORMAT        text|json — formato do **arquivo** (default: text)
    NEXUS_LOG_FILE          0 desliga o arquivo (útil em CLI/testes)
    NEXUS_LOG_BACKUP_COUNT  dias de retenção das rotações (default: 14)

Uso:

    from logger import setup_logger

    logger = setup_logger()          # nome derivado do módulo que chama
    logger.info("Rollback %s passos", steps)
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
from datetime import datetime, timezone
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from types import FrameType

_NAMESPACE = "nexus"
_LOG_DIR = Path(__file__).parent / "logs"
_LOG_FILENAME = "nexus_runtime.log"
_DEFAULT_BACKUP_COUNT = 14

_TEXT_FORMAT = "%(asctime)s.%(msecs)03d | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_LEVEL_WIDTH = 8

_RESET = "\x1b[0m"
_DIM = "\x1b[2m"
_LEVEL_COLORS = {
    "DEBUG": "\x1b[90m",         # cinza
    "INFO": "\x1b[36m",          # ciano
    "WARNING": "\x1b[33;1m",     # amarelo
    "ERROR": "\x1b[31;1m",       # vermelho
    "CRITICAL": "\x1b[41;97;1m", # fundo vermelho
}
_PREFIX_RE = re.compile(r"^(?P<ts>\S+ \S+) \| (?P<level>\S+)\s*\| (?P<name>\S+) \| ")


class _TextFormatter(logging.Formatter):
    """Formato único do projeto; cor opcional e aplicada só no terminal."""

    def __init__(self, *, color: bool) -> None:
        super().__init__(_TEXT_FORMAT, datefmt=_DATE_FORMAT)
        self._color = color

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        if not self._color:
            return text

        match = _PREFIX_RE.match(text)
        if match is None:
            return text

        level = match.group("level")
        color = _LEVEL_COLORS.get(level, "")
        padding = " " * max(0, _LEVEL_WIDTH - len(level))
        prefix = (
            f"{_DIM}{match.group('ts')}{_RESET} | "
            f"{color}{level}{_RESET}{padding} | "
            f"{_DIM}{match.group('name')}{_RESET} | "
        )
        return prefix + text[match.end():]


class _JsonFormatter(logging.Formatter):
    """Uma linha JSON por evento, para ingestão futura pelo arquivo."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def _enable_windows_ansi() -> bool:
    """Habilita escapes ANSI no console do Windows; False quando não se aplica."""
    if not sys.stderr.isatty():
        return False
    if os.name != "nt":
        return True
    try:  # console legado do Windows precisa ligar o modo VT explicitamente
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-12)  # STD_ERROR_HANDLE
        mode = wintypes.DWORD()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        return bool(
            kernel32.SetConsoleMode(
                handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING
            )
        )
    except Exception:
        return False


def _level_from_env() -> int:
    raw = os.environ.get("NEXUS_LOG_LEVEL", "INFO").strip().upper()
    level = getattr(logging, raw, None)
    return level if isinstance(level, int) else logging.INFO


def _backup_count_from_env() -> int:
    raw = os.environ.get("NEXUS_LOG_BACKUP_COUNT", "").strip()
    try:
        return max(0, int(raw))
    except ValueError:
        return _DEFAULT_BACKUP_COUNT


def _build_file_handler() -> logging.Handler | None:
    if os.environ.get("NEXUS_LOG_FILE", "").strip().lower() in {"0", "false", "no"}:
        return None
    try:
        _LOG_DIR.mkdir(exist_ok=True)
        handler: logging.Handler = TimedRotatingFileHandler(
            _LOG_DIR / _LOG_FILENAME,
            when="midnight",
            backupCount=_backup_count_from_env(),
            encoding="utf-8",
            delay=True,  # só cria o arquivo no primeiro registro
        )
    except OSError:
        return None  # disco somente leitura: o terminal continua funcionando

    use_json = os.environ.get("NEXUS_LOG_FORMAT", "text").strip().lower() == "json"
    handler.setFormatter(_JsonFormatter() if use_json else _TextFormatter(color=False))
    return handler


_configured = False

# Loggers de bibliotecas que emitem no mesmo terminal do app. Elas configuram os
# próprios loggers (o uvicorn chama dictConfig antes de importar o app, então o
# que fazemos aqui depois vence), com handler próprio e `uvicorn.access` indo
# para stdout — que o Nexus reserva para o JSON dos scripts.
_LIBRARY_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access", "engineio", "socketio")


def _attach_library_loggers(handlers: list[logging.Handler], level: int) -> None:
    """Faz uvicorn/Socket.IO usarem o destino e o formato do namespace `nexus`."""
    for name in _LIBRARY_LOGGERS:
        lib_logger = logging.getLogger(name)
        lib_logger.handlers = list(handlers)
        lib_logger.propagate = False
        lib_logger.setLevel(level)


def setup_logging() -> logging.Logger:
    """Configura o namespace ``nexus`` uma única vez e devolve o logger raiz dele."""
    global _configured
    root = logging.getLogger(_NAMESPACE)
    if _configured:
        return root

    level = _level_from_env()
    root.setLevel(level)

    stream = logging.StreamHandler(sys.stderr)
    stream.setFormatter(_TextFormatter(color=_enable_windows_ansi()))
    root.addHandler(stream)

    file_handler = _build_file_handler()
    if file_handler is not None:
        root.addHandler(file_handler)

    _attach_library_loggers(root.handlers, level)

    _configured = True
    return root


def _caller_module(frame: FrameType | None) -> str:
    module = (frame.f_globals.get("__name__") if frame is not None else None) or _NAMESPACE
    return "main" if module == "__main__" else str(module)


def _namespaced(name: str) -> str:
    name = name.strip().strip(".")
    if not name:
        return _NAMESPACE
    if name == _NAMESPACE or name.startswith(f"{_NAMESPACE}."):
        return name
    return f"{_NAMESPACE}.{name}"


def get_logger(name: str | None = None) -> logging.Logger:
    """Logger do namespace sem configurar handlers.

    Use em módulos carregados por CLIs e testes, onde configurar logging como
    efeito colateral do import não é desejado.
    """
    if name is None:
        name = _caller_module(sys._getframe(1))
    return logging.getLogger(_namespaced(name))


def setup_logger(name: str | None = None) -> logging.Logger:
    """Configura o logging (idempotente) e devolve o logger do módulo chamador.

    ``name`` é opcional: sem ele, o nome vem do ``__name__`` de quem chamou, de
    modo que cada módulo já aparece identificado sem repetir o próprio nome.
    """
    setup_logging()
    if name is None:
        name = _caller_module(sys._getframe(1))
    return logging.getLogger(_namespaced(name))
