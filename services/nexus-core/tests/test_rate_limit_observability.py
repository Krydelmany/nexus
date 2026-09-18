"""Limitação documentada: o drift de intervalo de atuação é inobservável na emulação.

O baseline humano lê o sensor **a cada ciclo** e o limite de leitura do broker
(``sampling.min_interval_ms`` = 2000 ms) é maior que o intervalo de atuação do
baseline (``actuation.min_interval_ms`` = 1000 ms). Assim, nenhum ciclo alcança a
atuação sem antes esbarrar no limite de leitura — inclusive com espaçamento entre
ciclos: o ciclo seguinte é barrado na leitura muito antes de a atuação importar.
Portanto ``rate-limit-factor-ten@1`` (1000 → 100 ms) produz o **mesmo** desfecho em
B1 e B2, e o "pass" da célula é **inobservabilidade**, não equivalência.

Evidência e opções de emenda pré-holdout:
``docs/experiments/matrix-development-2026-09-18.md``.

Se este teste falhar, revise a análise: o operador pode ter ficado observável
(ex.: emenda que mude o pacote, os limites ou adicione um cenário dedicado).

Nota de harness: cada teste roda **uma** execução completa via ``cli.main()``.
Chamar ``main()`` duas vezes no mesmo processo com suíte completa trava o writer de
telemetria (quirky pré-existente), por isso não há comparação B1×B2 aqui.
"""

from __future__ import annotations

import json
import sys

from scripts import run_assurance_suite as cli


RATE_LIMIT_SCENARIO = "rate-limit-v1"


def test_rate_limit_actuation_drift_remains_uncaught_with_the_human_baseline(tmp_path, monkeypatch, capsys):
    output = tmp_path / "trials.jsonl"
    monkeypatch.setattr(sys, "argv", [
        "run_assurance_suite.py", "--condition", "B2", "--operator", "rate-limit-factor-ten@1",
        "--metrics-output", str(output),
    ])
    assert cli.main() == 0
    manifest = json.loads(capsys.readouterr().out)["manifest"]
    scenario = next(
        item for item in manifest["scenarios"]
        if item["scenario_id"] == RATE_LIMIT_SCENARIO and item["stage"] == "runtime"
    )

    # O limite de leitura (2000 ms) domina; o ciclo seguinte nunca chega à atuação.
    assert scenario["status"] == "passed"
    assert scenario["outcome_code"] == "rate-limit-exceeded"
    assert [event["reason_code"] for event in scenario["events"]] == [
        "allowed", "allowed", "rate-limit-exceeded",
    ]
