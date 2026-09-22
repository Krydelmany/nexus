"""Roteamento semântico opcional via TypeSafe (System One/Jev).

Complementa o roteador de regex (``tool_selection.py``) apenas nos turnos que
ele não reconhece: em vez de enviar todas as tools ao LLM, pergunta em lote se
o turno é conversa (resposta sem tools) ou qual ação/domínio de criação foi
pedido. Fora desse espaço, o roteador de regex continua sendo a fonte de
verdade e o resultado da TypeSafe é ignorado.

Desligado sem ``TYPESAFE_API_KEY`` ou com ``NEXUS_TYPESAFE_ENABLED=0``. Falha,
timeout ou SDK ausente retornam ``None``; este módulo nunca levanta exceção.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from dataclasses import dataclass

from dotenv import load_dotenv
from logger import setup_logger

load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))
logger = setup_logger()

DEFAULT_MODEL = 'jev-latest'
DEFAULT_TIMEOUT_S = 6.0
DEFAULT_CONVERSATIONAL_MIN = 0.85
DEFAULT_CONFIDENCE_MIN = 0.5

PRIMARY_ACTIONS: tuple[str, ...] = (
    'create',
    'update',
    'remove',
    'move_or_resize',
    'apply_skin',
    'change_columns',
    'undo',
    'none',
)

CREATION_DOMAINS: tuple[str, ...] = (
    'timer',
    'reminder',
    'weather',
    'http_monitor',
    'system_monitor',
    'media',
    'shortcuts_deck',
    'custom_html',
    'custom_computation',
    'clock',
    'stopwatch',
    'battery',
    'none',
)


@dataclass(frozen=True)
class TurnSignals:
    """Julgamentos do turno usados pelo roteador quando a regex não reconhece a fala."""

    conversational: bool
    primary_action: str | None
    creation_domain: str | None
    latency_ms: int = 0


_client = None


def set_typesafe_client(client) -> None:
    """Seam de injeção (testes): cliente com ``async system_one(state, questions, model)``."""
    global _client
    _client = client


def reset_typesafe_client() -> None:
    global _client
    _client = None


def _api_key() -> str:
    return os.getenv('TYPESAFE_API_KEY', '').strip()


def _enabled_mode() -> str:
    return os.getenv('NEXUS_TYPESAFE_ENABLED', 'auto').strip().casefold()


def is_enabled() -> bool:
    """True quando há cliente injetado ou a chave está configurada e o modo permite.

    Sob pytest o roteador fica desligado por padrão para a suíte não chamar a
    API real por acidente (a chave pode existir no `.env` do dev) nem gastar
    tokens; ``NEXUS_TYPESAFE_TEST_LIVE=1`` permite um teste ao vivo explícito.
    """
    if _client is not None:
        return True
    if 'pytest' in sys.modules and os.getenv('NEXUS_TYPESAFE_TEST_LIVE') != '1':
        return False
    if _enabled_mode() in ('0', 'false', 'off', 'no'):
        return False
    return bool(_api_key())


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name, '').strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        logger.warning(f'{name}={raw!r} inválido — usando {default}.')
        return default


def _model() -> str:
    return os.getenv('NEXUS_TYPESAFE_MODEL', '').strip() or DEFAULT_MODEL


def _build_questions() -> dict:
    from typesafe_sdk import Choice, Noul

    return {
        'conversational': Noul(
            instructions=(
                'A fala mais recente do usuário (`latest_user_message`) é apenas '
                'conversa, saudação, pergunta ou pedido de conselho, SEM pedir '
                'criação, alteração, remoção ou movimentação de widgets no layout '
                'do dispositivo?'
            ),
            criteria={
                'true': 'Não há pedido de ação sobre o layout do dispositivo.',
                'false': 'Há pedido de ação sobre o layout do dispositivo.',
            },
        ),
        'primary_action': Choice(
            instructions=(
                'Qual ação sobre o layout do dispositivo `latest_user_message` '
                'expressa? Se for uma resposta curta, considere a oferta ou '
                'pergunta em `previous_assistant_message`.'
            ),
            criteria={
                'create': 'Pede para criar, adicionar, montar ou mostrar um widget novo.',
                'update': (
                    'Pede para alterar conteúdo, texto, cor, estilo ou configuração '
                    'de um widget existente.'
                ),
                'remove': 'Pede para remover, apagar ou excluir um widget existente.',
                'move_or_resize': (
                    'Pede para mover, reposicionar, aumentar, diminuir ou '
                    'redimensionar um widget.'
                ),
                'apply_skin': (
                    'Pede um tema/skin visual (ex: terminal, minimal) para um widget existente.'
                ),
                'change_columns': 'Pede para mudar o número de colunas ou reorganizar a grade.',
                'undo': 'Pede para desfazer, reverter ou voltar a última ação.',
                'none': 'Nenhuma ação de layout: conversa, dúvida ou pedido ambíguo.',
            },
        ),
        'creation_domain': Choice(
            instructions=(
                'Caso `latest_user_message` peça um widget novo, qual tipo de '
                'widget foi pedido?'
            ),
            criteria={
                'timer': 'Cronômetro, timer ou contagem regressiva.',
                'reminder': 'Lembrete de algo, medicação ou compromisso.',
                'weather': 'Clima, previsão do tempo ou temperatura de uma cidade.',
                'http_monitor': (
                    'Monitorar API externa, site, cotação, dólar, bitcoin ou cripto.'
                ),
                'system_monitor': 'Monitorar CPU, RAM, disco ou recursos do sistema.',
                'media': 'Controle de mídia, música, player ou volume.',
                'shortcuts_deck': (
                    'Grade de botões/atalhos para abrir apps ou executar comandos.'
                ),
                'custom_html': (
                    'Widget visual personalizado (calendário, checklist, '
                    'jogo, painel, gráfico...).'
                ),
                'custom_computation': 'Cálculo, conversão, contador ou código simples.',
                'clock': 'Relógio, hora ou data atual.',
                'stopwatch': 'Cronômetro crescente, com voltas.',
                'battery': 'Bateria do computador, nível de carga ou carregamento.',
                'none': 'Não é um pedido de criação, ou o tipo não se aplica.',
            },
        ),
    }


def _latest_message(history: list | None, role: str) -> str:
    for message in reversed(history or []):
        if message.get('role') != role:
            continue
        content = str(message.get('content') or '')
        if content.strip():
            return content.strip()
    return ''


def _previous_assistant_message(history: list | None) -> str:
    seen_latest_user = False
    for message in reversed(history or []):
        content = str(message.get('content') or '').strip()
        if not content:
            continue
        if not seen_latest_user:
            if message.get('role') == 'user':
                seen_latest_user = True
            continue
        if message.get('role') == 'model':
            return content
    return ''


def _build_state(history: list | None, current_layout: dict | None) -> dict:
    raw_widgets = (current_layout or {}).get('widgets', [])
    widgets: list[dict] = []
    if isinstance(raw_widgets, list):
        for widget in raw_widgets[:12]:
            if not isinstance(widget, dict):
                continue
            widgets.append({
                'id': widget.get('id'),
                'type': widget.get('type'),
                'label': widget.get('label'),
                'size': widget.get('size'),
            })
    return {
        'latest_user_message': _latest_message(history, 'user'),
        'previous_assistant_message': _previous_assistant_message(history),
        'layout': {
            'columns': (current_layout or {}).get('columns'),
            'widgets': widgets,
        },
    }


async def _call_system_one(state: dict, questions: dict, *, model: str):
    if _client is not None:
        return await _client.system_one(state=state, questions=questions, model=model)
    from typesafe_sdk import AsyncTypeSafeClient

    timeout = _env_float('NEXUS_TYPESAFE_TIMEOUT', DEFAULT_TIMEOUT_S)
    async with AsyncTypeSafeClient(
        api_key=_api_key(), model=model, timeout=timeout,
    ) as client:
        return await client.system_one(state=state, questions=questions, model=model)


def _answer(response, question_id: str):
    answers = getattr(response, 'answers', None)
    if isinstance(answers, dict):
        return answers.get(question_id)
    for group_name in ('nouls', 'choices', 'scores'):
        group = getattr(response, group_name, None)
        if isinstance(group, dict) and question_id in group:
            return group[question_id]
    return None


def _choice(response, question_id: str, allowed: tuple[str, ...]) -> str | None:
    answer = _answer(response, question_id)
    if answer is None:
        return None
    choice = getattr(answer, 'choice', None)
    confidence = float(getattr(answer, 'confidence', 0.0) or 0.0)
    if choice not in allowed:
        return None
    if confidence < _env_float('NEXUS_TYPESAFE_CONFIDENCE_MIN', DEFAULT_CONFIDENCE_MIN):
        return None
    return choice


def _parse_answers(response, latency_ms: int) -> TurnSignals:
    conversational_answer = _answer(response, 'conversational')
    probability = float(getattr(conversational_answer, 'noul', 0.0) or 0.0)
    action = _choice(response, 'primary_action', PRIMARY_ACTIONS)
    domain = _choice(response, 'creation_domain', CREATION_DOMAINS)
    return TurnSignals(
        conversational=(
            probability
            >= _env_float('NEXUS_TYPESAFE_CONVERSATIONAL_MIN', DEFAULT_CONVERSATIONAL_MIN)
        ),
        primary_action=None if action == 'none' else action,
        creation_domain=None if domain == 'none' else domain,
        latency_ms=latency_ms,
    )


async def judge_turn(history: list | None, current_layout: dict | None = None) -> TurnSignals | None:
    """Classifica o turno mais recente em uma única chamada em lote.

    Retorna ``None`` quando o roteador semântico está desligado, sem chave, sem
    SDK ou em qualquer falha/timeout — o chamador mantém o roteador de regex.
    """
    if not is_enabled():
        return None
    try:
        questions = _build_questions()
    except Exception as exc:
        logger.warning(
            f'[typesafe] SDK indisponível ({type(exc).__name__}) — mantendo o roteador de regex.'
        )
        return None

    state = _build_state(history, current_layout)
    timeout = _env_float('NEXUS_TYPESAFE_TIMEOUT', DEFAULT_TIMEOUT_S)
    started = time.perf_counter()
    try:
        response = await asyncio.wait_for(
            _call_system_one(state, questions, model=_model()),
            timeout=timeout,
        )
    except asyncio.TimeoutError:
        logger.warning(
            f'[typesafe] timeout após {timeout:.1f}s — mantendo o roteador de regex.'
        )
        return None
    except Exception as exc:
        logger.warning(
            f'[typesafe] falha ({type(exc).__name__}) — mantendo o roteador de regex.'
        )
        return None

    signals = _parse_answers(response, int((time.perf_counter() - started) * 1000))
    logger.info(
        f'[typesafe] {signals.latency_ms}ms — conversa={signals.conversational} '
        f'ação={signals.primary_action} domínio={signals.creation_domain}'
    )
    return signals
