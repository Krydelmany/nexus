"""Sinal de atividade para o device.

O device só sabia de conexão, perfil e `config_update`: quando o assistente estava
pensando ou uma skin estava sendo aplicada, a tela ficava "muda" até o resultado
chegar. Este módulo emite `device_activity` (início e fim de uma operação) para o
device poder reagir de forma suave, sem polling.

O payload não carrega conteúdo nenhum, só o tipo de operação:

    {"id": "a1b2c3d4", "phase": "start" | "end" | "error",
     "kind": "chat" | "skin" | "layout", "target_widget_id": "media-1" | None}

Emitir é "melhor esforço": uma falha aqui nunca pode derrubar a requisição que
está sendo sinalizada (o device tem um prazo de segurança e apaga a aura sozinho).
"""
from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator, Literal

ActivityKind = Literal["chat", "skin", "layout"]

_logger = logging.getLogger("nexus.device_activity")


async def _emit(sio, payload: dict) -> None:
    try:
        await sio.emit("device_activity", payload)
    except Exception:  # noqa: BLE001 — sinal opcional, nunca bloqueia a operação
        _logger.warning("Falha ao emitir device_activity", exc_info=True)


@asynccontextmanager
async def device_activity(
    sio,
    kind: ActivityKind,
    target_widget_id: str | None = None,
) -> AsyncIterator[str]:
    """Marca o início e o fim de uma operação visível ao usuário.

    O `end` é emitido ao sair do bloco, depois de qualquer `config_update` feito
    dentro dele, e também quando a requisição é cancelada (cliente desconectou).
    Exceções viram `error` e continuam propagando.
    """
    activity_id = uuid.uuid4().hex[:8]

    def payload(phase: str) -> dict:
        return {
            "id": activity_id,
            "phase": phase,
            "kind": kind,
            "target_widget_id": target_widget_id,
        }

    await _emit(sio, payload("start"))
    try:
        yield activity_id
    except Exception:
        await _emit(sio, payload("error"))
        raise
    except BaseException:  # cancelamento / desconexão do cliente
        await _emit(sio, payload("end"))
        raise
    else:
        await _emit(sio, payload("end"))
