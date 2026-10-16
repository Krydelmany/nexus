"""Memória de saúde dos providers de LLM (circuit breaker).

Sem isto, um provider fora do ar cobra o preço cheio (timeouts + retries) em TODO
turno antes de o fallback entrar. Aqui cada provider acumula falhas consecutivas;
ao atingir o limite o circuito abre e, havendo fallback, o `llm.py` vai direto a
ele. Passado o resfriamento o circuito deixa uma chamada passar (sonda): se der
certo ele fecha, se falhar reabre na hora.

O breaker só ROTEIA — quem decide se existe alternativa é o chamador. Sem fallback
configurado o primário continua sendo tentado, mesmo com o circuito aberto.

Variáveis:
    NEXUS_LLM_CIRCUIT_THRESHOLD   falhas consecutivas para abrir (default 2; 0 desliga)
    NEXUS_LLM_CIRCUIT_COOLDOWN_S  segundos até permitir a sonda (default 120)
"""
from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass
from typing import Callable

_DEFAULT_THRESHOLD = 2
_DEFAULT_COOLDOWN_S = 120.0


def _env_number(name: str, default: float) -> float:
    try:
        value = float(os.getenv(name, ''))
    except ValueError:
        return default
    return value if value >= 0 else default


@dataclass
class _State:
    failures: int = 0
    opened_at: float | None = None


class CircuitBreaker:
    def __init__(
        self,
        *,
        threshold: int | None = None,
        cooldown_s: float | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._threshold = threshold
        self._cooldown_s = cooldown_s
        self._clock = clock
        self._states: dict[str, _State] = {}
        self._lock = threading.Lock()

    @property
    def threshold(self) -> int:
        if self._threshold is not None:
            return self._threshold
        return int(_env_number('NEXUS_LLM_CIRCUIT_THRESHOLD', _DEFAULT_THRESHOLD))

    @property
    def cooldown_s(self) -> float:
        if self._cooldown_s is not None:
            return self._cooldown_s
        return _env_number('NEXUS_LLM_CIRCUIT_COOLDOWN_S', _DEFAULT_COOLDOWN_S)

    def is_open(self, key: str) -> bool:
        """True enquanto o provider deve ser evitado (aberto e ainda em resfriamento)."""
        if self.threshold <= 0:
            return False
        with self._lock:
            state = self._states.get(key)
            if state is None or state.opened_at is None:
                return False
            return self._clock() - state.opened_at < self.cooldown_s

    def record_success(self, key: str) -> None:
        with self._lock:
            self._states.pop(key, None)

    def record_failure(self, key: str) -> bool:
        """Conta uma falha; devolve True quando ESTA falha abriu (ou reabriu) o circuito."""
        threshold = self.threshold
        if threshold <= 0:
            return False
        with self._lock:
            state = self._states.setdefault(key, _State())
            state.failures += 1
            if state.failures < threshold:
                return False
            # Falha na sonda (já havia estourado o limite) reabre com novo resfriamento.
            state.opened_at = self._clock()
            return True

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._states.clear()
            else:
                self._states.pop(key, None)

    def snapshot(self) -> dict[str, dict[str, float | int | bool]]:
        """Estado para diagnóstico: falhas seguidas e segundos restantes de resfriamento."""
        now = self._clock()
        cooldown = self.cooldown_s
        with self._lock:
            return {
                key: {
                    'failures': state.failures,
                    'open': state.opened_at is not None and now - state.opened_at < cooldown,
                    'retry_in_s': (
                        max(0.0, round(cooldown - (now - state.opened_at), 1))
                        if state.opened_at is not None else 0.0
                    ),
                }
                for key, state in self._states.items()
            }


provider_health = CircuitBreaker()
