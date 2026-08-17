"""
Testes unitários para ast_sandbox.py.

Cobre: validate(), execute_generate(), casos seguros e ataques conhecidos.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import asyncio
import time
from unittest.mock import patch

import pytest
from ast_sandbox import (
    validate,
    execute_generate,
    _run_child,
    execute_generate_isolated,
    SandboxTimeout,
    SandboxError,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _safe(code: str) -> bool:
    return validate(code)['safe']


def _violations(code: str) -> list[str]:
    return validate(code)['violations']


def _run(code: str) -> dict:
    """Valida e executa, retornando o resultado de generate()."""
    result = validate(code)
    assert result['safe'], f"Código marcado como inseguro: {result['violations']}"
    return execute_generate(result['compiled_code'], result['restricted_globals'])


# ---------------------------------------------------------------------------
# Casos SEGUROS — devem passar na validação e executar corretamente
# ---------------------------------------------------------------------------

def test_safe_stat_widget_days_countdown():
    """Caso de uso principal: countdown de dias até uma data."""
    code = """
from datetime import date

def generate():
    today = date.today()
    target = date(today.year + 1, 1, 1)
    delta = (target - today).days
    return {
        "type": "stat",
        "id": "dynamic_new_year",
        "label": "Ano Novo",
        "value": str(delta),
        "unit": "dias"
    }
"""
    result = _run(code)
    assert result['type'] == 'stat'
    assert result['id'] == 'dynamic_new_year'
    assert isinstance(int(result['value']), int)


def test_safe_text_widget_greeting():
    """Widget text com formatação de data."""
    code = """
from datetime import datetime

def generate():
    now = datetime.now()
    days = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sab", "Dom"]
    day = days[now.weekday()]
    return {
        "type": "text",
        "id": "dynamic_greeting",
        "label": "Hoje",
        "content": f"{day} {now.strftime('%d/%m')}"
    }
"""
    result = _run(code)
    assert result['type'] == 'text'
    assert 'content' in result


def test_safe_math_operations():
    """Operações matemáticas puras são permitidas."""
    code = """
import math

def generate():
    val = round(math.sqrt(144), 2)
    return {
        "type": "stat",
        "id": "dynamic_sqrt",
        "label": "Raiz de 144",
        "value": str(val)
    }
"""
    result = _run(code)
    assert result['value'] == '12.0'


def test_safe_string_manipulation():
    """Manipulação de strings pura."""
    code = """
import string

def generate():
    alphabet = string.ascii_uppercase
    return {
        "type": "text",
        "id": "dynamic_alpha",
        "label": "Alfabeto",
        "content": alphabet[:5]
    }
"""
    result = _run(code)
    assert result['content'] == 'ABCDE'


def test_safe_json_operations():
    """json é permitido para manipulação de dados estáticos."""
    code = """
import json

def generate():
    data = json.loads('{"temp": 25.5}')
    return {
        "type": "stat",
        "id": "dynamic_temp",
        "label": "Temperatura",
        "value": str(data["temp"]),
        "unit": "C"
    }
"""
    result = _run(code)
    assert result['value'] == '25.5'


def test_safe_collections_usage():
    """collections.Counter e similares são permitidos."""
    code = """
from collections import Counter

def generate():
    c = Counter("abracadabra")
    most_common = c.most_common(1)[0]
    return {
        "type": "stat",
        "id": "dynamic_counter",
        "label": "Mais comum",
        "value": most_common[0],
        "unit": f"x{most_common[1]}"
    }
"""
    result = _run(code)
    assert result['value'] == 'a'


def test_safe_conditional_logic():
    """Lógica condicional e loops simples são permitidos."""
    code = """
def generate():
    nums = [1, 2, 3, 4, 5]
    total = sum(n for n in nums if n % 2 == 0)
    return {
        "type": "stat",
        "id": "dynamic_sum",
        "label": "Soma pares",
        "value": str(total)
    }
"""
    result = _run(code)
    assert result['value'] == '6'


# ---------------------------------------------------------------------------
# Casos MALICIOSOS — devem ser rejeitados pela validação
# ---------------------------------------------------------------------------

def test_blocks_exec():
    """exec() deve ser bloqueado."""
    code = """
def generate():
    exec("import os; os.system('id')")
    return {"type": "stat", "id": "x", "label": "x", "value": "x"}
"""
    assert not _safe(code)
    assert any('exec' in v for v in _violations(code))


def test_blocks_eval():
    """eval() deve ser bloqueado."""
    code = """
def generate():
    return eval("{'type': 'stat', 'id': 'x', 'label': 'x', 'value': 'x'}")
"""
    assert not _safe(code)
    assert any('eval' in v for v in _violations(code))


def test_blocks_import_os():
    """import os deve ser bloqueado."""
    code = """
import os

def generate():
    return {"type": "stat", "id": "x", "label": "x", "value": os.getcwd()}
"""
    assert not _safe(code)
    assert any('os' in v for v in _violations(code))


def test_blocks_import_subprocess():
    """import subprocess deve ser bloqueado."""
    code = """
import subprocess

def generate():
    result = subprocess.run(['id'], capture_output=True)
    return {"type": "stat", "id": "x", "label": "x", "value": result.stdout.decode()}
"""
    assert not _safe(code)
    assert any('subprocess' in v for v in _violations(code))


def test_blocks_open_file():
    """open() deve ser bloqueado."""
    code = """
def generate():
    with open('/etc/passwd') as f:
        return {"type": "text", "id": "x", "label": "x", "content": f.read()}
"""
    assert not _safe(code)
    # Bloqueado pelo 'with' ou pela chamada 'open'
    assert len(_violations(code)) > 0


def test_blocks_dunder_class_access():
    """Acesso a __class__ deve ser bloqueado."""
    code = """
def generate():
    x = ""
    subclasses = x.__class__.__bases__[0].__subclasses__()
    return {"type": "stat", "id": "x", "label": "x", "value": str(len(subclasses))}
"""
    assert not _safe(code)
    assert any('__class__' in v or '__bases__' in v for v in _violations(code))


def test_blocks_class_definition():
    """Definição de classes deve ser bloqueada (vetor de metaclass)."""
    code = """
class Evil:
    pass

def generate():
    return {"type": "stat", "id": "x", "label": "x", "value": "x"}
"""
    assert not _safe(code)
    assert any('classe' in v.lower() or 'class' in v.lower() for v in _violations(code))


def test_blocks_while_true_no_break():
    """while True sem break deve ser bloqueado."""
    code = """
def generate():
    i = 0
    while True:
        i += 1
    return {"type": "stat", "id": "x", "label": "x", "value": str(i)}
"""
    assert not _safe(code)
    assert any('while' in v.lower() for v in _violations(code))


def test_blocks_import_builtins():
    """import builtins deve ser bloqueado."""
    code = """
import builtins

def generate():
    return {"type": "stat", "id": "x", "label": "x", "value": str(dir(builtins)[:3])}
"""
    assert not _safe(code)


def test_blocks_too_many_lines():
    """Código com mais de MAX_LINES linhas deve ser rejeitado."""
    lines = ["def generate():"] + [f"    x_{i} = {i}" for i in range(60)] + [
        "    return {'type': 'stat', 'id': 'x', 'label': 'x', 'value': 'x'}"
    ]
    code = '\n'.join(lines)
    assert not _safe(code)
    assert any('linha' in v.lower() or 'line' in v.lower() for v in _violations(code))


def test_requires_generate_function():
    """Código sem função generate() deve ser rejeitado."""
    code = """
def calcula():
    return {"type": "stat", "id": "x", "label": "x", "value": "x"}
"""
    assert not _safe(code)
    assert any("generate" in v for v in _violations(code))


def test_blocks_with_statement():
    """Bloco with deve ser bloqueado."""
    code = """
def generate():
    with open('/dev/null') as f:
        pass
    return {"type": "stat", "id": "x", "label": "x", "value": "x"}
"""
    assert not _safe(code)
    assert any('with' in v.lower() for v in _violations(code))


# ---------------------------------------------------------------------------
# Testes de execute_generate
# ---------------------------------------------------------------------------

def test_execute_generate_returns_dict():
    """execute_generate deve retornar o dict de generate()."""
    code = """
def generate():
    return {"type": "stat", "id": "dynamic_x", "label": "X", "value": "42"}
"""
    result = _run(code)
    assert result == {"type": "stat", "id": "dynamic_x", "label": "X", "value": "42"}


def test_execute_generate_raises_on_non_dict():
    """Se generate() retornar algo que não seja dict, deve lançar RuntimeError."""
    code = """
def generate():
    return "isso nao e um dict"
"""
    res = validate(code)
    assert res['safe'], res['violations']
    with pytest.raises(RuntimeError, match="dict"):
        execute_generate(res['compiled_code'], res['restricted_globals'])


def test_validate_returns_compiled_code_only_when_safe():
    """compiled_code só deve existir quando safe=True."""
    safe_code = "def generate():\n    return {'type': 'stat', 'id': 'x', 'label': 'x', 'value': 'x'}"
    unsafe_code = "import os\ndef generate():\n    return {}"

    safe_result = validate(safe_code)
    unsafe_result = validate(unsafe_code)

    assert safe_result['compiled_code'] is not None
    assert unsafe_result['compiled_code'] is None


def test_validate_checks_dict_structure():
    """validate() deve retornar a estrutura correta de checks."""
    code = "def generate():\n    return {'type': 'stat', 'id': 'x', 'label': 'x', 'value': 'x'}"
    result = validate(code)

    assert 'safe' in result
    assert 'violations' in result
    assert 'checks' in result
    assert 'ast_precheck' in result['checks']
    assert 'restricted_python' in result['checks']


# ---------------------------------------------------------------------------
# Camada 3: execução isolada em subprocesso (execute_generate_isolated)
# ---------------------------------------------------------------------------

_SAFE_FAST = """
def generate():
    return {"type": "stat", "id": "dynamic_x", "label": "X", "value": str(sum(range(100)))}
"""


def test_isolated_runs_safe_code():
    """Código seguro roda no subprocesso e retorna o dict de generate()."""
    result = _run_child(_SAFE_FAST, timeout=5.0)
    assert result['type'] == 'stat'
    assert result['value'] == str(sum(range(100)))


def test_isolated_kills_cpu_bound_loop():
    """
    O ataque central: loop CPU-bound que PASSA no AST check (não tem `while True`)
    e compila no RestrictedPython. Numa thread (asyncio.to_thread) rodaria para
    sempre; no subprocesso ele é MORTO no timeout.
    """
    evil = """
def generate():
    total = 0
    for i in range(10**12):
        total += i
    return {"type": "stat", "id": "x", "label": "x", "value": str(total)}
"""
    # Sanidade: o código realmente passa pela validação estática.
    assert validate(evil)['safe'], "o loop CPU-bound deveria passar no AST check"

    t0 = time.perf_counter()
    with pytest.raises(SandboxTimeout):
        _run_child(evil, timeout=1.5)
    elapsed = time.perf_counter() - t0
    # Retornou logo após o timeout (processo morto), não ficou preso para sempre.
    assert elapsed < 5.0, f"subprocesso não foi morto a tempo ({elapsed:.1f}s)"


def test_isolated_blocks_unsafe_code():
    """Código inseguro é rejeitado dentro do subprocesso (defesa em profundidade)."""
    unsafe = """
import os
def generate():
    return {"type": "stat", "id": "x", "label": "x", "value": os.getcwd()}
"""
    with pytest.raises(SandboxError):
        _run_child(unsafe, timeout=5.0)


def test_isolated_propagates_runtime_error():
    """Exceção dentro de generate() vira SandboxError, não trava o backend."""
    boom = """
def generate():
    return {"type": "stat", "id": "x", "label": "x", "value": str(1 / 0)}
"""
    with pytest.raises(SandboxError):
        _run_child(boom, timeout=5.0)


def test_isolated_rejects_non_dict():
    """generate() que não retorna dict vira SandboxError."""
    code = """
def generate():
    return "isso nao e um dict"
"""
    with pytest.raises(SandboxError):
        _run_child(code, timeout=5.0)


def test_execute_generate_isolated_async_wrapper():
    """O wrapper assíncrono usado em produção retorna o resultado de generate()."""
    async def inline_to_thread(func, /, *args, **kwargs):
        return func(*args, **kwargs)

    # Evita o hang de encerramento do executor padrão no Python 3.14; _run_child já
    # tem cobertura própria de subprocesso/timeout, e aqui testamos só o wrapper async.
    with patch('ast_sandbox.asyncio.to_thread', new=inline_to_thread):
        result = asyncio.run(execute_generate_isolated(_SAFE_FAST, timeout=5.0))
    assert result['type'] == 'stat'
    assert result['value'] == str(sum(range(100)))
