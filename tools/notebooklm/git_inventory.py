from __future__ import annotations

import ast
import hashlib
import os
import re
import subprocess
from pathlib import Path, PurePosixPath
from typing import TypeAlias

from .config import glob_matches
from .models import (
    BuildError,
    DossierSpec,
    ExclusionRecord,
    FileRecord,
    GitSnapshot,
    PackConfig,
)


_LANGUAGES = {
    ".css": "css",
    ".html": "html",
    ".js": "javascript",
    ".json": "json",
    ".ps1": "powershell",
    ".py": "python",
    ".sh": "shell",
    ".ts": "typescript",
    ".tsx": "typescript-react",
    ".txt": "text",
}
_STATIC_TYPESCRIPT_IMPORT = re.compile(
    r"^[ \t]*import\b(?!\s*\()[^;]*?\bfrom\s*([\"'])([^\"'\r\n]+)\1",
    re.MULTILINE,
)
_DYNAMIC_TYPESCRIPT_IMPORT = re.compile(
    r"\bimport\s*\(\s*([\"'])([^\"']+)\1\s*\)"
)
_TreeNode: TypeAlias = dict[str, "_TreeNode"]


def run_git(root: Path, *args: str) -> bytes:
    completed = subprocess.run(
        ["git", *args],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if completed.returncode:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise BuildError(f"git {' '.join(args)} falhou: {message}")
    return completed.stdout


def _nul_list(raw: bytes) -> tuple[str, ...]:
    return tuple(
        item.decode("utf-8", errors="strict").replace("\\", "/")
        for item in raw.split(b"\0")
        if item
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _normalize_path(path: str) -> str:
    return path.replace("\\", "/")


def _worktree_path(root: Path, path: str) -> Path:
    return root.joinpath(*PurePosixPath(path).parts)


def _path_exists(path: Path) -> bool:
    return os.path.lexists(path)


def _matching_forbidden(path: str, config: PackConfig) -> str | None:
    return next(
        (pattern for pattern in config.forbidden_paths if glob_matches(path, pattern)),
        None,
    )


def _matching_exclusion(path: str, config: PackConfig) -> str | None:
    for dossier in config.dossiers:
        for pattern in dossier.exclude:
            if glob_matches(path, pattern):
                return pattern
    return None


def _dossier_matches(path: str, config: PackConfig) -> tuple[DossierSpec, ...]:
    return tuple(
        dossier
        for dossier in config.dossiers
        if any(glob_matches(path, pattern) for pattern in dossier.include)
        and not any(glob_matches(path, pattern) for pattern in dossier.exclude)
    )


def is_relevant_path(path: str, config: PackConfig) -> bool:
    normalized = _normalize_path(path)
    if normalized in {_normalize_path(item) for item in config.relevant_files}:
        return True
    candidate_parts = PurePosixPath(normalized).parts
    if not any(normalized.endswith(suffix) for suffix in config.relevant_suffixes):
        return False
    for root in config.relevant_roots:
        root_parts = PurePosixPath(_normalize_path(root)).parts
        if (
            len(candidate_parts) > len(root_parts)
            and candidate_parts[: len(root_parts)] == root_parts
        ):
            return True
    return False


def collect_snapshot(root: Path, config: PackConfig) -> GitSnapshot:
    root = root.resolve()
    head = run_git(root, "rev-parse", "HEAD").decode("ascii", errors="strict").strip()
    branch = (
        run_git(root, "branch", "--show-current")
        .decode("utf-8", errors="strict")
        .strip()
    )
    dirty = bool(run_git(root, "status", "--porcelain=v1", "-z"))
    tracked_files = tuple(
        sorted(_nul_list(run_git(root, "ls-files", "-z")), key=lambda item: (item.casefold(), item))
    )
    unstaged = _nul_list(run_git(root, "diff", "--name-only", "-z"))
    staged = _nul_list(run_git(root, "diff", "--cached", "--name-only", "-z"))
    modified_files = tuple(
        sorted(set(unstaged) | set(staged), key=lambda item: (item.casefold(), item))
    )
    deleted_files = tuple(
        path
        for path in tracked_files
        if not _path_exists(_worktree_path(root, path))
    )
    untracked_files = tuple(
        sorted(
            _nul_list(run_git(root, "ls-files", "--others", "--exclude-standard", "-z")),
            key=lambda item: (item.casefold(), item),
        )
    )
    untracked_relevant: list[str] = []
    untracked_excluded: list[str] = []
    for path in untracked_files:
        forbidden = _matching_forbidden(path, config)
        dossiers = _dossier_matches(path, config)
        excluded = _matching_exclusion(path, config)
        if forbidden or (excluded and not dossiers):
            untracked_excluded.append(path)
        elif is_relevant_path(path, config):
            untracked_relevant.append(path)

    file_hashes: dict[str, str] = {}
    for path in tracked_files:
        target = _worktree_path(root, path)
        if _path_exists(target) and _matching_forbidden(path, config) is None:
            file_hashes[path] = _sha256(target)
    for path in untracked_relevant:
        file_hashes[path] = _sha256(_worktree_path(root, path))

    return GitSnapshot(
        root=root,
        head=head,
        branch=branch,
        dirty=dirty,
        tracked_files=tracked_files,
        modified_files=modified_files,
        deleted_files=deleted_files,
        untracked_relevant=tuple(untracked_relevant),
        untracked_excluded=tuple(untracked_excluded),
        file_hashes=file_hashes,
    )


def _language_for(path: str) -> str:
    if path.endswith(".json.example"):
        return "json"
    suffix = PurePosixPath(path).suffix
    return _LANGUAGES.get(suffix, suffix.removeprefix(".") or "text")


def _classification_pass(
    snapshot: GitSnapshot, config: PackConfig
) -> tuple[tuple[FileRecord, ...], tuple[ExclusionRecord, ...]]:
    deleted = set(snapshot.deleted_files)
    existing_tracked = {
        path for path in snapshot.tracked_files if path not in deleted
    }
    candidates = {
        path
        for path in existing_tracked
        if is_relevant_path(path, config)
        or _matching_forbidden(path, config)
        or _matching_exclusion(path, config)
    }
    candidates.update(snapshot.untracked_relevant)
    candidates.update(snapshot.untracked_excluded)

    included: list[FileRecord] = []
    excluded: list[ExclusionRecord] = []
    for path in sorted(candidates, key=lambda item: (item.casefold(), item)):
        tracked = path in existing_tracked
        forbidden = _matching_forbidden(path, config)
        if forbidden is not None:
            excluded.append(
                ExclusionRecord(
                    path=path,
                    pattern=forbidden,
                    reason=config.exclusion_reasons[forbidden],
                    tracked=tracked,
                )
            )
            continue

        dossiers = _dossier_matches(path, config)
        if len(dossiers) > 1:
            raise BuildError(f"Arquivo em múltiplos dossiês: {path}")
        if len(dossiers) == 1:
            if path not in snapshot.file_hashes:
                raise BuildError(f"Arquivo sem hash no snapshot: {path}")
            target = _worktree_path(snapshot.root, path)
            dossier = dossiers[0]
            included.append(
                FileRecord(
                    path=path,
                    sha256=snapshot.file_hashes[path],
                    size_bytes=target.stat().st_size,
                    dossier=dossier.output,
                    language=_language_for(path),
                    subsystem=dossier.subsystem,
                    tracked=tracked,
                )
            )
            continue

        exclusion = _matching_exclusion(path, config)
        if exclusion is not None:
            excluded.append(
                ExclusionRecord(
                    path=path,
                    pattern=exclusion,
                    reason=config.exclusion_reasons[exclusion],
                    tracked=tracked,
                )
            )
            continue
        if is_relevant_path(path, config):
            raise BuildError(f"Arquivo sem dossiê: {path}")

    return tuple(included), tuple(excluded)


def classify_files(
    snapshot: GitSnapshot, config: PackConfig
) -> tuple[FileRecord, ...]:
    included, _ = _classification_pass(snapshot, config)
    return included


def classify_exclusions(
    snapshot: GitSnapshot, config: PackConfig
) -> tuple[ExclusionRecord, ...]:
    _, excluded = _classification_pass(snapshot, config)
    return excluded


def render_tree(paths: tuple[str, ...]) -> str:
    root: _TreeNode = {}
    for raw_path in paths:
        parts = PurePosixPath(_normalize_path(raw_path)).parts
        node = root
        for part in parts:
            node = node.setdefault(part, {})

    lines: list[str] = []

    def sort_key(item: tuple[str, _TreeNode]) -> tuple[bool, str, str]:
        name, children = item
        return (not bool(children), name.casefold(), name)

    def append_children(node: _TreeNode, prefix: str) -> None:
        children = sorted(node.items(), key=sort_key)
        for index, (name, descendants) in enumerate(children):
            last = index == len(children) - 1
            connector = "└── " if last else "├── "
            lines.append(f"{prefix}{connector}{name}{'/' if descendants else ''}")
            if descendants:
                append_children(descendants, prefix + ("    " if last else "│   "))

    top_level = sorted(root.items(), key=sort_key)
    for name, descendants in top_level:
        lines.append(f"{name}{'/' if descendants else ''}")
        if descendants:
            append_children(descendants, "")
    return "".join(f"{line}\n" for line in lines)


def extract_imports(path: str, content: str) -> tuple[str, ...]:
    suffix = PurePosixPath(_normalize_path(path)).suffix
    imports: set[str] = set()
    if suffix == ".py":
        tree = ast.parse(content, filename=path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.add("." * node.level + (node.module or ""))
    elif suffix in {".ts", ".tsx"}:
        imports.update(match.group(2) for match in _STATIC_TYPESCRIPT_IMPORT.finditer(content))
        imports.update(match.group(2) for match in _DYNAMIC_TYPESCRIPT_IMPORT.finditer(content))
    return tuple(sorted(imports, key=lambda item: (item.casefold(), item)))
