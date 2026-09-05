"""Narrow AST policy for experimental package backends.

This is defense in depth for the controlled TCC package format. It is not a
general Python sandbox or a replacement for an OS privilege boundary.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from types import CodeType


MAX_PACKAGE_LINES = 300
MAX_PACKAGE_AST_NODES = 2_500

_BLOCKED_NODES = (
    ast.AsyncFor,
    ast.AsyncFunctionDef,
    ast.AsyncWith,
    ast.Await,
    ast.Global,
    ast.Import,
    ast.ImportFrom,
    ast.Lambda,
    ast.Nonlocal,
    ast.With,
    ast.Yield,
    ast.YieldFrom,
)

_BLOCKED_NAMES = frozenset({
    "breakpoint",
    "compile",
    "delattr",
    "dir",
    "eval",
    "exec",
    "getattr",
    "globals",
    "help",
    "input",
    "locals",
    "memoryview",
    "open",
    "setattr",
    "super",
    "type",
    "vars",
})


@dataclass(frozen=True)
class PackageSourceValidation:
    safe: bool
    violations: tuple[str, ...]
    compiled_code: CodeType | None = None


class _PolicyVisitor(ast.NodeVisitor):
    def __init__(self):
        self.violations: list[str] = []

    def generic_visit(self, node):
        if isinstance(node, _BLOCKED_NODES):
            self.violations.append(f"blocked-syntax:{type(node).__name__}")
        super().generic_visit(node)

    def visit_Name(self, node: ast.Name):
        if node.id.startswith("_") or node.id in _BLOCKED_NAMES:
            self.violations.append("blocked-name")
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute):
        if node.attr.startswith("_") or node.attr in {"format", "format_map"}:
            self.violations.append("blocked-attribute")
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef):
        if node.name.startswith("_"):
            self.violations.append("blocked-function-name")
        if node.decorator_list or node.args.defaults or any(node.args.kw_defaults):
            self.violations.append("function-decoration-or-default")
        if node.returns is not None or any(
            argument.annotation is not None
            for argument in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)
        ):
            self.violations.append("function-annotation")
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef):
        if node.bases or node.keywords or node.decorator_list or node.name.startswith("_"):
            self.violations.append("class-inheritance-or-decoration")
        if any(not isinstance(item, (ast.FunctionDef, ast.Pass)) for item in node.body):
            self.violations.append("class-level-execution")
        self.generic_visit(node)


def validate_package_source(source: bytes) -> PackageSourceValidation:
    if not isinstance(source, bytes):
        raise TypeError("package source must be bytes")
    try:
        text = source.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return PackageSourceValidation(False, ("invalid-utf8",))
    if len(text.splitlines()) > MAX_PACKAGE_LINES:
        return PackageSourceValidation(False, ("too-many-lines",))
    try:
        tree = ast.parse(text, mode="exec")
    except (SyntaxError, ValueError, RecursionError):
        return PackageSourceValidation(False, ("invalid-python",))
    if len(list(ast.walk(tree))) > MAX_PACKAGE_AST_NODES:
        return PackageSourceValidation(False, ("too-many-ast-nodes",))

    violations = []
    for statement in tree.body:
        is_docstring = (
            isinstance(statement, ast.Expr)
            and isinstance(statement.value, ast.Constant)
            and isinstance(statement.value.value, str)
        )
        if not isinstance(statement, (ast.FunctionDef, ast.ClassDef)) and not is_docstring:
            violations.append("module-level-execution")
    visitor = _PolicyVisitor()
    try:
        visitor.visit(tree)
    except RecursionError:
        return PackageSourceValidation(False, ("ast-too-deep",))
    violations.extend(visitor.violations)
    unique = tuple(sorted(set(violations)))
    if unique:
        return PackageSourceValidation(False, unique)
    try:
        compiled = compile(tree, "<nexus-package>", "exec", dont_inherit=True)
    except (SyntaxError, ValueError, RecursionError):
        return PackageSourceValidation(False, ("compile-failed",))
    return PackageSourceValidation(True, (), compiled)
