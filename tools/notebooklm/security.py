from __future__ import annotations

import json
import os
import re
import stat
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
    r"""(?imx)
    (?:^[ \t]*(?:export[ \t]+)?|[{,][ \t]*)
    (?P<quote>["']?)
    (?P<name>GEMINI_API_KEY|NEXUS_API_TOKEN)
    (?P=quote)
    \s*(?:=|:)
    (?P<value>
        [ \t]*
        (?:
            "(?:\\.|[^"])*"
            |
            '(?:\\.|[^'])*'
            |
            (?:os\.getenv|os\.environ\.get|environ\.get|getenv)
            \s*\((?:\\.|[^)])*\)[^\r\n#;]*
            |
            [^\s#;][^\r\n#;]*
        )
        |
        [ \t]*\r?\n
        (?:
            [ \t]*
            (?:
                "(?:\\.|[^"])*"(?![ \t]*(?:=|:))
                |
                '(?:\\.|[^'])*'(?![ \t]*(?:=|:))
                |
                (?:os\.getenv|os\.environ\.get|environ\.get|getenv)
                \s*\((?:\\.|[^)])*\)[^\r\n#;]*
            )
            |
            [ \t]+[^\s#;][^\r\n#;]*
        )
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
    r"(?<![\w])"
    r"(?:[A-Z]:(?:/|\\{1,2}))"
    r"Users(?:/|\\{1,2})"
    r"[^\\/\r\n]+(?:/|\\{1,2})",
    re.IGNORECASE,
)
_POSIX_USER_PATH_RE = re.compile(
    r"(?<![\w])/(?:home|Users)/[^/\s]+/",
    re.IGNORECASE,
)
_THUMBNAIL_FIELD_RE = re.compile(
    r"""(?imx)
    (?:^[ \t]*|[{,][ \t]*)
    ["']?thumbnail_b64["']?
    \s*(?:=|:)\s*
    (?P<value>
        "(?:[A-Za-z0-9+/=]|\s)*"
        |
        '(?:[A-Za-z0-9+/=]|\s)*'
        |
        [A-Za-z0-9+/=]+
        (?:[ \t]+[A-Za-z0-9+/=]+)*
        (?:
            [ \t]*\r?\n
            [ \t]+[A-Za-z0-9+/=]+
            (?=[ \t]*(?:\r?$))
            [ \t]*
        )*
    )
    """
)
_ENV_LOOKUP_RE = re.compile(
    r"""(?ix)
    (?:os\.getenv|os\.environ\.get|environ\.get|getenv)
    \(
    \s*(?P<quote>["'])
    (?P<name>GEMINI_API_KEY|NEXUS_API_TOKEN)
    (?P=quote)\s*
    (?:
        ,\s*
        (?P<fallback>
            "(?:\\.|[^"])*"
            |
            '(?:\\.|[^'])*'
        )
    )?
    \s*\)
    """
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
    stripped = value.strip()
    if (
        len(stripped) >= 2
        and stripped[0] == stripped[-1]
        and stripped[0] in {"'", '"'}
    ):
        return stripped[1:-1].strip()
    return stripped


def _is_placeholder(value: str) -> bool:
    folded = value.casefold()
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


def _is_allowed_assignment(name: str, value: str) -> bool:
    stripped = value.strip()
    quoted = (
        len(stripped) >= 2
        and stripped[0] == stripped[-1]
        and stripped[0] in {"'", '"'}
    )
    unquoted = _unquote(value)
    if not unquoted:
        return True
    if unquoted.startswith("<") and unquoted.endswith(">"):
        return True
    if _is_placeholder(unquoted):
        return True
    folded_name = name.casefold()
    if unquoted.casefold() in {
        f"${{{folded_name}}}",
        f"%{folded_name}%",
    }:
        return True
    if quoted:
        return False

    lookup = _ENV_LOOKUP_RE.fullmatch(unquoted)
    if lookup is None or lookup.group("name").casefold() != folded_name:
        return False
    fallback = lookup.group("fallback")
    return fallback is None or not _unquote(fallback) or _is_placeholder(
        _unquote(fallback)
    )


def _line_number(text: str, start: int) -> int:
    return text.count("\n", 0, start) + 1


def scan_text(source: str, text: str) -> tuple[SecurityFinding, ...]:
    sanitized_source = _sanitize_source(source)
    matches: list[tuple[int, int, str]] = []
    sequence = 0

    for match in _ASSIGNMENT_RE.finditer(text):
        if _is_allowed_assignment(match.group("name"), match.group("value")):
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
    )
    for rule, expression in rules:
        for match in expression.finditer(text):
            matches.append((match.start(), sequence, rule))
            sequence += 1

    for match in _THUMBNAIL_FIELD_RE.finditer(text):
        compact_value = re.sub(r"\s+", "", _unquote(match.group("value")))
        if len(compact_value) > 256:
            matches.append((match.start(), sequence, "oversized-thumbnail"))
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


def _has_symlink_component(path: Path) -> bool:
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current /= part
        if stat.S_ISLNK(os.lstat(current).st_mode):
            return True
    return False


def _report_candidates(
    report_dir: Path,
) -> tuple[tuple[str, Path, str], ...]:
    pending = [report_dir]
    candidates: list[tuple[str, Path, str]] = []
    while pending:
        directory = pending.pop()
        try:
            with os.scandir(directory) as iterator:
                entries = tuple(iterator)
        except OSError:
            continue
        for entry in entries:
            path = Path(entry.path)
            relative = path.relative_to(report_dir).as_posix()
            try:
                mode = entry.stat(follow_symlinks=False).st_mode
            except OSError:
                if path.suffix.casefold() in {".md", ".json"}:
                    candidates.append((relative, path, "unreadable"))
                continue
            if stat.S_ISLNK(mode):
                candidates.append((relative, path, "symlink"))
            elif stat.S_ISDIR(mode):
                pending.append(path)
            elif (
                stat.S_ISREG(mode)
                and path.suffix.casefold() in {".md", ".json"}
            ):
                candidates.append((relative, path, "file"))
    return tuple(
        sorted(
            candidates,
            key=lambda item: (item[0].casefold(), item[0]),
        )
    )


def scan_report_files(report_dir: Path) -> tuple[SecurityFinding, ...]:
    try:
        if _has_symlink_component(report_dir):
            return (
                _report_finding(
                    "symlink-report-path",
                    "<report-root>",
                ),
            )
    except OSError:
        return ()
    if not report_dir.is_dir():
        return ()

    findings: list[SecurityFinding] = []
    for relative, path, kind in _report_candidates(report_dir):
        if kind == "symlink":
            findings.append(_report_finding("symlink-report-path", relative))
            continue
        if kind == "unreadable":
            findings.append(_report_finding("unreadable-report", relative))
            continue
        try:
            if _has_symlink_component(path):
                findings.append(_report_finding("symlink-report-path", relative))
                continue
        except OSError:
            findings.append(_report_finding("unreadable-report", relative))
            continue
        if is_forbidden_path(relative, ()):
            findings.append(_report_finding("forbidden-report-path", relative))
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
