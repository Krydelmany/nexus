import pytest

import activity_log
from action_packages import gpio_led
from llm_health import provider_health


@pytest.fixture(autouse=True)
def _simulated_action_led(monkeypatch):
    """`llm.py` carrega o .env ao ser importado; no Pi ele liga o LED real e os testes passariam a mexer no pino."""
    monkeypatch.delenv(gpio_led.ENV_VAR, raising=False)


@pytest.fixture(autouse=True)
def _isolated_activity_log(tmp_path, monkeypatch):
    """`layout_store.save_layout` grava no diário de atividade; nenhum teste pode tocar em logs/ real."""
    monkeypatch.setattr(activity_log, "_FILE", tmp_path / "activity.jsonl")
    activity_log.reset()
    yield
    activity_log.configure_broadcast(None)
    activity_log.reset()


@pytest.fixture(autouse=True)
def _fresh_provider_health():
    """O circuito dos providers é estado de processo: um teste que falha o provider não pode afetar o próximo."""
    provider_health.reset()
    yield
    provider_health.reset()
