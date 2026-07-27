from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path


class BuildError(RuntimeError):
    pass


class CheckStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    NOT_RUN = "NOT_RUN"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    NOT_VERIFIED_EXTERNAL = "NOT_VERIFIED_EXTERNAL"


@dataclass(frozen=True)
class BuildLimits:
    max_sources: int
    max_words_per_source: int
    max_bytes_per_source: int


@dataclass(frozen=True)
class ChapterSpec:
    chapter_id: str
    template: str
    output: str
    dependencies: tuple[str, ...]
    required_headings: tuple[str, ...]


@dataclass(frozen=True)
class DossierSpec:
    output: str
    subsystem: str
    include: tuple[str, ...]
    exclude: tuple[str, ...]


@dataclass(frozen=True)
class PackConfig:
    version: int
    source_names: tuple[str, ...]
    limits: BuildLimits
    chapters: tuple[ChapterSpec, ...]
    dossiers: tuple[DossierSpec, ...]
    forbidden_paths: tuple[str, ...]
    relevant_roots: tuple[str, ...]
    relevant_files: tuple[str, ...]
    relevant_suffixes: tuple[str, ...]
    exclusion_reasons: dict[str, str]
    critical_files: dict[str, str]
    critical_flows: tuple[dict[str, object], ...]
    required_symbols: dict[str, tuple[str, ...]]
    verification_commands: tuple[dict[str, object], ...]


@dataclass(frozen=True)
class FileRecord:
    path: str
    sha256: str
    size_bytes: int
    dossier: str
    language: str
    subsystem: str
    tracked: bool = True


@dataclass(frozen=True)
class ExclusionRecord:
    path: str
    pattern: str
    reason: str
    tracked: bool = True


@dataclass(frozen=True)
class GitSnapshot:
    root: Path
    head: str
    branch: str
    dirty: bool
    tracked_files: tuple[str, ...]
    modified_files: tuple[str, ...]
    deleted_files: tuple[str, ...]
    untracked_relevant: tuple[str, ...]
    untracked_excluded: tuple[str, ...]
    file_hashes: dict[str, str]


@dataclass(frozen=True)
class CheckResult:
    name: str
    command: tuple[str, ...]
    cwd: str
    status: CheckStatus
    exit_code: int | None
    summary: str
    duration_ms: int


@dataclass(frozen=True)
class GeneratedSource:
    name: str
    content: str
    word_count: int
    size_bytes: int
    source_ids: tuple[str, ...] = ()


@dataclass
class BuildOutcome:
    build_id: str
    candidate_dir: Path
    sources: list[GeneratedSource] = field(default_factory=list)
    checks: list[CheckResult] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
