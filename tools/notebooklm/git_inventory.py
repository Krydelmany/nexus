from __future__ import annotations

import ast
import hashlib
import os
import stat
import subprocess
from pathlib import Path, PurePosixPath, PureWindowsPath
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
_TreeNode: TypeAlias = dict[str, "_TreeNode"]
_TypeScriptToken: TypeAlias = tuple[str, str]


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


def _validate_snapshot_root(root: Path) -> Path:
    absolute_root = Path(os.path.abspath(root))
    current = Path(absolute_root.anchor)
    try:
        anchor_metadata = current.lstat()
    except OSError as exc:
        raise BuildError(f"Raiz do snapshot inválida: {absolute_root}") from exc
    if stat.S_ISLNK(anchor_metadata.st_mode):
        raise BuildError(
            f"Raiz do snapshot não pode ser link simbólico: {current}"
        )
    if not stat.S_ISDIR(anchor_metadata.st_mode):
        raise BuildError(f"Raiz do snapshot não é diretório: {absolute_root}")

    components = absolute_root.parts[1:]
    for component in components:
        current /= component
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise BuildError(f"Raiz do snapshot inválida: {absolute_root}") from exc
        if stat.S_ISLNK(metadata.st_mode):
            raise BuildError(
                f"Raiz do snapshot não pode ser link simbólico: {current}"
            )
        if not stat.S_ISDIR(metadata.st_mode):
            raise BuildError(f"Raiz do snapshot não é diretório: {absolute_root}")
    return absolute_root


def _validated_worktree_path(
    root: Path, logical_path: str, *, allow_missing: bool = False
) -> tuple[Path, bool]:
    normalized = _normalize_path(logical_path)
    relative = PurePosixPath(normalized)
    windows_path = PureWindowsPath(logical_path)
    components = normalized.split("/")
    if (
        windows_path.drive
        or windows_path.root
        or relative.is_absolute()
        or not relative.parts
        or any(component in {"", ".", ".."} for component in components)
    ):
        raise BuildError(f"Caminho fora do snapshot: {logical_path}")

    current = root
    traversed: list[str] = []
    for index, component in enumerate(relative.parts):
        traversed.append(component)
        current /= component
        try:
            metadata = current.lstat()
        except FileNotFoundError:
            if allow_missing:
                return current, False
            raise BuildError(f"Arquivo inexistente no snapshot: {logical_path}")
        except OSError as exc:
            raise BuildError(
                f"Falha ao inspecionar caminho do snapshot: {logical_path}"
            ) from exc
        if stat.S_ISLNK(metadata.st_mode):
            symlink_component = "/".join(traversed)
            raise BuildError(
                f"Link simbólico não permitido no snapshot: {logical_path} "
                f"(componente: {symlink_component})"
            )
        if index < len(relative.parts) - 1 and not stat.S_ISDIR(metadata.st_mode):
            raise BuildError(
                f"Componente não é diretório no snapshot: {'/'.join(traversed)}"
            )
    return current, True


def _sha256(root: Path, logical_path: str) -> str:
    path, _ = _validated_worktree_path(root, logical_path)
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _normalize_path(path: str) -> str:
    return path.replace("\\", "/")


def _worktree_path(root: Path, path: str) -> Path:
    return root.joinpath(*PurePosixPath(path).parts)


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
    root = _validate_snapshot_root(root)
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
    tracked_path_states = {
        path: _validated_worktree_path(root, path, allow_missing=True)
        for path in tracked_files
    }
    deleted_files = tuple(
        path for path, (_, exists) in tracked_path_states.items() if not exists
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
            _validated_worktree_path(root, path)
        elif is_relevant_path(path, config):
            untracked_relevant.append(path)
            _validated_worktree_path(root, path)

    file_hashes: dict[str, str] = {}
    for path in tracked_files:
        _, exists = tracked_path_states[path]
        if exists and _matching_forbidden(path, config) is None:
            file_hashes[path] = _sha256(root, path)
    for path in untracked_relevant:
        file_hashes[path] = _sha256(root, path)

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


def _typescript_tokens(content: str) -> tuple[_TypeScriptToken, ...]:
    tokens: list[_TypeScriptToken] = []
    control_parenthesis_identifiers = {
        "catch",
        "for",
        "if",
        "switch",
        "while",
        "with",
    }
    parenthesis_stack: list[bool] = []
    regex_prefix_identifiers = {
        "await",
        "case",
        "delete",
        "do",
        "else",
        "in",
        "instanceof",
        "new",
        "of",
        "return",
        "throw",
        "typeof",
        "void",
        "yield",
    }
    regex_prefix_punctuation = {
        "!",
        "%",
        "&",
        "(",
        "*",
        "+",
        ",",
        "-",
        "/",
        ":",
        ";",
        "<",
        "=",
        ">",
        "?",
        "[",
        "^",
        "{",
        "|",
        "~",
    }

    def scan_string(index: int, quote: str) -> int:
        value_start = index + 1
        index += 1
        while index < len(content):
            if content[index] == "\\":
                index += 2
                continue
            if content[index] in {"\r", "\n"}:
                return index
            if content[index] == quote:
                tokens.append(("string", content[value_start:index]))
                return index + 1
            index += 1
        return index

    def scan_regex(index: int) -> int | None:
        index += 1
        in_character_class = False
        while index < len(content):
            character = content[index]
            if character in {"\r", "\n"}:
                return None
            if character == "\\":
                index += 2
                continue
            if character == "[" and not in_character_class:
                in_character_class = True
                index += 1
                continue
            if character == "]" and in_character_class:
                in_character_class = False
                index += 1
                continue
            if character == "/" and not in_character_class:
                index += 1
                while index < len(content) and content[index].isalpha():
                    index += 1
                return index
            index += 1
        return None

    def can_start_regex(context_start: int) -> bool:
        if len(tokens) == context_start:
            return True
        token_kind, token_value = tokens[-1]
        if token_kind == "control_close":
            return True
        if token_kind == "identifier":
            return token_value in regex_prefix_identifiers
        if token_kind != "punctuation":
            return False
        if (
            token_value in {"+", "-"}
            and len(tokens) - context_start >= 2
            and tokens[-2] == ("punctuation", token_value)
        ):
            return False
        return token_value in regex_prefix_punctuation

    def scan_template(index: int) -> int:
        index += 1
        while index < len(content):
            if content[index] == "\\":
                index += 2
                continue
            if content[index] == "`":
                return index + 1
            if content.startswith("${", index):
                index = scan_code(
                    index + 2,
                    stop_at_closing_brace=True,
                    context_start=len(tokens),
                )
                continue
            index += 1
        return index

    def scan_code(
        index: int, *, stop_at_closing_brace: bool, context_start: int
    ) -> int:
        while index < len(content):
            character = content[index]
            if character.isspace():
                index += 1
                continue
            if content.startswith("//", index):
                newline = content.find("\n", index + 2)
                index = len(content) if newline < 0 else newline + 1
                continue
            if content.startswith("/*", index):
                closing = content.find("*/", index + 2)
                index = len(content) if closing < 0 else closing + 2
                continue
            if character in {"'", '"'}:
                index = scan_string(index, character)
                continue
            if character == "`":
                index = scan_template(index)
                tokens.append(("template", ""))
                continue
            if character == "/" and can_start_regex(context_start):
                regex_end = scan_regex(index)
                if regex_end is not None:
                    tokens.append(("regex", ""))
                    index = regex_end
                    continue
            if character == "}" and stop_at_closing_brace:
                tokens.append(("punctuation", character))
                return index + 1
            if character == "{":
                tokens.append(("punctuation", character))
                index = scan_code(
                    index + 1,
                    stop_at_closing_brace=True,
                    context_start=context_start,
                )
                continue
            if character == "(":
                follows_control_keyword = (
                    bool(tokens)
                    and tokens[-1][0] == "identifier"
                    and tokens[-1][1] in control_parenthesis_identifiers
                    and (
                        len(tokens) < 2
                        or tokens[-2]
                        not in {
                            ("punctuation", "."),
                            ("punctuation", "#"),
                        }
                    )
                )
                parenthesis_stack.append(follows_control_keyword)
                tokens.append(("punctuation", character))
                index += 1
                continue
            if character == ")":
                closes_control_condition = (
                    parenthesis_stack.pop() if parenthesis_stack else False
                )
                token_kind = (
                    "control_close"
                    if closes_control_condition
                    else "punctuation"
                )
                tokens.append((token_kind, character))
                index += 1
                continue
            if character.isalpha() or character in {"_", "$"}:
                start = index
                index += 1
                while index < len(content) and (
                    content[index].isalnum()
                    or content[index] in {"_", "$"}
                ):
                    index += 1
                tokens.append(("identifier", content[start:index]))
                continue
            tokens.append(("punctuation", character))
            index += 1
        return index

    scan_code(0, stop_at_closing_brace=False, context_start=0)
    return tuple(tokens)


def _typescript_imports(content: str) -> set[str]:
    tokens = _typescript_tokens(content)
    imports: set[str] = set()
    for index, token in enumerate(tokens):
        if token != ("identifier", "import"):
            continue
        if index > 0 and tokens[index - 1] == ("punctuation", "."):
            continue
        following = tokens[index + 1 :]
        if not following:
            continue
        if following[0] == ("punctuation", "("):
            if (
                len(following) > 2
                and following[1][0] == "string"
                and following[2]
                in {("punctuation", ")"), ("punctuation", ",")}
            ):
                imports.add(following[1][1])
            continue
        if following[0][0] == "string":
            imports.add(following[0][1])
            continue
        for offset, candidate in enumerate(following):
            if candidate == ("punctuation", ";"):
                break
            if offset > 0 and candidate == ("identifier", "import"):
                break
            if candidate == ("identifier", "from"):
                if (
                    offset + 1 < len(following)
                    and following[offset + 1][0] == "string"
                ):
                    imports.add(following[offset + 1][1])
                break
    return imports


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
        imports.update(_typescript_imports(content))
    return tuple(sorted(imports, key=lambda item: (item.casefold(), item)))
