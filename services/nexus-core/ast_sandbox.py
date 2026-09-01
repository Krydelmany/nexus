"""
Nexus Core — AST Sandbox
Validação e compilação segura de código gerado pelo LLM para plugins dinâmicos.

Três camadas de proteção (defesa em profundidade):
  1. AST pre-check     — rejeita código obviamente perigoso antes de compilar
  2. RestrictedPython  — reescreve a AST antes de compilar, restringindo
                         capacidades (atributos, builtins, imports) em runtime
  3. Subprocesso + kill — a execução final ocorre em um processo do SO separado
                         (execute_generate_isolated()), que é MORTO no timeout.
                         Só um processo separado mata código CPU-bound; uma
                         thread (asyncio.to_thread) não pode ser interrompida.

Limite honesto: o subprocesso roda como o MESMO usuário — ele limita *tempo de
execução*, não é uma fronteira de privilégio. Isolamento de SO real (cgroups,
seccomp, container) está fora do escopo deste TCC; a aprovação humana
(human-in-the-loop) é a defesa final e a única infalível.

Referência: RestrictedPython 8.1 (Zope Foundation) — zopefoundation/RestrictedPython
"""

import ast
import asyncio
import builtins
import hashlib
import json
import os
import subprocess
import sys
import textwrap
import time
from typing import TypedDict

from RestrictedPython import (
    PrintCollector,
    compile_restricted,
    safe_builtins,
    safe_globals,
)
from RestrictedPython.Guards import safer_getattr

# ---------------------------------------------------------------------------
# Configuração do sandbox
# ---------------------------------------------------------------------------

# Imports permitidos explicitamente no código do usuário (AST check)
ALLOWED_IMPORTS: frozenset[str] = frozenset({
    'math', 'datetime', 'json', 're', 'string', 'collections', 'decimal',
})

# Imports completamente bloqueados em runtime (defesa em profundidade)
# O AST check já bloqueia estes; aqui é a segunda camada
BLOCKED_RUNTIME_IMPORTS: frozenset[str] = frozenset({
    'os', 'sys', 'subprocess', 'socket', 'shutil', 'pathlib',
    'pickle', 'shelve', 'importlib', 'ctypes', 'multiprocessing',
    'threading', 'signal', 'resource', 'pty', 'atexit', 'fcntl',
    'posix', 'nt', 'winreg', 'wincon', 'msvcrt',
})

# Chamadas bloqueadas pelo AST check
BLOCKED_CALLS: frozenset[str] = frozenset({
    'exec', 'eval', 'compile', '__import__', 'open', 'input',
    'breakpoint', 'exit', 'quit', 'reload',
    'getattr', 'setattr', 'delattr',
    'globals', 'locals', 'vars', 'dir',
})

# Atributos dunder bloqueados pelo AST check
BLOCKED_ATTRIBUTES: frozenset[str] = frozenset({
    '__class__', '__bases__', '__mro__', '__subclasses__',
    '__globals__', '__builtins__', '__code__', '__closure__',
    '__import__', '__reduce__', '__reduce_ex__',
    '__init_subclass__', '__set_name__', '__dict__',
})

MAX_LINES = 50
MAX_AST_NODES = 200
SANDBOX_POLICY_VERSION = "1.0.0"


# ---------------------------------------------------------------------------
# Tipo de retorno
# ---------------------------------------------------------------------------

class SandboxAnalysis(TypedDict):
    safe: bool
    violations: list[str]
    checks: dict[str, bool]
    compiled_code: object | None       # bytecode RestrictedPython, ou None
    restricted_globals: dict | None    # globals prontos para exec(), ou None
    stage_violations: dict[str, list[str]]
    stage_durations_ms: dict[str, int]


# ---------------------------------------------------------------------------
# Guards para RestrictedPython 8.1
# ---------------------------------------------------------------------------

def _restricted_import(name, glb=None, loc=None, fromlist=(), level=0):
    """
    __import__ customizado: permite imports da stdlib exceto os perigosos.
    O AST check já bloqueou os não-permitidos; aqui é defesa em profundidade.
    """
    top = name.split('.')[0]
    if top in BLOCKED_RUNTIME_IMPORTS:
        raise ImportError(f"Import bloqueado: '{name}'")
    return builtins.__import__(name, glb, loc, fromlist, level)


def _write_guard(obj):
    """Guard para atribuições. Bloqueia escrita em classes."""
    if isinstance(obj, type):
        raise TypeError("Atribuição a classes não é permitida no sandbox")
    return obj


def _inplacevar_(op: str, x, y):
    """Guard para operações in-place (+=, -=, etc.)."""
    _OPS = {
        '+=': lambda a, b: a + b,
        '-=': lambda a, b: a - b,
        '*=': lambda a, b: a * b,
        '/=': lambda a, b: a / b,
        '//=': lambda a, b: a // b,
        '%=': lambda a, b: a % b,
        '**=': lambda a, b: a ** b,
    }
    if op not in _OPS:
        raise TypeError(f"Operação in-place '{op}' não permitida no sandbox")
    return _OPS[op](x, y)


# ---------------------------------------------------------------------------
# Camada 1: AST pre-check
# ---------------------------------------------------------------------------

class _ASTChecker(ast.NodeVisitor):
    """
    Visitor que percorre a AST e coleta violações.
    Conservador: rejeita na dúvida.
    """

    def __init__(self):
        self.violations: list[str] = []
        self.node_count = 0
        self.has_generate_func = False

    def generic_visit(self, node: ast.AST):
        self.node_count += 1
        if self.node_count > MAX_AST_NODES:
            if not any('complexo' in v for v in self.violations):
                self.violations.append(
                    f"Código excessivamente complexo (>{MAX_AST_NODES} nós na AST)"
                )
            return
        super().generic_visit(node)

    def visit_Import(self, node: ast.Import):
        for alias in node.names:
            top = alias.name.split('.')[0]
            if top not in ALLOWED_IMPORTS:
                self.violations.append(f"Import não permitido: '{alias.name}'")
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom):
        module = node.module or ''
        top = module.split('.')[0]
        if top not in ALLOWED_IMPORTS:
            self.violations.append(f"Import não permitido: 'from {module}'")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call):
        name = None
        if isinstance(node.func, ast.Name):
            name = node.func.id
        elif isinstance(node.func, ast.Attribute):
            name = node.func.attr
        if name and name in BLOCKED_CALLS:
            self.violations.append(f"Chamada bloqueada: '{name}()'")
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute):
        if node.attr in BLOCKED_ATTRIBUTES:
            self.violations.append(f"Acesso a atributo bloqueado: '.{node.attr}'")
        self.generic_visit(node)

    def visit_With(self, node: ast.With):
        self.violations.append("Bloco 'with' não é permitido no sandbox")
        self.generic_visit(node)

    def visit_While(self, node: ast.While):
        if isinstance(node.test, ast.Constant) and node.test.value is True:
            has_break = any(isinstance(n, ast.Break) for n in ast.walk(node))
            if not has_break:
                self.violations.append(
                    "'while True' sem break explícito — loop infinito potencial"
                )
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef):
        self.violations.append(
            f"Definição de classe '{node.name}' não é permitida no sandbox"
        )
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef):
        if node.name == 'generate':
            self.has_generate_func = True
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef


def _ast_precheck(code: str) -> list[str]:
    """Executa o pre-check de AST. Retorna lista de violações (vazia = ok)."""
    violations: list[str] = []

    lines = code.strip().splitlines()
    if len(lines) > MAX_LINES:
        violations.append(
            f"Código excede {MAX_LINES} linhas ({len(lines)} encontradas)"
        )
        return violations

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        violations.append(f"Erro de sintaxe: {exc.msg} (linha {exc.lineno})")
        return violations

    checker = _ASTChecker()
    checker.visit(tree)
    violations.extend(checker.violations)

    if not checker.has_generate_func:
        violations.append(
            "Função 'generate()' não encontrada — o código deve definir generate()"
        )

    return violations


# ---------------------------------------------------------------------------
# Camada 2: RestrictedPython compile
# ---------------------------------------------------------------------------

def _build_restricted_globals() -> dict:
    """
    Constrói o dict de globals restrito para execução via RestrictedPython 8.1.
    safe_builtins é conservador — adiciona explicitamente as funções puras seguras
    que não estão nele por padrão (sum, list, dict, set, enumerate, etc.).
    """
    rg = dict(safe_globals)
    rg['__builtins__'] = dict(safe_builtins)
    rg['__builtins__']['__import__'] = _restricted_import

    # Funções puras que safe_builtins não inclui por padrão
    extra_safe = {
        'sum': sum, 'list': list, 'dict': dict, 'set': set,
        'enumerate': enumerate, 'map': map, 'filter': filter,
        'reversed': reversed, 'any': any, 'all': all,
        'max': max, 'min': min, 'next': next, 'iter': iter,
        'print': print, 'vars': vars,
    }
    rg['__builtins__'].update(extra_safe)

    # Guards obrigatórios para o bytecode gerado pelo RestrictedPython
    rg['_getattr_'] = safer_getattr
    rg['_getiter_'] = iter
    rg['_getitem_'] = lambda obj, key: obj[key]
    rg['_inplacevar_'] = _inplacevar_
    rg['_write_'] = _write_guard
    rg['_print_'] = PrintCollector
    return rg


def _restricted_compile(code: str) -> tuple[object | None, list[str]]:
    """
    Compila o código via RestrictedPython.
    Retorna (bytecode, violações).
    """
    violations: list[str] = []
    try:
        byte_code = compile_restricted(code, '<dynamic_plugin>', 'exec')
        return byte_code, violations
    except SyntaxError as exc:
        violations.append(f"RestrictedPython rejeitou o código: {exc.msg}")
        return None, violations
    except Exception as exc:
        violations.append(f"Erro na compilação RestrictedPython: {exc}")
        return None, violations


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------

def sandbox_policy_metadata() -> dict[str, str]:
    """Versão e hash da política efetivamente aplicada pelo sandbox."""
    policy = {
        "allowed_imports": sorted(ALLOWED_IMPORTS),
        "blocked_runtime_imports": sorted(BLOCKED_RUNTIME_IMPORTS),
        "blocked_calls": sorted(BLOCKED_CALLS),
        "blocked_attributes": sorted(BLOCKED_ATTRIBUTES),
        "max_lines": MAX_LINES,
        "max_ast_nodes": MAX_AST_NODES,
        "timeout_seconds": DEFAULT_TIMEOUT_S if "DEFAULT_TIMEOUT_S" in globals() else 3.0,
    }
    serialized = json.dumps(policy, sort_keys=True, separators=(",", ":"))
    return {
        "policy_version": SANDBOX_POLICY_VERSION,
        "policy_sha256": hashlib.sha256(serialized.encode("utf-8")).hexdigest(),
    }

def validate(code: str) -> SandboxAnalysis:
    """
    Valida e compila código Python para execução no sandbox.

    Executa duas camadas estáticas:
      1. AST pre-check (rápido, conservador)
      2. compile_restricted via RestrictedPython 8.1

    Após validate() retornar safe=True, a execução deve ocorrer via
    execute_generate_isolated() (subprocesso com timeout), que é a 3ª camada.
    execute_generate() (síncrono, in-process) é o núcleo executado dentro do
    subprocesso — não chame direto no event loop sem proteção de timeout.

    Returns:
        SandboxAnalysis com safe, violations, checks, compiled_code, restricted_globals
    """
    code = textwrap.dedent(code).strip()
    all_violations: list[str] = []
    checks: dict[str, bool] = {}

    # Camada 1
    ast_started = time.perf_counter()
    ast_violations = _ast_precheck(code)
    ast_duration_ms = int((time.perf_counter() - ast_started) * 1000)
    checks['ast_precheck'] = len(ast_violations) == 0
    all_violations.extend(ast_violations)

    # Camada 2 (só se a camada 1 passou)
    compiled_code = None
    restricted_globals = None

    if checks['ast_precheck']:
        restricted_started = time.perf_counter()
        compiled_code, compile_violations = _restricted_compile(code)
        restricted_duration_ms = int((time.perf_counter() - restricted_started) * 1000)
        checks['restricted_python'] = len(compile_violations) == 0
        all_violations.extend(compile_violations)
        if checks['restricted_python']:
            restricted_globals = _build_restricted_globals()
    else:
        checks['restricted_python'] = False
        compile_violations = []
        restricted_duration_ms = 0

    safe = len(all_violations) == 0

    return SandboxAnalysis(
        safe=safe,
        violations=all_violations,
        checks=checks,
        compiled_code=compiled_code if safe else None,
        restricted_globals=restricted_globals if safe else None,
        stage_violations={
            'static_ast': ast_violations,
            'restricted_python': compile_violations,
        },
        stage_durations_ms={
            'static_ast': ast_duration_ms,
            'restricted_python': restricted_duration_ms,
        },
    )


def execute_generate(compiled_code: object, restricted_globals: dict) -> dict:
    """
    Executa a função generate() no ambiente restrito pré-compilado.

    Deve ser chamado APENAS após validate() retornar safe=True.
    Não implementa timeout nem isolamento de processo — roda in-process.
    Use execute_generate_isolated() em produção; esta função é o núcleo que
    aquele subprocesso executa (e é usada diretamente apenas em testes).

    Returns:
        dict retornado por generate()

    Raises:
        RuntimeError: se generate() não existir ou não retornar dict
        Exception: qualquer exceção lançada pelo código do usuário
    """
    exec(compiled_code, restricted_globals)  # noqa: S102

    generate_fn = restricted_globals.get('generate')
    if generate_fn is None:
        raise RuntimeError("Função 'generate()' não encontrada após execução")

    result = generate_fn()

    if not isinstance(result, dict):
        raise RuntimeError(
            f"generate() deve retornar um dict, recebeu {type(result).__name__}"
        )

    return result


# ---------------------------------------------------------------------------
# Camada 3: execução isolada em subprocesso (mata loops infinitos de verdade)
# ---------------------------------------------------------------------------

DEFAULT_TIMEOUT_S = 3.0
_CHILD_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sandbox_child.py')


class SandboxTimeout(Exception):
    """generate() excedeu o tempo limite — o subprocesso foi morto pelo SO."""


class SandboxError(Exception):
    """generate() falhou: código inseguro, exceção em runtime ou erro de protocolo."""


def _run_child(code: str, timeout: float) -> dict:
    """
    Bloqueante. Executa o código em um subprocesso e o MATA se exceder `timeout`.

    Diferente de asyncio.wait_for(asyncio.to_thread(...)), aqui há isolamento
    real: subprocess.run(timeout=...) chama process.kill() internamente no
    TimeoutExpired, então o processo — e qualquer loop CPU-bound dentro dele —
    é efetivamente terminado pelo SO, liberando o núcleo de CPU.

    PYTHONUTF8=1 garante stdin/stdout em UTF-8 no filho (importante no Windows).
    """
    payload = json.dumps({'code': code})
    env = {**os.environ, 'PYTHONUTF8': '1'}
    try:
        completed = subprocess.run(
            [sys.executable, _CHILD_SCRIPT],
            input=payload,
            capture_output=True,
            text=True,
            encoding='utf-8',
            timeout=timeout,
            cwd=os.path.dirname(_CHILD_SCRIPT),
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        raise SandboxTimeout(
            f"generate() não retornou em {timeout:g}s — subprocesso terminado"
        ) from exc

    stdout = (completed.stdout or '').strip()
    if not stdout:
        stderr_tail = (completed.stderr or '').strip()[-200:]
        raise SandboxError(
            f"subprocesso não retornou resultado (rc={completed.returncode}): {stderr_tail}"
        )

    # Defensivo: usa a última linha não vazia caso algo tenha escrito antes.
    last_line = stdout.splitlines()[-1]
    try:
        message = json.loads(last_line)
    except ValueError as exc:
        raise SandboxError(f"resposta inválida do subprocesso: {exc}") from exc

    status = message.get('status')
    if status == 'ok':
        result = message.get('result')
        if not isinstance(result, dict):
            raise SandboxError("generate() não retornou um dict")
        return result
    if status == 'unsafe':
        violations = '; '.join(message.get('violations', [])) or 'código inseguro'
        raise SandboxError(f"Código inseguro: {violations}")
    raise SandboxError(message.get('message', 'erro desconhecido no subprocesso'))


async def execute_generate_isolated(code: str, timeout: float = DEFAULT_TIMEOUT_S) -> dict:
    """
    Valida e executa generate() em um SUBPROCESSO isolado, morto no timeout.

    Esta é a forma correta de executar código dinâmico em produção. O filho
    revalida o código (defesa em profundidade) antes de executar, então o
    chamador não precisa ter chamado validate() de antemão — embora execute()
    em ai_dynamic.py ainda valide no processo pai para obter a análise da AST
    exibida no modal de aprovação.

    O subprocesso roda dentro de asyncio.to_thread apenas para não bloquear o
    event loop enquanto subprocess.run aguarda/mata o filho — a thread fica
    presa por no máximo `timeout`, nunca executando o código do usuário.

    Args:
        code:    fonte Python contendo a função generate()
        timeout: segundos antes de matar o subprocesso

    Returns:
        dict retornado por generate()

    Raises:
        SandboxTimeout: execução excedeu `timeout` (subprocesso morto)
        SandboxError:   código inseguro ou exceção durante a execução
    """
    return await asyncio.to_thread(_run_child, code, timeout)
