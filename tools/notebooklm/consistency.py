from __future__ import annotations

import ast
import re
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Iterable

from .freshness import EvidenceRef
from .models import BuildError, ChapterSpec, CheckStatus


_EVIDENCE_TYPES = {"code", "test", "doc"}
_EVIDENCE_STATUSES = {status.value for status in CheckStatus}
_EVIDENCE_HEADING = "## Arquivos e símbolos responsáveis"
_EXPECTED_CONFLICT_SHAPES = {
    "root-readme-plugin-list": {
        "missing_from_readme": (
            "ai_dynamic",
            "app",
            "controls",
            "pomodoro",
            "reminder",
            "system",
        ),
        "extra_in_readme": (),
    }
}


def _sort_strings(values: Iterable[str]) -> tuple[str, ...]:
    return tuple(sorted(set(values), key=lambda item: (item.casefold(), item)))


def _read_utf8(path: Path, label: str) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise BuildError(f"Arquivo não é UTF-8: {label}") from exc
    except OSError as exc:
        raise BuildError(f"Falha ao ler arquivo: {label}") from exc


def _relative_path(value: str) -> str:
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
        raise BuildError(f"Caminho de evidência inválido: {value}")
    return normalized


def _symbol_present(content: str, symbol: str) -> bool:
    if not symbol:
        return False
    return (
        re.search(
            rf"(?<![A-Za-z0-9_]){re.escape(symbol)}(?![A-Za-z0-9_])",
            content,
        )
        is not None
    )


def check_required_symbols(
    root: Path,
    required_symbols: dict[str, tuple[str, ...]],
) -> None:
    for logical_path in sorted(required_symbols, key=lambda item: (item.casefold(), item)):
        normalized = _relative_path(logical_path)
        path = root.joinpath(*PurePosixPath(normalized).parts)
        if not path.is_file() or path.is_symlink():
            raise BuildError(f"Arquivo de símbolo inexistente: {normalized}")
        content = _read_utf8(path, normalized)
        for symbol in required_symbols[logical_path]:
            if not _symbol_present(content, symbol):
                raise BuildError(f"Símbolo ausente: {normalized}:{symbol}")


def _table_cells(line: str) -> tuple[str, ...]:
    stripped = line.strip()
    if not stripped.startswith("|") or not stripped.endswith("|"):
        return ()
    return tuple(cell.strip() for cell in stripped[1:-1].split("|"))


def _evidence_section(chapter_id: str, content: str) -> tuple[str, ...]:
    lines = content.splitlines()
    try:
        start = next(
            index
            for index, line in enumerate(lines)
            if line.strip() == _EVIDENCE_HEADING
        )
    except StopIteration as exc:
        raise BuildError(
            f"Capítulo {chapter_id}: seção de evidência ausente"
        ) from exc
    end = next(
        (
            index
            for index in range(start + 1, len(lines))
            if re.match(r"^\s{0,3}##\s+", lines[index])
        ),
        len(lines),
    )
    return tuple(lines[start + 1 : end])


def extract_chapter_evidence(
    chapter_id: str,
    content: str,
) -> tuple[EvidenceRef, ...]:
    section = _evidence_section(chapter_id, content)
    header_index: int | None = None
    for index, line in enumerate(section):
        cells = _table_cells(line)
        if cells == ("Arquivo", "Símbolo", "Tipo", "Status"):
            header_index = index
            break
    if header_index is None:
        raise BuildError(
            f"Capítulo {chapter_id}: tabela de evidência ausente ou inválida"
        )

    evidence: list[EvidenceRef] = []
    for line in section[header_index + 1 :]:
        cells = _table_cells(line)
        if len(cells) != 4:
            continue
        if all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
            continue
        path_match = re.fullmatch(r"`([^`\r\n]+)`", cells[0])
        symbol_match = re.fullmatch(r"`([^`\r\n]+)`", cells[1])
        if path_match is None or symbol_match is None:
            continue
        logical_path = _relative_path(path_match.group(1))
        symbol = symbol_match.group(1)
        evidence_type = cells[2]
        status = cells[3]
        if evidence_type not in _EVIDENCE_TYPES:
            raise BuildError(
                f"Capítulo {chapter_id}: Tipo de evidência inválido: "
                f"{logical_path}:{symbol}"
            )
        if status not in _EVIDENCE_STATUSES:
            raise BuildError(
                f"Capítulo {chapter_id}: Status de evidência inválido: "
                f"{logical_path}:{symbol}"
            )
        evidence.append(
            EvidenceRef(
                chapter_id=chapter_id,
                path=logical_path,
                symbol=symbol,
                evidence_type=evidence_type,
                status=status,
            )
        )
    return tuple(evidence)


def check_chapter_evidence(
    root: Path,
    chapters: tuple[ChapterSpec, ...],
) -> None:
    for spec in chapters:
        if not spec.required_headings:
            continue
        template = _relative_path(spec.template)
        template_path = root.joinpath(*PurePosixPath(template).parts)
        content = _read_utf8(template_path, template)
        rows = extract_chapter_evidence(spec.chapter_id, content)
        if len(rows) < 3:
            raise BuildError(
                f"Capítulo {spec.chapter_id}: deve conter ao menos 3 evidências"
            )
        seen: set[tuple[str, str]] = set()
        for row in rows:
            identity = (row.path, row.symbol)
            if identity in seen:
                raise BuildError(
                    f"Capítulo {spec.chapter_id}: Evidência duplicada: "
                    f"{row.path}:{row.symbol}"
                )
            seen.add(identity)
            source = root.joinpath(*PurePosixPath(row.path).parts)
            if not source.is_file() or source.is_symlink():
                raise BuildError(
                    f"Capítulo {spec.chapter_id}: Caminho de evidência inexistente: "
                    f"{row.path}"
                )
            source_content = _read_utf8(source, row.path)
            if not _symbol_present(source_content, row.symbol):
                raise BuildError(
                    f"Capítulo {spec.chapter_id}: Símbolo de evidência ausente: "
                    f"{row.path}:{row.symbol}"
                )


def _parse_python(path: Path, logical_path: str) -> ast.Module:
    content = _read_utf8(path, logical_path)
    try:
        return ast.parse(content, filename=logical_path)
    except SyntaxError as exc:
        raise BuildError(f"Python inválido para extração estática: {logical_path}") from exc


def _literal_assignment(module: ast.Module, name: str) -> object:
    for statement in module.body:
        target: ast.expr | None = None
        value: ast.expr | None = None
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            target, value = statement.targets[0], statement.value
        elif isinstance(statement, ast.AnnAssign):
            target, value = statement.target, statement.value
        if isinstance(target, ast.Name) and target.id == name and value is not None:
            try:
                return ast.literal_eval(value)
            except (TypeError, ValueError):
                return _UNRESOLVED
    return _UNRESOLVED


def _method_node(class_node: ast.ClassDef, name: str) -> ast.FunctionDef | None:
    return next(
        (
            item
            for item in class_node.body
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            and item.name == name
        ),
        None,
    )


def _method_return_literal(class_node: ast.ClassDef, name: str) -> object:
    method = _method_node(class_node, name)
    if method is None:
        return _MISSING
    returns = [item for item in method.body if isinstance(item, ast.Return)]
    if len(returns) != 1 or returns[0].value is None:
        return _UNRESOLVED
    try:
        return ast.literal_eval(returns[0].value)
    except (TypeError, ValueError):
        return _UNRESOLVED


class _Sentinel:
    pass


_MISSING = _Sentinel()
_UNRESOLVED = _Sentinel()


def _plugin_class_index(
    plugin_root: Path,
    root: Path,
) -> dict[str, tuple[str, ast.ClassDef]]:
    classes: dict[str, tuple[str, ast.ClassDef]] = {}
    for path in sorted(
        plugin_root.rglob("*.py"),
        key=lambda item: (item.as_posix().casefold(), item.as_posix()),
    ):
        logical_path = path.relative_to(root).as_posix()
        module = _parse_python(path, logical_path)
        for statement in module.body:
            if isinstance(statement, ast.ClassDef):
                classes[statement.name] = (logical_path, statement)
    return classes


def _registered_plugin_classes(module: ast.Module) -> tuple[tuple[str, bool], ...]:
    registrations: list[tuple[str, bool]] = []

    def visit(statements: list[ast.stmt], conditional: bool) -> None:
        for statement in statements:
            if isinstance(statement, (ast.Assign, ast.AnnAssign)):
                targets = (
                    statement.targets
                    if isinstance(statement, ast.Assign)
                    else [statement.target]
                )
                value = statement.value
                if (
                    any(
                        isinstance(target, ast.Name)
                        and target.id == "AVAILABLE_PLUGINS"
                        for target in targets
                    )
                    and isinstance(value, (ast.List, ast.Tuple))
                ):
                    for element in value.elts:
                        if isinstance(element, ast.Name):
                            registrations.append((element.id, conditional))
            if (
                isinstance(statement, ast.Expr)
                and isinstance(statement.value, ast.Call)
                and isinstance(statement.value.func, ast.Attribute)
                and isinstance(statement.value.func.value, ast.Name)
                and statement.value.func.value.id == "AVAILABLE_PLUGINS"
                and statement.value.func.attr == "append"
                and len(statement.value.args) == 1
                and isinstance(statement.value.args[0], ast.Name)
            ):
                registrations.append((statement.value.args[0].id, conditional))
            if isinstance(statement, ast.If):
                visit(statement.body, True)
                visit(statement.orelse, True)
            elif isinstance(statement, ast.Try):
                visit(statement.body, conditional)
                for handler in statement.handlers:
                    visit(handler.body, conditional)
                visit(statement.orelse, conditional)
                visit(statement.finalbody, conditional)

    visit(module.body, False)
    deduplicated: dict[str, bool] = {}
    for class_name, conditional in registrations:
        deduplicated[class_name] = deduplicated.get(class_name, False) or conditional
    return tuple(deduplicated.items())


def _strip_ts_comments(content: str) -> str:
    output: list[str] = []
    index = 0
    quote: str | None = None
    while index < len(content):
        current = content[index]
        following = content[index + 1] if index + 1 < len(content) else ""
        if quote is not None:
            output.append(current)
            if current == "\\" and following:
                output.append(following)
                index += 2
                continue
            if current == quote:
                quote = None
            index += 1
            continue
        if current in {"'", '"', "`"}:
            quote = current
            output.append(current)
            index += 1
            continue
        if current == "/" and following == "/":
            index += 2
            while index < len(content) and content[index] not in "\r\n":
                index += 1
            continue
        if current == "/" and following == "*":
            end = content.find("*/", index + 2)
            if end < 0:
                return "".join(output)
            index = end + 2
            continue
        output.append(current)
        index += 1
    return "".join(output)


def _ts_object(content: str, name: str) -> str:
    match = re.search(
        rf"\b(?:export\s+)?const\s+{re.escape(name)}(?:\s*:[^=]+)?\s*=\s*\{{",
        content,
    )
    if match is None:
        raise BuildError(f"Constante TypeScript ausente: {name}")
    start = match.end() - 1
    depth = 0
    quote: str | None = None
    index = start
    while index < len(content):
        current = content[index]
        following = content[index + 1] if index + 1 < len(content) else ""
        if quote is not None:
            if current == "\\" and following:
                index += 2
                continue
            if current == quote:
                quote = None
            index += 1
            continue
        if current in {"'", '"', "`"}:
            quote = current
        elif current == "{":
            depth += 1
        elif current == "}":
            depth -= 1
            if depth == 0:
                return content[start + 1 : index]
        index += 1
    raise BuildError(f"Constante TypeScript não fechada: {name}")


def _ts_string_map(
    body: str,
    constant: str,
    unresolved: list[str],
) -> dict[str, str]:
    result: dict[str, str] = {}
    entry = re.compile(r"([A-Za-z_][\w]*)\s*:\s*(['\"])([^'\"]+)\2\s*,?")
    consumed = entry.sub("", body)
    for match in entry.finditer(body):
        result[match.group(1)] = match.group(3)
    if re.sub(r"[\s,]", "", consumed):
        unresolved.append(constant)
    return dict(sorted(result.items()))


def _ts_number_map(
    body: str,
    constant: str,
    unresolved: list[str],
) -> dict[str, int | float]:
    result: dict[str, int | float] = {}
    entry = re.compile(r"([A-Za-z_][\w]*)\s*:\s*(-?\d+(?:\.\d+)?)\s*,?")
    consumed = entry.sub("", body)
    for match in entry.finditer(body):
        raw = match.group(2)
        result[match.group(1)] = float(raw) if "." in raw else int(raw)
    if re.sub(r"[\s,]", "", consumed):
        unresolved.append(constant)
    return dict(sorted(result.items()))


def _ts_dimensions(
    body: str,
    unresolved: list[str],
) -> dict[str, dict[str, int]]:
    result: dict[str, dict[str, int]] = {}
    outer = re.compile(r"([A-Za-z_][\w]*)\s*:\s*\{([^{}]*)\}\s*,?")
    consumed = outer.sub("", body)
    for match in outer.finditer(body):
        size = match.group(1)
        fields: dict[str, int] = {}
        for field in ("cols", "rows"):
            field_match = re.search(rf"\b{field}\s*:\s*(\d+)\b", match.group(2))
            if field_match is None:
                unresolved.append(f"WIDGET_SIZE_DIMENSIONS.{size}.{field}")
            else:
                fields[field] = int(field_match.group(1))
        if len(fields) == 2:
            result[size] = fields
    if re.sub(r"[\s,]", "", consumed):
        unresolved.append("WIDGET_SIZE_DIMENSIONS")
    return dict(sorted(result.items()))


def _widget_types(content: str, unresolved: list[str]) -> tuple[str, ...]:
    match = re.search(
        r"\bexport\s+type\s+WidgetType\s*=\s*([^\r\n;]+)",
        content,
    )
    if match is None:
        unresolved.append("WidgetType")
        return ()
    expression = match.group(1)
    values = tuple(re.findall(r"['\"]([^'\"]+)['\"]", expression))
    residue = re.sub(r"['\"][^'\"]+['\"]", "", expression)
    if re.sub(r"[\s|]", "", residue):
        unresolved.append("WidgetType")
    return values


def _python_dict_constant(
    module: ast.Module,
    name: str,
    unresolved: list[str],
) -> dict[str, object]:
    value = _literal_assignment(module, name)
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        unresolved.append(name)
        return {}
    return dict(sorted(value.items()))


def _extract_routes(module: ast.Module, unresolved: list[str]) -> tuple[tuple[str, str], ...]:
    routes: list[tuple[str, str]] = []
    for node in ast.walk(module):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if (
                isinstance(decorator, ast.Call)
                and isinstance(decorator.func, ast.Attribute)
                and isinstance(decorator.func.value, ast.Name)
                and decorator.func.value.id == "app"
                and decorator.func.attr in {"get", "post", "delete"}
            ):
                if (
                    len(decorator.args) == 1
                    and isinstance(decorator.args[0], ast.Constant)
                    and isinstance(decorator.args[0].value, str)
                ):
                    routes.append(
                        (decorator.func.attr.upper(), decorator.args[0].value)
                    )
                else:
                    unresolved.append(f"api_routes.{node.name}")
    return tuple(sorted(set(routes)))


def _extract_socket_handlers(
    module: ast.Module,
    unresolved: list[str],
) -> tuple[str, ...]:
    handlers: list[str] = []
    for node in ast.walk(module):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if (
                isinstance(decorator, ast.Attribute)
                and isinstance(decorator.value, ast.Name)
                and decorator.value.id == "sio"
                and decorator.attr == "event"
            ):
                handlers.append(node.name)
            elif (
                isinstance(decorator, ast.Call)
                and isinstance(decorator.func, ast.Attribute)
                and isinstance(decorator.func.value, ast.Name)
                and decorator.func.value.id == "sio"
                and decorator.func.attr == "on"
            ):
                handlers.append(node.name)
    return _sort_strings(handlers)


def extract_repository_facts(root: Path) -> dict[str, object]:
    paths = {
        "plugin_init": "services/nexus-core/plugins/__init__.py",
        "plugin_base": "services/nexus-core/plugins/base.py",
        "shared_types": "packages/shared-types/src/index.ts",
        "layout_grid": "services/nexus-core/layout_grid.py",
        "llm": "services/nexus-core/llm.py",
        "system_prompt": "services/nexus-core/prompts/system_prompt.py",
        "api_routes": "services/nexus-core/api_routes.py",
        "socket_handlers": "services/nexus-core/socket_handlers.py",
        "readme": "README.md",
    }
    resolved = {
        name: root.joinpath(*PurePosixPath(logical).parts)
        for name, logical in paths.items()
    }
    for name, path in resolved.items():
        if not path.is_file() or path.is_symlink():
            raise BuildError(f"Fonte de fatos inexistente: {paths[name]}")

    unresolved: list[str] = []
    plugin_root = resolved["plugin_init"].parent
    classes = _plugin_class_index(plugin_root, root)
    plugin_init_module = _parse_python(resolved["plugin_init"], paths["plugin_init"])
    base_entry = classes.get("BasePlugin")
    if base_entry is None:
        raise BuildError("Classe base de plugins ausente: BasePlugin")
    base_class = base_entry[1]
    base_defaults = {
        "widget_type": _method_return_literal(base_class, "widget_type"),
        "is_singleton": _method_return_literal(base_class, "is_singleton"),
        "get_actions": _method_return_literal(base_class, "get_actions"),
    }

    plugins: list[dict[str, object]] = []
    commands: list[dict[str, object]] = []
    for class_name, conditional in _registered_plugin_classes(plugin_init_module):
        indexed = classes.get(class_name)
        if indexed is None:
            unresolved.append(f"plugins.{class_name}")
            continue
        source, class_node = indexed
        values: dict[str, object] = {}
        for property_name in ("namespace", "widget_type", "is_singleton"):
            value = _method_return_literal(class_node, property_name)
            if value is _MISSING:
                value = base_defaults.get(property_name, _UNRESOLVED)
            if value is _UNRESOLVED or (
                property_name == "namespace" and not isinstance(value, str)
            ):
                unresolved.append(f"{class_name}.{property_name}")
                value = None
            values[property_name] = value
        registration = "windows_candidate" if conditional else "unconditional"
        runtime_status = (
            CheckStatus.NOT_VERIFIED_EXTERNAL.value
            if conditional
            else "DECLARED_STATIC"
        )
        plugins.append(
            {
                "class": class_name,
                "source": source,
                "namespace": values["namespace"],
                "widget_type": values["widget_type"],
                "is_singleton": values["is_singleton"],
                "registration": registration,
                "runtime_status": runtime_status,
            }
        )

        actions = _method_return_literal(class_node, "get_actions")
        if actions is _MISSING:
            actions = base_defaults["get_actions"]
        if not isinstance(actions, list):
            unresolved.append(f"{class_name}.get_actions")
            continue
        namespace = values["namespace"]
        for action_spec in actions:
            if not isinstance(action_spec, dict):
                unresolved.append(f"{class_name}.get_actions")
                continue
            action = action_spec.get("action")
            scope = action_spec.get("scope")
            args_schema = action_spec.get("args_schema", {})
            if (
                not isinstance(namespace, str)
                or not isinstance(action, str)
                or scope not in {"global", "instance"}
                or not isinstance(args_schema, dict)
                or not all(isinstance(key, str) for key in args_schema)
            ):
                unresolved.append(f"{class_name}.get_actions")
                continue
            commands.append(
                {
                    "command": f"{namespace}.{action}",
                    "namespace": namespace,
                    "action": action,
                    "scope": scope,
                    "required_args": _sort_strings(args_schema),
                    "registration": registration,
                    "runtime_status": runtime_status,
                }
            )

    shared_content = _strip_ts_comments(
        _read_utf8(resolved["shared_types"], paths["shared_types"])
    )
    widget_types = _widget_types(shared_content, unresolved)
    default_widget_size = _ts_string_map(
        _ts_object(shared_content, "DEFAULT_WIDGET_SIZE"),
        "DEFAULT_WIDGET_SIZE",
        unresolved,
    )
    widget_size_dimensions = _ts_dimensions(
        _ts_object(shared_content, "WIDGET_SIZE_DIMENSIONS"),
        unresolved,
    )
    grid_geometry = _ts_number_map(
        _ts_object(shared_content, "GRID_GEOMETRY"),
        "GRID_GEOMETRY",
        unresolved,
    )

    layout_module = _parse_python(resolved["layout_grid"], paths["layout_grid"])
    backend_sizes = _python_dict_constant(
        layout_module,
        "DEFAULT_WIDGET_SIZES",
        unresolved,
    )
    llm_module = _parse_python(resolved["llm"], paths["llm"])
    gemini_models = _python_dict_constant(llm_module, "GEMINI_MODELS", unresolved)
    default_model = _literal_assignment(llm_module, "_DEFAULT_MODEL")
    if not isinstance(default_model, str):
        unresolved.append("_DEFAULT_MODEL")
        default_model = None
    prompt_module = _parse_python(resolved["system_prompt"], paths["system_prompt"])
    prompt_version = _literal_assignment(prompt_module, "PROMPT_VERSION")
    if not isinstance(prompt_version, str):
        unresolved.append("PROMPT_VERSION")
        prompt_version = None
    routes = _extract_routes(
        _parse_python(resolved["api_routes"], paths["api_routes"]),
        unresolved,
    )
    socket_handlers = _extract_socket_handlers(
        _parse_python(resolved["socket_handlers"], paths["socket_handlers"]),
        unresolved,
    )

    readme = _read_utf8(resolved["readme"], paths["readme"])
    plugin_claim_line = next(
        (
            line
            for line in readme.splitlines()
            if line.strip().lower().startswith("plugins disponíveis:")
        ),
        "",
    )
    readme_plugins = _sort_strings(
        value
        for value in re.findall(r"`([A-Za-z_][\w]*)`", plugin_claim_line)
    )
    readme_plugin_files = _sort_strings(
        re.findall(
            r"`(services/nexus-core/plugins/[A-Za-z0-9_./-]+\.py)`",
            readme,
        )
    )

    plugin_facts = tuple(
        sorted(
            plugins,
            key=lambda item: (
                str(item["namespace"]).casefold(),
                str(item["class"]).casefold(),
            ),
        )
    )
    command_facts = tuple(
        sorted(commands, key=lambda item: str(item["command"]))
    )
    return {
        "plugins": plugin_facts,
        "conditional_plugins": tuple(
            item for item in plugin_facts if item["registration"] == "windows_candidate"
        ),
        "widget_types": widget_types,
        "default_widget_size": default_widget_size,
        "widget_size_dimensions": widget_size_dimensions,
        "grid_geometry": grid_geometry,
        "backend_default_widget_sizes": backend_sizes,
        "command_registry": command_facts,
        "gemini_models": gemini_models,
        "default_model": default_model,
        "prompt_version": prompt_version,
        "rest_endpoints": routes,
        "socket_handlers": socket_handlers,
        "readme_plugins": readme_plugins,
        "readme_plugin_files": readme_plugin_files,
        "source_paths": _sort_strings(paths.values()),
        "unresolved": _sort_strings(unresolved),
    }


def _require_fact_tuple(facts: dict[str, object], key: str) -> tuple[Any, ...]:
    value = facts.get(key)
    if not isinstance(value, tuple):
        raise BuildError(f"Fato de repositório inválido: {key}")
    return value


def evaluate_known_conflicts(
    conflicts: dict[str, object],
    facts: dict[str, object],
) -> tuple[dict[str, object], ...]:
    unresolved = _require_fact_tuple(facts, "unresolved")
    if unresolved:
        raise BuildError(
            f"Declaração estática não resolvida: {str(unresolved[0])}"
        )
    if facts.get("default_widget_size") != facts.get("backend_default_widget_sizes"):
        raise BuildError("Consistência de tamanhos divergente entre frontend e backend")
    models = facts.get("gemini_models")
    if not isinstance(models, dict) or facts.get("default_model") not in models:
        raise BuildError("Modelo padrão ausente de GEMINI_MODELS")

    raw_conflicts = conflicts.get("conflicts")
    if conflicts.get("version") != 1 or not isinstance(raw_conflicts, list):
        raise BuildError("known_conflicts.json inválido")
    source_paths = set(_require_fact_tuple(facts, "source_paths"))
    plugins = _require_fact_tuple(facts, "plugins")
    readme_plugins = set(_require_fact_tuple(facts, "readme_plugins"))
    registry = {
        item.get("namespace")
        for item in plugins
        if isinstance(item, dict) and isinstance(item.get("namespace"), str)
    }
    missing = _sort_strings(registry - readme_plugins)
    extra = _sort_strings(readme_plugins - registry)

    evaluated: list[dict[str, object]] = []
    for raw in raw_conflicts:
        if not isinstance(raw, dict):
            raise BuildError("known_conflicts.json inválido")
        conflict_id = raw.get("id")
        sources = raw.get("sources")
        expected = (
            _EXPECTED_CONFLICT_SHAPES.get(conflict_id)
            if isinstance(conflict_id, str)
            else None
        )
        if (
            expected is None
            or not isinstance(sources, list)
            or not all(isinstance(source, str) for source in sources)
            or not set(sources).issubset(source_paths)
            or missing != expected["missing_from_readme"]
            or extra != expected["extra_in_readme"]
        ):
            raise BuildError(f"CONFLICT_REVIEW_REQUIRED: {conflict_id}")
        result = dict(raw)
        result["missing_from_readme"] = missing
        result["extra_in_readme"] = extra
        evaluated.append(result)
    return tuple(evaluated)
