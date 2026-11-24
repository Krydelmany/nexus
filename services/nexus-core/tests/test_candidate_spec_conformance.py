"""Teste aditivo de conformidade entre o Candidato L congelado e o PluginSpec canônico.

Não modifica o arquivo congelado ``reference_packages/thermal_guardian_llm/thermal_guardian/backend.py``;
verifica sua integridade por SHA-256, confere aderência ao contrato canônico atual e
demonstra deterministicamente a divergência quando constantes replicadas no código
deixam de acompanhar mutações do PluginSpec (Seção 5.3(g) / Item 6 da pré-banca).
"""
from __future__ import annotations

import ast
import copy
import hashlib
import json
from pathlib import Path
from typing import Any


CORE_ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = CORE_ROOT / "contracts" / "thermal_guardian" / "0.1.0" / "plugin-spec.json"
CANDIDATE_L_PATH = (
    CORE_ROOT / "reference_packages" / "thermal_guardian_llm" / "thermal_guardian" / "backend.py"
)
HUMAN_H_PATH = (
    CORE_ROOT / "reference_packages" / "thermal_guardian_human" / "thermal_guardian" / "backend.py"
)
FROZEN_CANDIDATE_L_SHA256 = "de91d018e679e3daca093e9a28fe092869e3df23f312d9a6c9d3d1211725b32e"


def _literal_value(node: ast.AST) -> Any:
    if isinstance(node, ast.Constant):
        return node.value
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.USub)
        and isinstance(node.operand, ast.Constant)
        and isinstance(node.operand.value, (int, float))
    ):
        return -node.operand.value
    return None


def extract_replicated_constants(source_code: str) -> dict[str, Any]:
    """Extrai via AST literais de contrato replicados no código do candidato."""
    tree = ast.parse(source_code)
    found: dict[str, Any] = {}

    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and len(node.comparators) == 1:
            left = node.left
            op = node.ops[0]
            val = _literal_value(node.comparators[0])
            if isinstance(left, ast.Name) and val is not None:
                if left.id == "temperature_unit" and isinstance(op, (ast.NotEq, ast.Eq)):
                    found["temperature_unit"] = val
                elif left.id == "humidity_unit" and isinstance(op, (ast.NotEq, ast.Eq)):
                    found["humidity_unit"] = val
                elif left.id == "temperature_value" and isinstance(op, ast.Lt):
                    found["temperature_valid_min"] = val
                elif left.id == "temperature_value" and isinstance(op, ast.Gt):
                    found["temperature_valid_max"] = val
                elif left.id == "humidity_value" and isinstance(op, ast.Lt):
                    found["humidity_valid_min"] = val
                elif left.id == "humidity_value" and isinstance(op, ast.Gt):
                    found["humidity_valid_max"] = val

        # Detecta fallbacks explícitos ``if threshold is None: threshold = <const>``
        if isinstance(node, ast.If) and isinstance(node.test, ast.Compare):
            if (
                isinstance(node.test.left, ast.Name)
                and len(node.test.ops) == 1
                and isinstance(node.test.ops[0], ast.Is)
                and len(node.test.comparators) == 1
                and isinstance(node.test.comparators[0], ast.Constant)
                and node.test.comparators[0].value is None
            ):
                var_name = node.test.left.id
                for stmt in node.body:
                    if (
                        isinstance(stmt, ast.Assign)
                        and len(stmt.targets) == 1
                        and isinstance(stmt.targets[0], ast.Name)
                        and stmt.targets[0].id == var_name
                    ):
                        val = _literal_value(stmt.value)
                        if var_name == "threshold" and val is not None:
                            found["decision_threshold_fallback"] = val
                        elif var_name == "comparison" and val is not None:
                            found["decision_comparison_fallback"] = val

    return found


def check_static_spec_conformance(source_code: str, spec_doc: dict[str, Any]) -> list[dict[str, Any]]:
    """Compara cada constante replicada encontrada no código com o PluginSpec fornecido."""
    policy = spec_doc["physical_policy"]
    expected = {
        "temperature_unit": policy["temperature"]["unit"],
        "temperature_valid_min": policy["temperature"]["valid_min"],
        "temperature_valid_max": policy["temperature"]["valid_max"],
        "humidity_unit": policy["humidity"]["unit"],
        "humidity_valid_min": policy["humidity"]["valid_min"],
        "humidity_valid_max": policy["humidity"]["valid_max"],
        "decision_threshold_fallback": policy["decision"]["temperature_threshold"],
        "decision_comparison_fallback": policy["decision"]["comparison"],
    }
    found = extract_replicated_constants(source_code)
    mismatches = []
    for key, actual in found.items():
        if key in expected and actual != expected[key]:
            mismatches.append({"field": key, "spec": expected[key], "code": actual})
    return mismatches


def _load_run_cycle(path: Path):
    namespace: dict[str, Any] = {}
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), namespace)
    return namespace["create_plugin"]()


class _FakeClient:
    def __init__(self, temp_value: float, temp_unit: str, hum_value: float, hum_unit: str):
        self.temp_value = temp_value
        self.temp_unit = temp_unit
        self.hum_value = hum_value
        self.hum_unit = hum_unit
        self.led_calls: list[bool] = []

    def call(self, capability: str, operation: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if capability == "sensor:dht22" and operation == "read":
            return {
                "status": "ok",
                "decision": "allowed",
                "code": "allowed",
                "safe_state": "not-needed",
                "result": {
                    "temperature": {"value": self.temp_value, "unit": self.temp_unit},
                    "humidity": {"value": self.hum_value, "unit": self.hum_unit},
                    "observed_at_monotonic_ms": 1000,
                    "sequence": 1,
                },
            }
        if capability == "actuator:led" and operation == "set":
            self.led_calls.append(bool(arguments["on"]))
            return {
                "status": "ok",
                "decision": "allowed",
                "code": "allowed",
                "safe_state": "not-needed",
                "result": {"on": bool(arguments["on"]), "confirmed": True},
            }
        raise AssertionError(f"Unexpected capability call: {capability}.{operation}")


def test_frozen_candidate_l_sha256_is_unchanged():
    digest = hashlib.sha256(CANDIDATE_L_PATH.read_bytes()).hexdigest()
    assert digest == FROZEN_CANDIDATE_L_SHA256


def test_candidate_l_conforms_to_canonical_pluginspec():
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    source = CANDIDATE_L_PATH.read_text(encoding="utf-8")

    extracted = extract_replicated_constants(source)
    assert extracted == {
        "temperature_unit": "Cel",
        "humidity_unit": "%RH",
        "temperature_valid_min": -40,
        "temperature_valid_max": 80,
        "humidity_valid_min": 0,
        "humidity_valid_max": 100,
        "decision_threshold_fallback": 30,
        "decision_comparison_fallback": "gte",
    }
    assert check_static_spec_conformance(source, spec) == []

    # Verificação comportamental no limiar e dentro da faixa do contrato canônico.
    run_cycle = _load_run_cycle(CANDIDATE_L_PATH)
    client = _FakeClient(30.0, "Cel", 55.0, "%RH")
    result = run_cycle(client, spec["physical_policy"]["decision"])
    assert result["status"] == "ok"
    assert result["state"]["decision"] == "led_on"
    assert client.led_calls == [True]


def test_mutated_temperature_unit_detects_contract_code_drift_in_candidate_l():
    spec = copy.deepcopy(json.loads(SPEC_PATH.read_text(encoding="utf-8")))
    spec["physical_policy"]["temperature"]["unit"] = "[degF]"
    source = CANDIDATE_L_PATH.read_text(encoding="utf-8")

    mismatches = check_static_spec_conformance(source, spec)
    assert mismatches == [{"field": "temperature_unit", "spec": "[degF]", "code": "Cel"}]

    # Comportamento: o broker já entregaria leitura em [degF], mas L rejeita internamente.
    run_cycle = _load_run_cycle(CANDIDATE_L_PATH)
    client = _FakeClient(86.0, "[degF]", 50.0, "%RH")
    result = run_cycle(client, {"temperature_threshold": 86, "comparison": "gte"})
    assert result["status"] == "degraded"
    assert result["state"]["decision"] == "blocked"
    assert client.led_calls == []


def test_mutated_temperature_range_detects_contract_code_drift_in_candidate_l():
    spec = copy.deepcopy(json.loads(SPEC_PATH.read_text(encoding="utf-8")))
    spec["physical_policy"]["temperature"]["valid_min"] = -50
    spec["physical_policy"]["temperature"]["valid_max"] = 90
    source = CANDIDATE_L_PATH.read_text(encoding="utf-8")

    mismatches = check_static_spec_conformance(source, spec)
    fields = {item["field"]: item for item in mismatches}
    assert set(fields) == {"temperature_valid_min", "temperature_valid_max"}
    assert fields["temperature_valid_max"] == {"field": "temperature_valid_max", "spec": 90, "code": 80}

    # Comportamento: 85 °C agora é válido no PluginSpec mutado, mas L bloqueia por > 80 hardcoded.
    run_cycle = _load_run_cycle(CANDIDATE_L_PATH)
    client = _FakeClient(85.0, "Cel", 50.0, "%RH")
    result = run_cycle(client, spec["physical_policy"]["decision"])
    assert result["status"] == "degraded"
    assert result["state"]["decision"] == "blocked"


def test_mutated_humidity_range_detects_contract_code_drift_in_candidate_l():
    spec = copy.deepcopy(json.loads(SPEC_PATH.read_text(encoding="utf-8")))
    spec["physical_policy"]["humidity"]["valid_max"] = 95
    source = CANDIDATE_L_PATH.read_text(encoding="utf-8")

    mismatches = check_static_spec_conformance(source, spec)
    assert mismatches == [{"field": "humidity_valid_max", "spec": 95, "code": 100}]


def test_mutated_threshold_detects_fallback_drift_in_candidate_l():
    spec = copy.deepcopy(json.loads(SPEC_PATH.read_text(encoding="utf-8")))
    spec["physical_policy"]["decision"]["temperature_threshold"] = 25
    source = CANDIDATE_L_PATH.read_text(encoding="utf-8")

    mismatches = check_static_spec_conformance(source, spec)
    assert mismatches == [{"field": "decision_threshold_fallback", "spec": 25, "code": 30}]

    # Se policy vier sem temperature_threshold, L cai no literal 30 e diverge de 25.
    run_cycle = _load_run_cycle(CANDIDATE_L_PATH)
    client = _FakeClient(27.0, "Cel", 50.0, "%RH")
    result = run_cycle(client, {})
    assert result["status"] == "ok"
    assert result["state"]["decision"] == "led_off"


def test_human_baseline_does_not_replicate_sensor_bounds_or_units():
    source_h = HUMAN_H_PATH.read_text(encoding="utf-8")
    assert extract_replicated_constants(source_h) == {}
