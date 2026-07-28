from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .config import glob_matches
from .models import GeneratedSource


_REDACTED_MESSAGE = "Valor sensível removido"
_FORBIDDEN_DIRECTORIES = {
    ".git",
    ".venv",
    "node_modules",
    "dist",
    "logs",
    "__pycache__",
    ".pytest_cache",
}
_STATE_FILES = {
    "layout.json",
    "layout_history.json",
    "skins.json",
    "user_profile.json",
    "system_actions.json",
}
_OTHER_PRIVATE_FILES = {"metrics.jsonl", "llm_trace.jsonl"}
_SAFE_STATE_EXAMPLE = "system_actions.json.example"

_ASSIGNMENT_RE = re.compile(
    r"""(?ix)
    (?<![\w])
    (?P<quote>["']?)
    (?P<name>GEMINI_API_KEY|NEXUS_API_TOKEN)
    (?P=quote)
    [ \t]*(?:=|:)[ \t]*
    (?P<value>
        \$\{[^}\r\n]+\}
        |
        "(?:\\.|[^"\r\n])*"
        |
        '(?:\\.|[^'\r\n])*'
        |
        [^\s,;#}\r\n]+
    )
    """
)
_GOOGLE_API_KEY_RE = re.compile(r"AIza[0-9A-Za-z_-]{35}")
_SLACK_WEBHOOK_RE = re.compile(
    r"https://hooks\.slack\.com/services/"
    r"[A-Z0-9]+/[A-Z0-9]+/[A-Za-z0-9_-]+",
    re.IGNORECASE,
)
_DISCORD_WEBHOOK_RE = re.compile(
    r"https://(?:discord(?:app)?\.com)/api/webhooks/"
    r"[0-9]+/[A-Za-z0-9._-]+",
    re.IGNORECASE,
)
_WINDOWS_USER_PATH_RE = re.compile(
    r"(?<![\w])(?:[A-Z]:[\\/])Users[\\/][^\\/\s]+[\\/]",
    re.IGNORECASE,
)
_POSIX_USER_PATH_RE = re.compile(
    r"(?<![\w])/(?:home|Users)/[^/\s]+/",
    re.IGNORECASE,
)
_THUMBNAIL_RE = re.compile(
    r"""(?ix)
    (?<![\w])
    ["']?thumbnail_b64["']?
    [ \t]*(?:=|:)[ \t]*
    ["'][A-Za-z0-9+/=]{257,}["']
    """
)
_ENV_LOOKUP_RE = re.compile(
    r"(?:\bos\.getenv\s*\(|\bos\.environ\.get\s*\(|\benviron\.get\s*\(|\bgetenv\s*\()",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class SecurityFinding:
    rule: str
    source: str
    line: int
    message: str


def _normalized_parts(path: str) -> tuple[str, ...]:
    normalized = path.replace("\\", "/")
    return tuple(
        part.casefold()
        for part in PurePosixPath(normalized).parts
        if part not in {"", "/", "."}
    )


def is_forbidden_path(path: str, forbidden_patterns: tuple[str, ...]) -> bool:
    normalized = path.replace("\\", "/")
    parts = _normalized_parts(normalized)
    if not parts:
        return False
    if any(part in _FORBIDDEN_DIRECTORIES for part in parts):
        return True

    basename = parts[-1]
    if basename == ".env" or basename.startswith(".env."):
        return True
    if basename in _STATE_FILES or basename in _OTHER_PRIVATE_FILES:
        return True
    if basename == _SAFE_STATE_EXAMPLE:
        return False
    if any(
        basename.startswith(f"{state_file}.") or basename == f"{state_file}~"
        for state_file in _STATE_FILES
    ):
        return True

    folded_path = normalized.casefold()
    return any(
        glob_matches(folded_path, pattern.replace("\\", "/").casefold())
        for pattern in forbidden_patterns
    )


def _sanitize_source(source: str) -> str:
    normalized = source.replace("\\", "/")
    absolute = normalized.startswith("/") or re.match(r"^[A-Za-z]:/", normalized)
    parts = tuple(
        part
        for part in PurePosixPath(normalized).parts
        if part not in {"", "/", ".", ".."} and not part.endswith(":")
    )
    if not parts:
        return "<source>"
    if absolute:
        return parts[-1]
    return "/".join(parts)


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1].strip()
    return value.strip()


def _is_allowed_assignment(value: str) -> bool:
    unquoted = _unquote(value)
    if not unquoted:
        return True
    folded = unquoted.casefold()
    if _ENV_LOOKUP_RE.search(unquoted):
        return True
    if (unquoted.startswith("<") and unquoted.endswith(">")) or (
        unquoted.startswith("${") and unquoted.endswith("}")
    ):
        return True
    if unquoted.startswith("%") and unquoted.endswith("%"):
        return True
    compact = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")
    return (
        compact in {
            "your-key-here",
            "your-api-key",
            "your-token-here",
            "replace-me",
            "change-me",
            "changeme",
            "placeholder",
            "example",
        }
        or compact.startswith("example-")
        or compact.endswith("-placeholder")
    )


def _line_number(text: str, start: int) -> int:
    return text.count("\n", 0, start) + 1


def scan_text(source: str, text: str) -> tuple[SecurityFinding, ...]:
    sanitized_source = _sanitize_source(source)
    matches: list[tuple[int, int, str]] = []
    sequence = 0

    for match in _ASSIGNMENT_RE.finditer(text):
        if _is_allowed_assignment(match.group("value")):
            continue
        name = match.group("name").casefold()
        rule = (
            "gemini-api-key-assignment"
            if name == "gemini_api_key"
            else "nexus-api-token-assignment"
        )
        matches.append((match.start(), sequence, rule))
        sequence += 1

    rules = (
        ("google-api-key", _GOOGLE_API_KEY_RE),
        ("slack-webhook", _SLACK_WEBHOOK_RE),
        ("discord-webhook", _DISCORD_WEBHOOK_RE),
        ("absolute-user-path", _WINDOWS_USER_PATH_RE),
        ("absolute-user-path", _POSIX_USER_PATH_RE),
        ("oversized-thumbnail", _THUMBNAIL_RE),
    )
    for rule, expression in rules:
        for match in expression.finditer(text):
            matches.append((match.start(), sequence, rule))
            sequence += 1

    matches.sort(key=lambda item: (item[0], item[1]))
    return tuple(
        SecurityFinding(
            rule=rule,
            source=sanitized_source,
            line=_line_number(text, start),
            message=_REDACTED_MESSAGE,
        )
        for start, _, rule in matches
    )


def scan_upload(
    sources: tuple[GeneratedSource, ...],
) -> tuple[SecurityFinding, ...]:
    return tuple(
        finding
        for source in sources
        for finding in scan_text(source.name, source.content)
    )


def _report_finding(rule: str, source: str, line: int = 1) -> SecurityFinding:
    return SecurityFinding(
        rule=rule,
        source=_sanitize_source(source),
        line=line,
        message=_REDACTED_MESSAGE,
    )


def scan_report_files(report_dir: Path) -> tuple[SecurityFinding, ...]:
    if not report_dir.is_dir():
        return ()

    candidates = tuple(
        sorted(
            (
                path
                for path in report_dir.rglob("*")
                if path.is_file() and path.suffix.casefold() in {".md", ".json"}
            ),
            key=lambda path: (
                path.relative_to(report_dir).as_posix().casefold(),
                path.relative_to(report_dir).as_posix(),
            ),
        )
    )
    findings: list[SecurityFinding] = []
    for path in candidates:
        relative = path.relative_to(report_dir).as_posix()
        if is_forbidden_path(relative, ()):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="strict")
        except (OSError, UnicodeDecodeError):
            findings.append(_report_finding("unreadable-report", relative))
            continue

        if path.suffix.casefold() == ".json":
            try:
                json.loads(text)
            except json.JSONDecodeError as exc:
                findings.append(
                    _report_finding("invalid-json-report", relative, exc.lineno)
                )
        findings.extend(scan_text(relative, text))
    return tuple(findings)
