"""
LLM Trace — log legível do pipeline user → Gemini → ação.

Escreve logs/llm_trace.log, um bloco por requisição.
Nunca lança exceção — falha silenciosa para não impactar o sistema.

Uso:
    from llm_trace import write_trace
    write_trace(history=..., layout_context_sent=..., ...)

I/O assíncrono:
    write_trace() é fire-and-forget: formata o bloco e enfileira uma string.
    O writer em background (_trace_writer) drena a queue e escreve em disco,
    fora do caminho crítico dos requests.
    Chamar start_writer() no lifespan do servidor para ativar.
"""
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

_LOG_FILE = Path(__file__).parent / "logs" / "llm_trace.log"
_request_counter = 0

# Queue assíncrona — enfileira strings já formatadas prontas para escrita.
_queue: asyncio.Queue = asyncio.Queue()

_SEP = "═" * 67
_DIV = "─" * 67
_MAX_HISTORY_FULL = 10   # acima disso, trunca mostrando 5 primeiras + 5 últimas
_MAX_CONTENT_CHARS = 300  # trunca conteúdo de mensagens longas
_MAX_ARGS_CHARS = 500     # trunca args de tool calls longas


def write_trace(
    history: list[dict],
    layout_context_sent: str,
    function_calls: list[dict],
    text_response: str | None,
    ops_log: list[dict],
    auto_approve: bool | None,
    t_llm_ms: int,
    t_total_ms: int,
    tokens_in: int,
    tokens_out: int,
    user_profile_id: str | None = None,
    risk_level: str | None = None,
    model: str | None = None,
    prompt_version: str | None = None,
    t_generation_ms: int = 0,
    initial_model: str | None = None,
    provider: str | None = None,
    initial_provider: str | None = None,
    fallback_provider_used: bool = False,
    fallback_used: bool = False,
    retry_count: int = 0,
    generation_models: list[str] | None = None,
) -> None:
    """
    Formata e enfileira um bloco de trace para escrita assíncrona. Nunca lança exceção.
    Fire-and-forget: toda a formatação é feita aqui (CPU-only), sem I/O de disco.
    """
    global _request_counter
    try:
        _request_counter += 1
        req_num = _request_counter
        lines = _format_trace(
            req_num=req_num,
            history=history or [],
            layout_context_sent=layout_context_sent or "",
            function_calls=function_calls or [],
            text_response=text_response,
            ops_log=ops_log or [],
            auto_approve=auto_approve,
            risk_level=risk_level,
            t_llm_ms=t_llm_ms,
            t_total_ms=t_total_ms,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            user_profile_id=user_profile_id,
            model=model,
            prompt_version=prompt_version,
            t_generation_ms=t_generation_ms,
            initial_model=initial_model,
            provider=provider,
            initial_provider=initial_provider,
            fallback_provider_used=fallback_provider_used,
            fallback_used=fallback_used,
            retry_count=retry_count,
            generation_models=generation_models,
        )
        _queue.put_nowait("\n".join(lines) + "\n")
    except Exception:
        pass


async def _trace_writer() -> None:
    """Coroutine em background: drena a queue e escreve blocos de trace em disco."""
    _LOG_FILE.parent.mkdir(exist_ok=True)
    while True:
        try:
            content = await _queue.get()
            if content is None:  # sentinel de shutdown
                break
            with open(_LOG_FILE, "a", encoding="utf-8") as f:
                f.write(content)
        except asyncio.CancelledError:
            break
        except Exception:
            pass
        finally:
            try:
                _queue.task_done()
            except Exception:
                pass


def start_writer() -> asyncio.Task:
    """
    Inicia o writer assíncrono de trace LLM.
    Deve ser chamado a partir de um contexto async (ex: lifespan do servidor).
    Retorna a Task para que o chamador possa cancelá-la no shutdown.
    """
    return asyncio.create_task(_trace_writer(), name="llm-trace-writer")


def _format_trace(
    req_num: int,
    history: list[dict],
    layout_context_sent: str,
    function_calls: list[dict],
    text_response: str | None,
    ops_log: list[dict],
    auto_approve: bool | None,
    t_llm_ms: int,
    t_total_ms: int,
    tokens_in: int,
    tokens_out: int,
    user_profile_id: str | None = None,
    risk_level: str | None = None,
    model: str | None = None,
    prompt_version: str | None = None,
    t_generation_ms: int = 0,
    initial_model: str | None = None,
    provider: str | None = None,
    initial_provider: str | None = None,
    fallback_provider_used: bool = False,
    fallback_used: bool = False,
    retry_count: int = 0,
    generation_models: list[str] | None = None,
) -> list[str]:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    lines: list[str] = []

    # --- Cabeçalho ---
    lines.append(_SEP)
    profile_tag = f" | profile={user_profile_id}" if user_profile_id else ""
    provider_tag = f" | provider={provider}" if provider else ""
    model_tag = f" | model={model}" if model else ""
    fallback_tag = ""
    if fallback_provider_used and initial_provider:
        fallback_tag = f" | fallback_provider={initial_provider}"
    if initial_model and (fallback_used or retry_count):
        fallback_tag += (
            f" | initial_model={initial_model} fallback={str(fallback_used).lower()}"
            f" retries={retry_count}"
        )
    prompt_tag = f" | prompt={prompt_version}" if prompt_version else ""
    generation_model_tag = (
        f" | html_models={','.join(generation_models)}"
        if generation_models else ""
    )
    generation_tag = f" t_gen={t_generation_ms}ms" if t_generation_ms else ""
    lines.append(
        f"[{now}] REQUEST #{req_num}"
        f"  (t_llm={t_llm_ms}ms{generation_tag} t_total={t_total_ms}ms"
        f" | in={tokens_in}tok out={tokens_out}tok{profile_tag}{provider_tag}{model_tag}"
        f"{fallback_tag}{generation_model_tag}{prompt_tag})"
    )
    lines.append(_DIV)

    # --- Histórico ---
    n = len(history)
    msg_label = "mensagem" if n == 1 else "mensagens"
    lines.append(f"HISTÓRICO ({n} {msg_label}):")
    if n == 0:
        lines.append("  (sem histórico)")
    elif n <= _MAX_HISTORY_FULL:
        for msg in history:
            lines.append(_fmt_msg(msg))
    else:
        for msg in history[:5]:
            lines.append(_fmt_msg(msg))
        omitted = n - 10
        omitted_label = "mensagem omitida" if omitted == 1 else "mensagens omitidas"
        lines.append(f"  ... {omitted} {omitted_label} ...")
        for msg in history[-5:]:
            lines.append(_fmt_msg(msg))
    lines.append("")

    # --- Layout enviado ---
    lines.append("LAYOUT ENVIADO AO GEMINI:")
    if layout_context_sent and layout_context_sent.strip():
        for line in layout_context_sent.strip().splitlines():
            lines.append(f"  {line}")
    else:
        lines.append("  (layout vazio — nenhum widget)")
    lines.append("")

    # --- Decisão do Gemini ---
    lines.append("DECISÃO GEMINI:")
    if text_response:
        text_preview = text_response if len(text_response) <= _MAX_CONTENT_CHARS else text_response[:_MAX_CONTENT_CHARS] + "..."
        lines.append(f"  [texto] {text_preview!r}")
    if function_calls:
        for i, fc in enumerate(function_calls, 1):
            plugin = fc.get("plugin", "?")
            action = fc.get("action", "?")
            tool_name = f"{plugin}_{action}"
            lines.append(f"  [tool {i}] {tool_name}")
            args = fc.get("args", {})
            args_str = json.dumps(args, ensure_ascii=False)
            if len(args_str) > _MAX_ARGS_CHARS:
                args_str = args_str[:_MAX_ARGS_CHARS] + "... [truncado]"
            lines.append(f"    args: {args_str}")
    if not text_response and not function_calls:
        lines.append("  (sem resposta)")
    lines.append("")

    # --- Operações ---
    lines.append("OPERAÇÕES:")
    if ops_log:
        for i, op in enumerate(ops_log, 1):
            action = op.get("action", "?")
            status = op.get("status", "?")
            icon = "✓" if status == "ok" else "✗"
            summary = op.get("summary") or ""
            error = op.get("error") or ""
            wc = op.get("widget_count_after", "?")
            cols = op.get("columns_after", "?")
            if status == "ok":
                lines.append(f"  [{i}] {action} → {icon} OK")
                if summary:
                    lines.append(f"      resumo: {summary!r}")
                lines.append(f"      layout após: {wc} widgets, {cols} colunas")
            else:
                msg = error or summary
                lines.append(f"  [{i}] {action} → {icon} ERRO: {msg}")
                lines.append(f"      layout após: {wc} widgets, {cols} colunas")
    else:
        lines.append("  (nenhuma operação de layout executada)")
    lines.append("")

    # --- Risk Engine / Auto-approve ---
    if auto_approve is None:
        lines.append("AUTO-APPROVE: n/a (sem operações)")
    else:
        risk_tag = f" [risk={risk_level.upper()}]" if risk_level else ""
        lines.append(f"AUTO-APPROVE: {'true' if auto_approve else 'false'}{risk_tag}")

    lines.append(_SEP)
    return lines


def _fmt_msg(msg: dict) -> str:
    role = msg.get("role", "?")
    content = msg.get("content") or ""
    if len(content) > _MAX_CONTENT_CHARS:
        content = content[:_MAX_CONTENT_CHARS] + "..."
    return f"  [{role}]  {content!r}"
