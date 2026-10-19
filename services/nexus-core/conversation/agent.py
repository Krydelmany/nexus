"""Laço curto do turno: o modelo age, vê o resultado e corrige antes de responder.

Antes, o modelo mandava as chamadas uma vez só e nunca sabia se tinham dado
certo; regras por palavra tentavam adivinhar o pedido e completar o que faltava.
Agora o host devolve FATOS (o que foi aplicado, o erro exato, o painel resultante)
e o modelo decide de novo — mesmo padrão da síntese dos plugins de botão.

Tudo acontece num layout de rascunho: nada é salvo nem enviado ao device aqui.
A aprovação humana das ações de risco alto continua depois do laço, igual.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Awaitable, Callable, Protocol

from .tools import expand_calls

# Rodadas do modelo com tools por turno (agir, ver o resultado, agir de novo...).
# Esgotadas logo após uma ação, uma rodada extra só de texto escreve a resposta.
MAX_ROUNDS = 3

# Skips que não pedem reação do modelo (a guarda já fez o certo).
_BENIGN_SKIPS = {'regeneração HTML redundante suprimida após resize puro'}

ModelStream = Callable[[list[dict], str], AsyncIterator[dict]]


class ExecResult(Protocol):
    working_layout: dict
    ops_log: list[dict]
    ops_performed: list[str]
    text_additions: list[str]


Execute = Callable[[list[dict], dict], Awaitable[Any]]
Merge = Callable[[Any, Any], Any]


@dataclass
class Usage:
    tokens_in: int = 0
    tokens_out: int = 0
    t_llm_ms: int = 0
    retry_count: int = 0
    calls: int = 0
    last: dict = field(default_factory=dict)

    def add(self, result: dict) -> None:
        self.tokens_in += int(result.get('tokens_in') or 0)
        self.tokens_out += int(result.get('tokens_out') or 0)
        self.t_llm_ms += int(result.get('t_llm_ms') or 0)
        self.retry_count += int(result.get('retry_count') or 0)
        self.calls += 1
        self.last = result


@dataclass
class AgentOutcome:
    text: str | None
    result: Any | None
    usage: Usage
    rounds: int
    calls: list[dict] = field(default_factory=list)
    internal_calls: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: dict | None = None


def needs_review(ops_log: list[dict]) -> bool:
    """O modelo precisa reagir: algo falhou, foi revertido ou ignorado."""
    for entry in ops_log:
        status = entry.get('status')
        if status in ('error', 'rolled_back'):
            return True
        if status == 'skipped' and not entry.get('benign_skip') and entry.get('summary') not in _BENIGN_SKIPS:
            return True
    return False


def assistant_turn(text: str | None, calls: list[dict], reasoning: str | None) -> dict:
    turn: dict[str, Any] = {
        'role': 'model',
        'content': text or '',
        'tool_calls': [{'id': c['id'], 'name': c['name'], 'args': c.get('args') or {}} for c in calls],
    }
    if reasoning:
        turn['reasoning'] = reasoning
    return turn


def compact_layout(layout: dict | None) -> str:
    """O painel como o modelo precisa para o próximo passo: ids, tamanhos e posições."""
    layout = layout or {}
    widgets = [w for w in layout.get('widgets') or [] if isinstance(w, dict)]
    lines = [f"Painel agora: {layout.get('columns', 2)} colunas × 4 linhas, {len(widgets)} cartões."]
    for widget in widgets:
        skin = ', com tema' if widget.get('_skin_html') else ''
        lines.append(
            f"- {widget.get('id')} | {widget.get('type')} | \"{widget.get('label') or ''}\" | "
            f"{widget.get('size')} em (col {widget.get('gridColumn')}, lin {widget.get('gridRow')}){skin}"
        )
    return '\n'.join(lines)


def _entry_text(entry: dict) -> str:
    status = {'ok': 'ok', 'error': 'FALHOU', 'skipped': 'ignorado', 'rolled_back': 'REVERTIDO'}.get(
        entry.get('status'), str(entry.get('status'))
    )
    detail = entry.get('error') or entry.get('summary') or ''
    return f"{entry.get('action')}: {status}" + (f" — {detail}" if detail else '')


def observation_messages(calls: list[dict], result: Any, approval: str | None = None) -> list[dict]:
    """Uma mensagem 'tool' por chamada do modelo, com o que de fato aconteceu."""
    by_origin: dict[int | None, list[dict]] = {}
    for entry in result.ops_log:
        by_origin.setdefault(entry.get('origin'), []).append(entry)
    batch_level = by_origin.get(None, [])
    messages = []
    for index, call in enumerate(calls):
        lines = [_entry_text(entry) for entry in by_origin.get(index, [])]
        lines += [_entry_text(entry) for entry in batch_level]
        if not lines:
            lines = ['nenhuma operação executada para esta chamada']
        payload = {'resultado': lines}
        if index == len(calls) - 1:
            payload['painel'] = compact_layout(result.working_layout)
            if approval:
                payload['aprovacao'] = approval
            if result.text_additions:
                payload['avisos'] = result.text_additions
        messages.append({
            'role': 'tool',
            'tool_call_id': call['id'],
            'name': call['name'],
            'content': json.dumps(payload, ensure_ascii=False),
        })
    return messages


_REPLY_INSTRUCTION = (
    "Agora escreva só a resposta final para a pessoa, em 1–2 frases, com base nesses "
    "resultados: o que mudou de verdade e o que não deu certo. Não chame ferramentas."
)


def as_text_turns(turns: list[dict]) -> list[dict]:
    """Turno do modelo + resultados em texto puro, para a rodada só de resposta.

    Sem tools na requisição, alguns modelos (DeepSeek) escrevem a chamada como texto
    quando veem ``tool_calls`` no histórico; em texto isso não acontece.
    """
    model_parts: list[str] = []
    results: list[str] = []
    for turn in turns:
        if turn.get('role') == 'model':
            if turn.get('content'):
                model_parts.append(turn['content'])
            calls = '; '.join(
                f"{call.get('name')}({json.dumps(call.get('args') or {}, ensure_ascii=False)})"
                for call in turn.get('tool_calls') or []
            )
            if calls:
                model_parts.append(f"[Ações chamadas: {calls}]")
        elif turn.get('role') == 'tool':
            results.append(f"{turn.get('name')}: {turn.get('content')}")
    return [
        {'role': 'model', 'content': '\n'.join(model_parts)},
        {'role': 'user', 'content': (
            "[Resultado automático do Nexus — não é fala da pessoa]\n"
            + '\n'.join(results) + f"\n\n{_REPLY_INSTRUCTION}"
        )},
    ]


MEMORY_DONE = 'feito neste turno'
MEMORY_PENDING = 'preparado, aguardando a aprovação da pessoa'
MEMORY_APPROVED = 'aprovado pela pessoa e aplicado'
MEMORY_REJECTED = 'recusado pela pessoa — nada disso foi aplicado'


def memory_note(internal_calls: list[dict], result: Any | None, status: str = MEMORY_DONE) -> str | None:
    """Registro curto do que foi feito, para o próximo turno saber o que é real.

    Os briefings de tema/conteúdo entram porque o próximo pedido pode ser "o
    mesmo tema no deck" — e o texto da resposta nem sempre os repete.
    """
    if result is None:
        return None
    briefs: dict[tuple[int | None, str], str] = {}
    for call in internal_calls:
        args = call.get('args') or {}
        brief = args.get('skin_brief') or args.get('change_brief') or args.get('brief')
        if brief:
            briefs.setdefault((call.get('_origin'), call.get('action')), str(brief))
    lines = []
    for entry in result.ops_log:
        if entry.get('status') != 'ok' or not entry.get('summary'):
            continue
        line = str(entry['summary'])
        action = str(entry.get('action') or '')
        brief = briefs.get((entry.get('origin'), action)) or briefs.get((entry.get('origin'), action.split('.')[-1]))
        if brief:
            line += f" (pedido: {brief[:160]})"
        lines.append(line)
    if not lines:
        return None
    return f'[Registro do Nexus — {status}: ' + '; '.join(lines) + ']'


async def run_agent(
    history: list[dict],
    *,
    current_layout: dict | None,
    model_stream: ModelStream,
    execute: Execute,
    merge: Merge,
    approval_note: Callable[[Any], str | None] | None = None,
) -> AsyncIterator[dict]:
    """Eventos: ``text``, ``tool_calls`` (antes de cada execução) e, no fim, ``done``."""
    messages = list(history)
    working = copy.deepcopy(current_layout) if current_layout else {'columns': 2, 'widgets': []}
    usage = Usage()
    merged = None
    all_calls: list[dict] = []
    all_internal: list[dict] = []
    final_text: str | None = None
    warnings: list[str] = []
    last_review: list[dict] = []  # o último turno com ações + os resultados dele
    last_exec = None
    spoken_before: str | None = None  # texto que o modelo escreveu junto das ações
    rounds = 0

    for round_index in range(MAX_ROUNDS):
        rounds += 1
        llm_result = None
        async for event in model_stream(messages, 'auto'):
            if event['type'] == 'text':
                yield event
            elif event['type'] == 'complete':
                llm_result = event['result']
            elif event['type'] == 'error':
                usage.add(event)
                yield {'type': 'done', 'outcome': AgentOutcome(
                    text=None, result=merged, usage=usage, rounds=rounds, calls=all_calls,
                    internal_calls=all_internal, error=event,
                )}
                return
        usage.add(llm_result)
        text = (llm_result.get('text_response') or '').strip() or None
        calls = list(llm_result.get('function_calls') or [])
        if not calls:
            # Respondeu sem pedir mais nada: é a resposta final, já sabendo os resultados.
            final_text = text
            last_review = []
            break

        # Ids únicos no turno inteiro: o provider pode repetir "call_1" a cada rodada.
        for offset, call in enumerate(calls):
            call['id'] = f"r{round_index + 1}_{call.get('id') or offset + 1}"
        internal = expand_calls(calls)
        # Anunciado ANTES de executar: a geração do estágio 2 pode levar segundos.
        yield {'type': 'tool_calls', 'calls': calls, 'internal': internal, 'layout': working}
        exec_result = await execute(internal, working)
        working = exec_result.working_layout
        merged = merge(merged, exec_result)
        all_calls.extend(calls)
        all_internal.extend(internal)
        last_exec = exec_result
        if text:
            spoken_before = text
        # O modelo SEMPRE vê o resultado antes de encerrar: muitos (DeepSeek) fazem um
        # item por vez num pedido composto e só param quando acham que terminaram.
        last_review = [
            assistant_turn(text, calls, llm_result.get('reasoning')),
            *observation_messages(calls, exec_result, approval_note(exec_result) if approval_note else None),
        ]
        messages.extend(last_review)

    if final_text is None and last_review:
        # Rodadas esgotadas com ações recém-executadas: uma resposta só de texto,
        # com os resultados em texto (sem tools, para o modelo não insistir em agir).
        # O que ficou sem solução aparece também como aviso do sistema; se o modelo
        # corrigiu numa rodada seguinte, fica só a voz dele.
        if last_exec is not None and needs_review(last_exec.ops_log):
            warnings = list(last_exec.text_additions)
        reply_messages = messages[:len(messages) - len(last_review)] + as_text_turns(last_review)
        reply = None
        async for event in model_stream(reply_messages, 'none'):
            if event['type'] == 'text':
                yield event
            elif event['type'] == 'complete':
                reply = event['result']
            elif event['type'] == 'error':
                reply = None
                break
        if reply is not None:
            usage.add(reply)
            final_text = (reply.get('text_response') or '').strip() or None
        if final_text is None:
            # Sem resposta final: fica o que o modelo disse junto das ações.
            final_text = spoken_before

    yield {'type': 'done', 'outcome': AgentOutcome(
        text=final_text,
        result=merged,
        usage=usage,
        rounds=rounds,
        calls=all_calls,
        internal_calls=all_internal,
        warnings=warnings,
    )}
