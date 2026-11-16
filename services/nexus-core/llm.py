import os
import re
import sys
import time
import asyncio
from contextvars import ContextVar
from typing import Callable
import activity_log
from logger import get_logger, setup_logger
from dotenv import load_dotenv
from prompts.system_prompt import build_full_prompt
from metrics import log_event
from conversation.tools import LAYOUT_TOOLS, LAYOUT_TOOL_ACTIONS
from telemetry_pricing import usage_from_metadata
from llm_health import provider_health
from llm_providers import LLMProvider, LLMProviderError, LLMResponse, ToolSpec, get_provider
from llm_providers.config import normalize_provider_name, resolve_api_key
from llm_settings_store import load_settings, save_settings

load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))
logger = setup_logger()
# O caminho de streaming tem logger proprio: o caminho nao-streaming loga a
# mesma "Tool selection", e sem isso as duas linhas ficam indistinguiveis.
_stream_logger = get_logger("llm.stream")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    logger.warning("GEMINI_API_KEY is not set. AI generation will fail when provider=gemini.")

# --- Provider ativo (selecionado por NEXUS_LLM_PROVIDER; default gemini) ---
_PROVIDER_NAME: str = normalize_provider_name(os.getenv("NEXUS_LLM_PROVIDER"))
_provider: LLMProvider | None = None


def get_llm_provider() -> LLMProvider:
    """Provider ativo, construído sob demanda a partir do ambiente."""
    global _provider
    if _provider is None:
        _provider = get_provider(
            _PROVIDER_NAME,
            api_key=GEMINI_API_KEY if _PROVIDER_NAME == 'gemini' else None,
        )
    return _provider


def set_llm_provider(provider: LLMProvider | None) -> None:
    """Seam de injeção (testes / troca em runtime). None volta ao provider do ambiente."""
    global _provider
    _provider = provider


def get_active_provider_name() -> str:
    return _PROVIDER_NAME


# Persistência da escolha (provider/modelo). Desativada sob pytest para os testes
# não sobrescreverem a escolha real do usuário; NEXUS_LLM_PERSIST=0 também desliga.
_PERSIST_ENABLED = 'pytest' not in sys.modules


def _persist_settings() -> None:
    """Grava provider/modelo atuais para sobreviver a reinícios do Core."""
    if not _PERSIST_ENABLED or os.getenv('NEXUS_LLM_PERSIST') == '0':
        return
    save_settings(_PROVIDER_NAME, _current_model)


# Rótulos humanos por provider (front / telemetria).
PROVIDER_LABELS: dict[str, str] = {
    'gemini': 'Gemini',
    'opencode_go': 'OpenCode Go',
    'openai_compatible': 'OpenAI-compatible',
}


def get_active_provider_label() -> str:
    return PROVIDER_LABELS.get(_PROVIDER_NAME, _PROVIDER_NAME)


def _provider_missing_key() -> bool:
    """True quando provider=gemini e não há key (mantém a mensagem histórica)."""
    return _provider is None and _PROVIDER_NAME == 'gemini' and not GEMINI_API_KEY


def _fallback_provider_name() -> str | None:
    """Provider de fallback configurado (NEXUS_LLM_FALLBACK_PROVIDER), se houver."""
    raw = os.getenv('NEXUS_LLM_FALLBACK_PROVIDER', '').strip()
    if not raw:
        return None
    name = normalize_provider_name(raw)
    if name == _PROVIDER_NAME:
        return None
    return name


def get_fallback_provider() -> LLMProvider | None:
    """Provider secundário para quando o ativo falhar de vez. None = sem fallback.

    Usa NEXUS_LLM_FALLBACK_PROVIDER_MODEL / _API_KEY / _BASE_URL quando definidos;
    cada provider resolve suas próprias variáveis para não herdar por engano a
    configuração do primário. Não é cacheado (trocar .env não deixa estado velho).
    """
    name = _fallback_provider_name()
    if not name:
        return None
    try:
        return get_provider(
            name,
            model=_fallback_provider_model(),
            api_key=os.getenv('NEXUS_LLM_FALLBACK_PROVIDER_API_KEY') or None,
            base_url=os.getenv('NEXUS_LLM_FALLBACK_PROVIDER_BASE_URL') or None,
        )
    except Exception as exc:
        logger.warning("Fallback provider '%s' indisponível: %s", name, exc)
        return None


def get_fallback_provider_name() -> str | None:
    return _fallback_provider_name()


def _fallback_provider_model() -> str | None:
    return os.getenv('NEXUS_LLM_FALLBACK_PROVIDER_MODEL') or None


# --- Modelo ativo ---
GEMINI_MODELS: dict[str, str] = {
    # Geração 4 (lista oficial da API em 15/11/2026). Sem preço cadastrado em
    # telemetry_pricing: o custo aparece como desconhecido até a tabela oficial.
    'gemini-4-hydrogen': '4 Hydrogen',
    'gemini-4-carbon': '4 Carbon',
    'gemini-4-argon': '4 Argon',
    'gemini-3.8-flash': '3.8 Flash',
    'gemini-3.7-flash': '3.7 Flash',
    'gemini-3.6-flash': '3.6 Flash',
    'gemini-3.5-flash': '3.5 Flash',
    'gemini-3.5-flash-lite': '3.5 Flash Lite',
    'gemini-3.1-pro-preview': '3.1 Pro',
    'gemini-3.1-flash-lite': '3.1 Flash Lite',
    'gemini-3.1-flash-lite-preview': '3.1 Flash Lite (preview)',
    'gemini-3-flash-preview': '3.0 Flash',
    'gemini-2.5-pro': '2.5 Pro',
    'gemini-2.5-flash': '2.5 Flash',
}
# Modelos do OpenCode Go/Zen (endpoint OpenAI-compatible). Lista curada; o Go
# aceita outros ids da tabela oficial sem validação local.
GO_MODELS: dict[str, str] = {
    'deepseek-v4.1-flash': 'DeepSeek V4.1 Flash',
    'deepseek-v4-flash': 'DeepSeek V4 Flash',
    'deepseek-v4-pro': 'DeepSeek V4 Pro',
    'glm-5.3-flash': 'GLM-5.3 Flash',
    'glm-5.3': 'GLM-5.3',
    'kimi-k3': 'Kimi K3',
    'kimi-k2.7-code': 'Kimi K2.7 Code',
    'minimax-m3': 'MiniMax M3',
    'qwen3.8-flash': 'Qwen3.8 Flash',
    'longcat-2.0': 'LongCat 2.0',
    'mimo-v2.5': 'MiMo V2.5',
}
PROVIDER_MODELS: dict[str, dict[str, str]] = {
    'gemini': GEMINI_MODELS,
    'opencode_go': GO_MODELS,
    'openai_compatible': {},  # ids livres — sem validação local
}
_PROVIDER_DEFAULT_MODEL: dict[str, str] = {
    'gemini': 'gemini-3.8-flash',
    'opencode_go': 'deepseek-v4.1-flash',
    'openai_compatible': '',
}

# Default de orquestração: modelo GA rápido (não um preview). Gemini 3.8 Flash é
# o GA mais atual; o 3.5 Flash permanece como fallback independente.
_DEFAULT_MODEL: str = 'gemini-3.8-flash'
# Fallback automático usado quando o modelo ativo falha/timeout (ver get_action_from_history / stream).
_FALLBACK_MODEL: str = 'gemini-3.5-flash'
# NEXUS_LLM_MODEL tem prioridade (permite rodar Go/OpenAI-compatible pelo .env).
_current_model: str = (
    os.getenv('NEXUS_LLM_MODEL')
    or _PROVIDER_DEFAULT_MODEL.get(_PROVIDER_NAME, _DEFAULT_MODEL)
)


def _active_models() -> dict[str, str]:
    return PROVIDER_MODELS.get(_PROVIDER_NAME, {})


def get_available_models() -> dict[str, str]:
    """Registro de modelos do provider ativo (id → label). Vazio = ids livres."""
    return dict(_active_models())


def get_current_model() -> str:
    return _current_model


def set_current_model(model_id: str) -> bool:
    global _current_model
    registry = _active_models()
    if registry and model_id not in registry:
        return False
    _current_model = model_id
    provider_health.reset(_PROVIDER_NAME)  # trocar de modelo é um novo começo para o circuito
    _persist_settings()
    return True


# Providers que a tela de Configurações pode alternar em runtime.
SELECTABLE_PROVIDERS: tuple[str, ...] = ('gemini', 'opencode_go')


def _provider_available(provider_name: str) -> bool:
    """Se o provider tem API key configurada no ambiente do Core.

    Usa a mesma resolução de chave de `get_provider` (llm_providers.config), para a
    tela nunca marcar como indisponível um provider que o Core conseguiria criar.
    """
    if provider_name == 'gemini':
        return bool(GEMINI_API_KEY or resolve_api_key(provider_name))
    return bool(resolve_api_key(provider_name))


def list_selectable_providers() -> list[dict]:
    """Catálogo de providers para o front (id/label/disponível/modelo default)."""
    return [
        {
            'id': name,
            'label': PROVIDER_LABELS.get(name, name),
            'available': _provider_available(name),
            'default_model': _PROVIDER_DEFAULT_MODEL.get(name, ''),
        }
        for name in SELECTABLE_PROVIDERS
    ]


def set_active_provider(provider_id: str) -> bool:
    """Troca o provider ativo em runtime e persiste a escolha (llm_settings.json).

    No boot, `apply_persisted_settings` a restaura; NEXUS_LLM_PERSIST=0 desliga isso e
    o provider volta a ser o de NEXUS_LLM_PROVIDER. Só ativa se o provider tiver API
    key; ao trocar, o modelo volta ao default dele e o circuito dele é zerado.
    """
    global _PROVIDER_NAME, _provider, _current_model
    name = normalize_provider_name(provider_id, default='')
    if name not in SELECTABLE_PROVIDERS:
        return False
    if name == _PROVIDER_NAME and _provider is not None:
        return True
    if not _provider_available(name):
        logger.warning("Provider '%s' selecionado sem API key configurada no Core.", name)
        return False
    try:
        new_provider = get_provider(
            name,
            api_key=GEMINI_API_KEY if name == 'gemini' else None,
        )
    except Exception as exc:
        logger.warning("Falha ao ativar provider '%s': %s", name, exc)
        return False
    _PROVIDER_NAME = name
    _provider = new_provider
    _current_model = _PROVIDER_DEFAULT_MODEL.get(name) or _DEFAULT_MODEL
    provider_health.reset(name)
    logger.info("Provider ativo alterado para '%s' (modelo %s).", name, _current_model)
    _persist_settings()
    return True


def apply_persisted_settings() -> None:
    """Restaura provider/modelo escolhidos na UI (chamado no startup do Core).

    Best-effort: qualquer item ausente, inválido ou sem API key é ignorado e o
    valor do ambiente permanece. Nunca lança.
    """
    if os.getenv('NEXUS_LLM_PERSIST') == '0':
        return
    stored = load_settings()
    if not stored:
        return
    provider = normalize_provider_name(stored.get('provider'), default='')
    if provider in SELECTABLE_PROVIDERS and _provider_available(provider):
        global _PROVIDER_NAME, _provider, _current_model
        try:
            _provider = get_provider(
                provider,
                api_key=GEMINI_API_KEY if provider == 'gemini' else None,
            )
        except Exception as exc:
            logger.warning("Não foi possível restaurar provider '%s': %s", provider, exc)
        else:
            _PROVIDER_NAME = provider
            _current_model = _PROVIDER_DEFAULT_MODEL.get(provider) or _DEFAULT_MODEL
            logger.info("Provider restaurado do disco: '%s'.", provider)
    elif stored.get('provider'):
        logger.warning(
            "Provider persistido '%s' indisponível (sem API key?). Mantendo '%s'.", stored['provider'], _PROVIDER_NAME
        )
    model = stored.get('model')
    registry = _active_models()
    if model and (not registry or model in registry):
        _current_model = model
        logger.info("Modelo restaurado do disco: '%s'.", model)
    elif model:
        logger.warning("Modelo persistido '%s' não pertence a '%s'. Usando o default.", model, _PROVIDER_NAME)


def _provider_default_model(provider_name: str) -> str:
    return _PROVIDER_DEFAULT_MODEL.get(provider_name, _DEFAULT_MODEL)


def _fallback_model_for(provider_name: str) -> str | None:
    """Fallback de MODELO dentro do mesmo provider. Gemini usa o Flash rápido;
    os demais só caem para outro modelo se NEXUS_LLM_FALLBACK_MODEL existir."""
    if provider_name == 'gemini':
        return _FALLBACK_MODEL
    return os.getenv('NEXUS_LLM_FALLBACK_MODEL') or None


def _fallback_model() -> str | None:
    return _fallback_model_for(_PROVIDER_NAME)


def get_model_catalogue() -> dict:
    """Visão do provider/modelos para o front: o que está rodando e o que dá
    para escolher agora (inclui o provider de fallback, se configurado)."""
    registry = _active_models()
    fallback_name = _fallback_provider_name()
    fallback_models = PROVIDER_MODELS.get(fallback_name or '', {})
    return {
        'provider': _PROVIDER_NAME,
        'provider_label': get_active_provider_label(),
        'current_model': _current_model,
        'current_label': registry.get(_current_model, _current_model),
        'available': [{'id': k, 'label': v} for k, v in registry.items()],
        'fallback_provider': fallback_name,
        'fallback_provider_label': (
            PROVIDER_LABELS.get(fallback_name, fallback_name) if fallback_name else None
        ),
        'fallback_models': [{'id': k, 'label': v} for k, v in fallback_models.items()],
    }


def _usage_from_response(response: LLMResponse | None) -> dict[str, int | None]:
    """Telemetria de tokens normalizada. Preserva os contadores finos do Gemini
    (cached/thinking) quando o provider expõe a metadata crua naquele formato;
    para metadata OpenAI-compatible (dict), usa as chaves correspondentes."""
    if response is None:
        return usage_from_metadata(None)
    raw = getattr(response, 'raw_usage', None)
    # Gemini: objeto com atributos prompt_token_count/candidates_token_count.
    if raw is not None and hasattr(raw, 'prompt_token_count'):
        return usage_from_metadata(raw)
    # OpenAI-compatible: dict de usage com prompt_tokens/completion_tokens.
    if isinstance(raw, dict) and raw:
        details = raw.get('prompt_tokens_details')
        cached = details.get('cached_tokens') if isinstance(details, dict) else None
        if cached is None:
            cached = raw.get('prompt_cache_hit_tokens')
        total = raw.get('total_tokens')
        if total is None and (response.tokens_in or response.tokens_out):
            total = response.tokens_in + response.tokens_out
        return {
            "input_tokens": raw.get('prompt_tokens') or response.tokens_in or None,
            "cached_input_tokens": cached,
            "output_tokens": raw.get('completion_tokens') or response.tokens_out or None,
            "thinking_tokens": None,
            "total_tokens": total,
        }
    total = None
    if response.tokens_in or response.tokens_out:
        total = response.tokens_in + response.tokens_out
    return {
        "input_tokens": response.tokens_in or None,
        "cached_input_tokens": None,
        "output_tokens": response.tokens_out or None,
        "thinking_tokens": None,
        "total_tokens": total,
    }


# ---------------------------------------------------------------------------
# Defesa contra "tool call vazada como texto" — quirk conhecido do Gemini onde,
# em vez de retornar uma function_call estruturada, o modelo emite a chamada
# como pseudo-código: `tool_code\nprint(default_api.nome_da_tool(...))`. Sem
# esta checagem, o SDK vê function_calls=[] e text preenchido, e o código trata
# isso como "o usuário só quis conversar" — o lixo vaza pro chat do usuário.
# Observado tanto em modelos preview quanto em GA (gemini-2.5-flash).
# ---------------------------------------------------------------------------
_TOOL_CODE_LEAK_RE = re.compile(r'^\s*(```)?\s*tool_code\b', re.IGNORECASE)
# Provider openai-compat às vezes emite a invocação como TEXTO num formato de
# pipe fullwidth (bloco "DSML"/invoke com atributo name) em vez de function_call
# estruturada. Detectado em turnos sem tools: o texto vazaria para o chat com o
# usuário. O pipe fullwidth é raro em prosa normal, então exigimos pipe + palavra
# de invocação para reduzir falso positivo.
_DSML_PIPE = '\uff5c'
_DSML_PIPE_RE = re.compile(_DSML_PIPE)
_DSML_TOOL_WORD_RE = re.compile(r'\b(?:DSML|invoke|function_calls|parameter)\b', re.IGNORECASE)
_XML_INVOKE_LEAK_RE = re.compile(r'<\s*(?:function_calls|invoke)\b[^>]{0,80}\bname\s*=', re.IGNORECASE)

def _looks_like_leaked_tool_call(text: str) -> bool:
    """True se `text` parece ser uma tool call vazada como texto.

    Cobre dois formatos já observados: pseudo-código (`tool_code` + `default_api.`)
    e o bloco de invocação com pipes fullwidth ("DSML"/invoke) que o provider
    openai-compat emite quando não consegue usar function_call estruturada.
    """
    if not text:
        return False
    head = text[:600]
    if _TOOL_CODE_LEAK_RE.match(text[:300]) and 'default_api.' in head:
        return True
    if _DSML_PIPE_RE.search(head) and _DSML_TOOL_WORD_RE.search(head):
        return True
    return bool(_XML_INVOKE_LEAK_RE.search(head))


# ---------------------------------------------------------------------------
# Auto-crítica condicional de widgets HTML (chamada por ai_dynamic quando o linter acusa)
# ---------------------------------------------------------------------------

_HTML_REFINE_RULES = (
    "Você é revisor de front-end do Nexus. Recebe o HTML de um widget que um linter "
    "apontou problemas. Corrija APENAS os problemas listados, preservando o design, as "
    "fontes (Google Fonts), as cores e a estrutura. Restrições do device: iframe sandbox "
    "SEM rede (proibido fetch/XMLHttpRequest/localStorage/sessionStorage e <img> com URL "
    "externa); painel de toque FIXO sem rolagem (proibido overflow:auto/scroll — se não "
    "couber, mostre MENOS itens, nunca role); use as CSS vars do design system. "
    "Responda SOMENTE com o HTML corrigido — sem markdown, sem cercas ```, sem comentários."
)


def _strip_code_fence(text: str) -> str:
    """Remove cercas de markdown (```html ... ```) caso o modelo desobedeça."""
    s = text.strip()
    if not s.startswith("```"):
        return s
    lines = s.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip().startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines).strip()


# --- Saúde e failover entre providers -----------------------------------------

def _note_outcome(provider_name: str, *, ok: bool) -> None:
    """Alimenta o circuito do provider; ao abri-lo, avisa o log e o diário de atividade."""
    if ok:
        provider_health.record_success(provider_name)
        return
    if not provider_health.record_failure(provider_name):
        return
    label = PROVIDER_LABELS.get(provider_name, provider_name)
    has_fallback = _fallback_provider_name() is not None
    logger.warning(
        "Circuito do provider '%s' aberto após %s falhas seguidas (%s).",
        provider_name, provider_health.threshold,
        "fallback assume" if has_fallback else "sem fallback configurado",
    )
    detail = f"{label} falhou {provider_health.threshold} vezes seguidas."
    if has_fallback:
        detail += f" O provedor de reserva assume por {int(provider_health.cooldown_s)}s."
    activity_log.record(
        'provider_unstable', 'Provedor de IA instável',
        category='system', severity='warning', detail=detail,
    )


def _plan_failover(stage: str) -> tuple[LLMProvider | None, bool]:
    """(provider de reserva, pular_primário).

    O primário só é pulado com o circuito aberto E um fallback disponível; sem
    alternativa ele continua sendo tentado. O fallback só é instanciado com o
    circuito aberto, então o caminho feliz não paga por isso.
    """
    if not provider_health.is_open(_PROVIDER_NAME):
        return None, False
    fallback = get_fallback_provider()
    if fallback is None:
        return None, False
    logger.warning(
        "Provider '%s' com circuito aberto; indo direto ao fallback '%s' (%s).",
        _PROVIDER_NAME, get_fallback_provider_name(), stage,
    )
    log_event(
        'llm_circuit_skip',
        stage=stage,
        provider=_PROVIDER_NAME,
        fallback_provider=get_fallback_provider_name() or fallback.name,
    )
    return fallback, True


def _note_attempt(provider_name: str, result: dict) -> None:
    """Resultado de `_run_action_attempt` → circuito. Só conta falha do provider
    (exceção/timeout) ou sucesso; vazamento de tool call, bloqueio de segurança e
    afins são problema do modelo/pedido, não do provider, e não mexem no circuito."""
    if result.get('provider_error'):
        _note_outcome(provider_name, ok=False)
    elif result.get('status') != 'error':
        _note_outcome(provider_name, ok=True)


async def _collect_stream(
    provider: LLMProvider, model: str, *, system: str, messages: list[dict], temperature: float,
    on_event: Callable[[dict], None] | None = None,
) -> LLMResponse:
    """Chamada sem tools em streaming, até o evento final.

    O prazo é por silêncio (`_HTML_GEN_IDLE_TIMEOUT_S` sem nenhum evento) e por teto
    (`_HTML_GEN_MAX_S`): um modelo que está pensando ou escrevendo não é interrompido.
    Cada evento intermediário (raciocínio ou texto) vai para `on_event`.
    """
    final: LLMResponse | None = None
    async for event in _with_stream_deadlines(
        provider.stream(model=model, system=system, messages=messages, temperature=temperature),
        event_timeout=_HTML_GEN_IDLE_TIMEOUT_S,
        total_timeout=_HTML_GEN_MAX_S,
    ):
        if event.get('type') == 'complete':
            final = event['response']
        elif on_event is not None:
            on_event(event)
    if final is None:
        raise LLMProviderError('o stream terminou sem a resposta final')
    return final


async def _generate_plain(
    *, model: str, system: str, messages: list[dict], temperature: float, timeout: float,
    stream: bool = False, on_event: Callable[[dict], None] | None = None,
) -> tuple[LLMResponse, str]:
    """Chamada sem tools (geração/refino de HTML) com o mesmo failover do orquestrador.

    Tenta o provider ativo e, se falhar, o de reserva (ordem invertida com o circuito
    aberto). Devolve (resposta, modelo usado); quando nada funciona levanta a exceção
    do provider ativo (ou a última, se ele nem chegou a ser tentado).

    Com ``stream=True`` a resposta chega aos poucos (ver `_collect_stream`) e
    ``timeout`` não se aplica: valem os prazos por silêncio e por teto.
    """
    async def attempt(provider: LLMProvider, call_model: str) -> LLMResponse:
        if stream:
            return await _collect_stream(
                provider, call_model, system=system, messages=messages,
                temperature=temperature, on_event=on_event,
            )
        return await asyncio.wait_for(
            provider.generate(
                model=call_model, system=system, messages=messages, temperature=temperature,
            ),
            timeout=timeout,
        )

    fallback, skip_primary = _plan_failover('text')
    primary_exc: Exception | None = None
    last_exc: Exception | None = None

    if not skip_primary:
        try:
            response = await attempt(get_llm_provider(), model)
        except Exception as exc:
            primary_exc = exc
            _note_outcome(_PROVIDER_NAME, ok=False)
        else:
            _note_outcome(_PROVIDER_NAME, ok=True)
            return response, model
        fallback = get_fallback_provider()

    if fallback is not None:
        fb_name = get_fallback_provider_name() or fallback.name
        fb_model = _fallback_provider_model() or _provider_default_model(fb_name)
        try:
            return await attempt(fallback, fb_model), fb_model
        except Exception as exc:
            last_exc = exc

    if skip_primary:  # o primário foi pulado e o reserva falhou: tenta o primário mesmo assim
        try:
            response = await attempt(get_llm_provider(), model)
        except Exception as exc:
            primary_exc = exc
            _note_outcome(_PROVIDER_NAME, ok=False)
        else:
            _note_outcome(_PROVIDER_NAME, ok=True)
            return response, model

    raise primary_exc or last_exc or LLMProviderError("Nenhum provider de LLM disponível.")


async def refine_html_widget(
    html: str, warnings: list[str], timeout: float = 60.0,
) -> tuple[str | None, dict]:
    """
    Pede ao LLM (provider ativo, com o failover de `_generate_plain`) para corrigir um
    HTML cujo linter (html_lint) acusou problemas. Usa o mesmo modelo do gerador
    (`_html_generation_model`). Uma única passada, sem tools. Retorna HTML e
    telemetria da tentativa; em falha o HTML é ``None`` e o chamador mantém o
    original. Não levanta exceção.
    """
    from prompts.html_guide import HTML_PROMPT_VERSION

    telemetry = {
        "model": _html_generation_model(),
        "prompt_version": HTML_PROMPT_VERSION,
        "duration_ms": 0,
        "tokens": usage_from_metadata(None),
        "attempts": 1,
    }
    if not html or not warnings:
        return None, telemetry
    issues = "\n".join(f"- {w}" for w in warnings)
    prompt = f"PROBLEMAS APONTADOS PELO LINTER:\n{issues}\n\nHTML A CORRIGIR:\n{html}"
    t0 = time.perf_counter()
    try:
        resp, telemetry["model"] = await _generate_plain(
            model=telemetry["model"],
            system=_HTML_REFINE_RULES,
            messages=[{'role': 'user', 'content': prompt}],
            temperature=0.2,
            timeout=timeout,
        )
    except Exception as exc:
        telemetry["duration_ms"] = int((time.perf_counter() - t0) * 1000)
        logger.warning('refine_html_widget falhou: %s', exc)
        return None, telemetry
    telemetry["duration_ms"] = int((time.perf_counter() - t0) * 1000)
    telemetry["tokens"] = _usage_from_response(resp)
    out = _strip_code_fence(resp.text or "")
    return out or None, telemetry


# ---------------------------------------------------------------------------
# Estágio 2 — gerador de HTML dedicado (dois estágios)
# O orquestrador (estágio 1) escreve um BRIEFING nas tools de HTML; esta chamada
# sem tools transforma o briefing em HTML com o guia de design completo e
# temperatura criativa. Chamada de dentro do loop de execução
# (chat_service._execute_function_calls), com o widget-alvo já resolvido.
# ---------------------------------------------------------------------------

_HTML_GEN_TEMPERATURE = 0.75  # criativo — o orquestrador segue em 0.3 (determinístico)
# Os prazos da geração (por silêncio e teto) ficam junto dos outros prazos, abaixo.

# Quem quiser acompanhar a geração (o chat) põe aqui uma função que recebe frases
# curtas de andamento ("Pensando no visual... 40 s"). Sem ninguém ouvindo, nada muda.
HTML_PROGRESS: ContextVar[Callable[[str], None] | None] = ContextVar('nexus_html_progress', default=None)


def _format_elapsed(seconds: float) -> str:
    seconds = int(seconds)
    if seconds < 60:
        return f'{seconds} s'
    minutes, rest = divmod(seconds, 60)
    return f'{minutes} min {rest} s' if rest else f'{minutes} min'


def _format_chars(count: int) -> str:
    return f'{count // 1000} mil caracteres' if count >= 1000 else f'{count} caracteres'


class _HtmlProgress:
    """Transforma os eventos do stream em frases de andamento, no máximo uma a cada
    `interval` segundos (e sempre na troca de fase: pensando → escrevendo)."""

    def __init__(self, sink: Callable[[str], None], *, interval: float = 1.5, clock=time.monotonic):
        self._sink = sink
        self._clock = clock
        self._interval = interval
        self._t0 = clock()
        self._last = float('-inf')
        self._phase: str | None = None
        self.code_chars = 0

    def on_event(self, event: dict) -> None:
        kind = event.get('type')
        if kind == 'reasoning':
            phase = 'pensando'
        elif kind == 'text':
            phase = 'escrevendo'
            self.code_chars += len(event.get('content') or '')
        else:
            return
        now = self._clock()
        if phase == self._phase and now - self._last < self._interval:
            return
        self._phase, self._last = phase, now
        if phase == 'pensando':
            message = f'Pensando no visual... {_format_elapsed(now - self._t0)}'
        else:
            message = f'Escrevendo o código... {_format_chars(self.code_chars)}'
        try:
            self._sink(message)
        except Exception:  # o andamento nunca derruba a geração
            logger.debug('falha ao publicar andamento da geração de HTML', exc_info=True)


def _html_generation_model() -> str:
    """
    Modelo do estágio 2 — NEXUS_HTML_MODEL permite rotear a geração para um modelo
    mais forte que o orquestrador (roadmap "Flash orquestra / Pro gera HTML") sem
    mudar código. Inválido/ausente → usa o modelo ativo.
    """
    override = os.getenv('NEXUS_HTML_MODEL', '').strip()
    registry = _active_models()
    if override and (not registry or override in registry):
        return override
    if override:
        logger.warning(
            "NEXUS_HTML_MODEL=%r não pertence ao provider '%s' — usando o modelo ativo.",
            override, _PROVIDER_NAME,
        )
    return _current_model


async def generate_widget_html(
    request: str,
    *,
    current_layout: dict | None = None,
    user_profile: dict | None = None,
    columns_override: int | None = None,
    brief_for_examples: str = "",
) -> tuple[str | None, dict]:
    """
    Gera o HTML de um widget/skin a partir de um pedido em linguagem natural
    (briefing montado pelo chamador). Retorna (html | None, telemetria) — None em
    qualquer falha/timeout; nunca levanta exceção.
    """
    from prompts.system_prompt import build_html_generation_prompt

    from prompts.html_guide import HTML_PROMPT_VERSION

    telemetry: dict = {
        'duration_ms': 0,
        'tokens': usage_from_metadata(None),
        'model': _html_generation_model(),
        'prompt_version': HTML_PROMPT_VERSION,
        'attempts': 1,
    }
    if not request.strip():
        return None, telemetry

    system = build_html_generation_prompt(
        current_layout, user_profile,
        brief=brief_for_examples or request,
        columns_override=columns_override,
    )

    sink = HTML_PROGRESS.get()
    progress = _HtmlProgress(sink) if sink is not None else None

    t0 = time.perf_counter()
    try:
        resp, telemetry['model'] = await _generate_plain(
            model=telemetry['model'],
            system=system,
            messages=[{'role': 'user', 'content': request}],
            temperature=_HTML_GEN_TEMPERATURE,
            timeout=_HTML_GEN_MAX_S,
            stream=True,
            on_event=progress.on_event if progress is not None else None,
        )
    except Exception as exc:
        telemetry['duration_ms'] = int((time.perf_counter() - t0) * 1000)
        logger.warning(
            'generate_widget_html falhou (%s): %s — %s',
            telemetry['model'], type(exc).__name__, str(exc)[:150],
        )
        # Falha da CONTA (créditos/chave/cota): o chamador mostra isto no lugar do
        # genérico "tente de novo em instantes", que aqui seria enganoso.
        failure = _provider_failure(exc) if not isinstance(exc, asyncio.TimeoutError) else None
        if failure is not None:
            telemetry['failure_reason'], telemetry['failure_message'] = failure
        return None, telemetry

    telemetry['duration_ms'] = int((time.perf_counter() - t0) * 1000)
    telemetry['tokens'] = _usage_from_response(resp)

    html = _strip_code_fence(resp.text or "")
    return (html or None), telemetry


# --- Lazy singleton: schemas + tool_name map loaded once on first call ---
_tool_schemas: list | None = None
_tool_name_map: dict[str, tuple[str, str]] | None = None

def _load_tool_schemas():
    """
    Instantiates each plugin once, extracts the tool schema,
    and builds a deterministic tool_name → (namespace, action) map.

    Uses the plugin's own `namespace` property as prefix to split correctly,
    instead of fragile `split('_')` heuristics.

    Example:
        tool_name = "http_monitor_create", namespace = "http_monitor"
        → strips prefix "http_monitor_" → action = "create"
    """
    global _tool_schemas, _tool_name_map

    if _tool_schemas is not None:
        return _tool_schemas, _tool_name_map

    from plugins import AVAILABLE_PLUGINS

    _tool_schemas = []
    _tool_name_map = {}

    for PluginClass in AVAILABLE_PLUGINS:
        plugin = PluginClass()
        schema = plugin.get_tool_schema()
        if not schema:
            continue

        tool_name = schema["name"]
        namespace = plugin.namespace
        prefix = namespace + "_"

        if tool_name.startswith(prefix):
            action = tool_name[len(prefix):]
        else:
            # Fallback: tool_name doesn't follow convention
            action = "execute"
            logger.warning(
                "Tool '%s' does not start with namespace prefix '%s'. Falling back to action='execute'.", tool_name, prefix
            )

        _tool_name_map[tool_name] = (namespace, action)
        _tool_schemas.append(schema)
        logger.info('Registered tool: %s -> (%s, %s)', tool_name, namespace, action)

        # Plugins podem expor schemas extras (ex: AiDynamicPlugin tem create + html_create)
        for extra_schema in getattr(plugin, 'get_extra_schemas', lambda: [])():
            extra_tool_name = extra_schema["name"]
            extra_prefix = namespace + "_"
            if extra_tool_name.startswith(extra_prefix):
                extra_action = extra_tool_name[len(extra_prefix):]
            else:
                extra_action = "execute"
            _tool_name_map[extra_tool_name] = (namespace, extra_action)
            _tool_schemas.append(extra_schema)
            logger.info('Registered extra tool: %s -> (%s, %s)', extra_tool_name, namespace, extra_action)

    # --- Tools de layout (não são plugins: operam sobre o layout existente). Três
    # tools amplas no lugar das nove antigas; conversation.tools as expande nas
    # operações internas antes da execução. ---
    for schema in LAYOUT_TOOLS:
        namespace, action = LAYOUT_TOOL_ACTIONS[schema["name"]]
        _tool_schemas.append(schema)
        _tool_name_map[schema["name"]] = (namespace, action)
        logger.info('Registered layout tool: %s -> (%s, %s)', schema['name'], namespace, action)

    return _tool_schemas, _tool_name_map


def get_available_tool_names() -> set[str]:
    """Nomes das tools realmente registradas nesta plataforma/runtime."""
    schemas, _ = _load_tool_schemas()
    return {schema['name'] for schema in schemas}


_MAX_RETRIES = 2  # tentativas extras após primeira falha sem output


def _seconds_from_env(name: str, default: float) -> float:
    try:
        value = float(os.getenv(name, ''))
    except ValueError:
        return default
    return value if value > 0 else default


# Prazos. Sem eles, um provider que trava segura o turno (o streaming não tinha
# nenhum) e um provider fora do ar demora minutos até o fallback entrar.
_LLM_TIMEOUT = 90.0  # por tentativa, sem streaming — com o flash GA é folga (o pro-preview levava 90s+)
# Teto de TODAS as tentativas de um turno contra UM provider (e de cada stream).
_TURN_BUDGET_S = _seconds_from_env('NEXUS_LLM_TURN_BUDGET_S', 150.0)
# Máximo de espera por qualquer evento do stream (inclui o primeiro token).
_EVENT_TIMEOUT_S = _seconds_from_env('NEXUS_LLM_EVENT_TIMEOUT_S', 45.0)
# Geração de HTML (skins e widgets da IA): o modelo pode "pensar" por minutos antes de
# escrever. Só desiste depois de um silêncio — enquanto chega raciocínio ou código, a
# geração segue — e nunca passa do teto.
_HTML_GEN_IDLE_TIMEOUT_S = _seconds_from_env('NEXUS_HTML_IDLE_TIMEOUT_S', 45.0)
_HTML_GEN_MAX_S = _seconds_from_env('NEXUS_HTML_MAX_S', 300.0)
_RETRY_BACKOFF_BASE_S = 1.0
_RETRY_BACKOFF_MAX_S = 4.0
_MIN_ATTEMPT_WINDOW_S = 1.0  # menos que isto de orçamento restante não vale uma nova tentativa


def _retry_delay(attempt: int) -> float:
    """Espera antes da próxima tentativa após falha do provider: 1s, 2s, 4s (teto)."""
    return min(_RETRY_BACKOFF_MAX_S, _RETRY_BACKOFF_BASE_S * (2 ** attempt))


async def _with_stream_deadlines(events, *, event_timeout: float, total_timeout: float):
    """Itera `events` limitando a espera por cada evento e a duração total do stream.

    Estoura `asyncio.TimeoutError` — o mesmo sinal que o tratamento de falhas do
    streaming já classifica como TIMEOUT.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + total_timeout
    iterator = events.__aiter__()
    try:
        while True:
            limit = min(event_timeout, deadline - loop.time())
            if limit <= 0:
                raise asyncio.TimeoutError()
            try:
                event = await asyncio.wait_for(iterator.__anext__(), timeout=limit)
            except StopAsyncIteration:
                return
            yield event
    finally:
        aclose = getattr(iterator, 'aclose', None)
        if aclose is not None:
            await aclose()

_BILLING_MARKERS = ('402', 'payment required', 'credits are depleted', 'insufficient_quota', 'insufficient balance', 'billing')
_AUTH_MARKERS = ('401', 'unauthorized', 'api key not valid', 'invalid api key', 'api_key_invalid', 'permission_denied')
_RATE_LIMIT_MARKERS = ('429', 'resource_exhausted', 'rate limit', 'too many requests')


def _provider_failure(exc: BaseException) -> tuple[str, str] | None:
    """Falhas da CONTA do provider (créditos, chave, cota): nenhuma nova tentativa
    ou troca de modelo resolve. Devolve (reason, mensagem ao usuário) ou None."""
    text = str(exc).lower()
    if any(marker in text for marker in _BILLING_MARKERS):
        return 'BILLING', (
            "Os créditos do provedor de IA acabaram, então não consigo responder agora. "
            "Recarregue os créditos ou troque o provedor em Configurações → Modelo de IA."
        )
    if any(marker in text for marker in _AUTH_MARKERS):
        return 'AUTH', (
            "O provedor de IA recusou a chave de acesso. "
            "Confira a chave ou troque o provedor em Configurações → Modelo de IA."
        )
    if any(marker in text for marker in _RATE_LIMIT_MARKERS):
        return 'RATE_LIMIT', (
            "Atingi o limite de uso do provedor de IA por agora. "
            "Espere um minuto e tente de novo, ou troque o provedor em Configurações → Modelo de IA."
        )
    return None
# Temperatura do orquestrador (Relatório, 3.3): baixa para decisões consistentes,
# sem zerar — o modelo ainda escreve a resposta da conversa.
_ORCHESTRATION_TEMPERATURE = 0.3

# Alguns backends do OpenCode Go rejeitam requisições com muitas tools
# (deepseek-v4-flash: HTTP 400 acima de ~16 — issue anomalyco/opencode#43378).
# O catálogo do Nexus foi desenhado para caber (13 plugins + 3 de layout); o teto
# aqui só protege contra um plugin novo que estoure o limite.
_MAX_TOOLS_PER_PROVIDER: dict[str, int] = {'opencode_go': 16}


def _cap_tool_schemas(schemas: list[dict], provider_name: str) -> tuple[list[dict], list[str]]:
    """Limita o número de schemas ao teto do provider. Retorna (schemas, omitidos)."""
    limit = _MAX_TOOLS_PER_PROVIDER.get(provider_name)
    if not limit or len(schemas) <= limit:
        return schemas, []
    return schemas[:limit], [schema['name'] for schema in schemas[limit:]]


_FINISH_REASON_MESSAGES: dict[str, str] = {
    "SAFETY": "Solicitação bloqueada pelos filtros de segurança do modelo. Tente reformular o comando.",
    "RECITATION": "Solicitação bloqueada por filtros de reprodução de conteúdo. Tente reformular.",
}


def _orchestrator_catalog(provider_name: str, log=logger) -> tuple[list[dict], dict, list[str]]:
    """O catálogo inteiro vai em todo turno: o modelo decide, o código valida."""
    schemas, tool_name_map = _load_tool_schemas()
    selected, dropped = _cap_tool_schemas(list(schemas), provider_name)
    if dropped:
        log.warning(
            f"Provider '{provider_name}' aceita até {_MAX_TOOLS_PER_PROVIDER[provider_name]} tools; "
            f"omitindo {len(dropped)}: {dropped}"
        )
    return selected, tool_name_map, [schema['name'] for schema in selected]


def _orchestrator_prompt(
    history: list,
    current_layout: dict | None,
    user_profile: dict | None,
    orchestration_context: str,
) -> tuple[str, str]:
    last_user_msg = next(
        (m.get('content', '') for m in reversed(history) if m.get('role') == 'user'), ''
    )
    schemas, _ = _load_tool_schemas()
    return build_full_prompt(
        current_layout,
        user_profile,
        user_prompt=last_user_msg,
        available_tool_names={schema['name'] for schema in schemas},
        orchestration_context=orchestration_context,
    )


def _resolve_tool_calls(
    tool_calls: list,
    tool_name_map: dict,
    offered: list[str],
) -> tuple[list[dict], str | None]:
    """ToolCalls do provider → chamadas Nexus com id.

    Retorna (chamadas, nome_inválido). Uma tool fora do catálogo invalida o lote
    inteiro: executar só parte de um pedido composto seria pior que perguntar.
    """
    calls: list[dict] = []
    for index, call in enumerate(tool_calls):
        mapping = tool_name_map.get(call.name)
        if not mapping or call.name not in offered:
            return [], call.name
        namespace, action = mapping
        calls.append({
            'plugin': namespace,
            'action': action,
            'args': call.args or {},
            'id': call.id or f'call_{index + 1}',
            'name': call.name,
        })
    return calls, None


async def _run_action_attempt(
    provider: LLMProvider,
    provider_name: str,
    initial_model: str,
    history: list,
    current_layout: dict | None = None,
    user_profile: dict | None = None,
    orchestration_context: str = "",
    tool_choice: str = "auto",
) -> dict:
    """
    Uma chamada do orquestrador contra UM provider (com retry e fallback de
    modelo dentro dele). `get_action_from_history` chama isto para o provider
    ativo e, se falhar de vez, uma segunda vez para o provider de fallback.

    `history` pode trazer turnos do laço (chamadas e resultados de tools); o
    adapter de cada provider sabe codificá-los.
    """
    selected_schemas, tool_name_map, offered = _orchestrator_catalog(provider_name)
    # 'none' = rodada só de resposta: sem tools na requisição (com tools e
    # tool_choice none, o DeepSeek tende a escrever a chamada como texto).
    provider_tools = (
        [ToolSpec.from_schema_dict(schema) for schema in selected_schemas] or None
        if tool_choice != 'none' else None
    )
    full_system_prompt, layout_context = _orchestrator_prompt(
        history, current_layout, user_profile, orchestration_context,
    )

    response: LLMResponse | None = None
    t_llm_start = time.perf_counter()
    tokens_in = 0
    tokens_out = 0
    text_response = None
    terminal_error: str | None = None

    fallback_model = _fallback_model_for(provider_name)  # pode ser None: sem fallback de modelo
    model = initial_model
    retry_count = 0
    provider_error = False  # a falha terminal veio do provider (exceção/timeout), não do modelo

    t_budget_start = time.monotonic()  # relógio próprio: t_llm_ms usa perf_counter

    def _turn_time_left() -> float:
        return _TURN_BUDGET_S - (time.monotonic() - t_budget_start)

    for attempt in range(_MAX_RETRIES + 1):
        try:
            # Provider async para não bloquear o event loop do Socket.IO durante a chamada.
            response = await asyncio.wait_for(
                provider.generate(
                    model=model,
                    system=full_system_prompt,
                    messages=history,
                    tools=provider_tools,
                    temperature=_ORCHESTRATION_TEMPERATURE,
                    tool_choice=tool_choice,
                ),
                timeout=max(_MIN_ATTEMPT_WINDOW_S, min(_LLM_TIMEOUT, _turn_time_left())),
            )
        except Exception as exc:
            is_timeout = isinstance(exc, asyncio.TimeoutError) or 'timeout' in str(exc).lower()
            reason = 'TIMEOUT' if is_timeout else type(exc).__name__
            logger.warning(
                f"Tentativa {attempt + 1}/{_MAX_RETRIES + 1} falhou no modelo '{model}': "
                f"{reason} — {str(exc)[:150]}"
            )
            account_failure = None if is_timeout else _provider_failure(exc)
            if account_failure is not None:
                terminal_error, text_response = account_failure
                provider_error = True
                response = None
                break
            if attempt < _MAX_RETRIES and _turn_time_left() > _MIN_ATTEMPT_WINDOW_S:
                # Fallback automático: se o modelo ativo falhou/travou, cai para o GA rápido.
                if fallback_model and model != fallback_model:
                    logger.info("Fallback de modelo: '%s' -> '%s'", model, fallback_model)
                    model = fallback_model
                retry_count += 1
                delay = _retry_delay(attempt)
                log_event(
                    'llm_retry',
                    attempt=attempt + 1,
                    retry_count=retry_count,
                    reason=reason,
                    initial_model=initial_model,
                    model=model,
                    fallback_used=model != initial_model,
                    delay_s=delay,
                )
                await asyncio.sleep(delay)
                continue
            # Mensagem ao usuário SEM internals (modelo/config/exceção) — detalhes já
            # estão no log/telemetria acima.
            text_response = (
                "Isso demorou mais que o normal e eu cancelei. Pode tentar de novo?" if is_timeout
                else "Não consegui concluir agora — tive um problema ao gerar a resposta. Tente de novo em instantes."
            )
            terminal_error = reason
            provider_error = True
            response = None
            break

        tokens_in += response.tokens_in or 0
        tokens_out += response.tokens_out or 0

        text_response = response.text

        # Tool call vazada como pseudo-código em vez de function_call estruturada
        # (ver _looks_like_leaked_tool_call) — trata como falha, NUNCA como resposta válida.
        if not response.tool_calls and text_response and _looks_like_leaked_tool_call(text_response):
            logger.warning(
                f"Tentativa {attempt + 1}/{_MAX_RETRIES + 1}: tool call vazada como texto pelo "
                f"modelo '{model}' (padrão tool_code/default_api) — descartando e tentando de novo."
            )
            if attempt < _MAX_RETRIES:
                if fallback_model and model != fallback_model:
                    model = fallback_model
                retry_count += 1
                log_event(
                    'llm_retry',
                    attempt=attempt + 1,
                    retry_count=retry_count,
                    reason='TOOL_CODE_LEAK',
                    initial_model=initial_model,
                    model=model,
                    fallback_used=model != initial_model,
                    delay_s=1,
                )
                text_response = None
                await asyncio.sleep(1)
                continue
            text_response = "Não consegui montar essa ação direito. Pode reformular o pedido?"
            terminal_error = 'TOOL_CODE_LEAK'
            response = None
            break

        # resposta válida — sair do loop
        if response.tool_calls or text_response:
            break

        # sem output — diagnosticar e decidir se tenta de novo
        finish_reason = response.finish_reason or "NO_CANDIDATES"
        logger.warning(
            f"Tentativa {attempt + 1}/{_MAX_RETRIES + 1}: provider retornou output vazio. "
            f"finish_reason={finish_reason} | tokens_in={tokens_in} | tokens_out={tokens_out}"
        )

        # bloqueio de segurança — não adianta tentar de novo
        for key, msg in _FINISH_REASON_MESSAGES.items():
            if key in finish_reason:
                text_response = msg
                break

        if text_response:
            break

        if attempt < _MAX_RETRIES:
            # Output vazio (ex: finish_reason=STOP): tenta de novo, caindo pro GA rápido.
            if fallback_model and model != fallback_model:
                model = fallback_model
            retry_count += 1
            log_event(
                'llm_retry',
                attempt=attempt + 1,
                retry_count=retry_count,
                reason=finish_reason,
                initial_model=initial_model,
                model=model,
                fallback_used=model != initial_model,
                delay_s=1,
            )
            await asyncio.sleep(1)
        else:
            # finish_reason fica no log (warning acima) — nunca no chat do usuário.
            text_response = "Não consegui processar essa solicitação agora. Tente reformular o pedido."
            terminal_error = finish_reason

    fc_list: list[dict] = []
    if response and response.tool_calls:
        fc_list, unknown_tool = _resolve_tool_calls(response.tool_calls, tool_name_map, offered)
        if unknown_tool:
            logger.warning("Provider returned a tool outside the catalogue: '%s'. Rejecting batch.", unknown_tool)
            terminal_error = 'UNKNOWN_TOOL'
            text_response = 'Não consegui montar esse pedido corretamente. Pode reformular o que deseja fazer?'
        for call in fc_list:
            logger.info('Provider chose tool: %s with args: %s', call['name'], call['args'])
    elif text_response:
        logger.info('Provider responded with text only: %s', text_response)

    t_llm_ms = int((time.perf_counter() - t_llm_start) * 1000)
    result = {
        "status": "error" if terminal_error else "success",
        "text_response": text_response,
        "function_calls": fc_list,
        "reasoning": response.reasoning if response else None,
        "t_llm_ms": t_llm_ms,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "layout_context_sent": layout_context,
        "initial_model": initial_model,
        "model": model,
        "provider": provider_name,
        "fallback_used": model != initial_model,
        "retry_count": retry_count,
        "tools_sent": offered,
    }
    if terminal_error:
        result["message"] = text_response
        result["error_reason"] = terminal_error
        if provider_error:
            result["provider_error"] = True
    return result


async def get_action_from_history(
    history: list,
    current_layout: dict | None = None,
    user_profile: dict | None = None,
    orchestration_context: str = "",
    tool_choice: str = "auto",
) -> dict:
    """
    Uma rodada do orquestrador com o provider ativo e, se ele falhar de vez, uma
    vez com o provider de fallback (NEXUS_LLM_FALLBACK_PROVIDER). Retorna as
    chamadas resolvidas (com id) e o texto, sem executá-las.

    `tool_choice='none'` pede só texto — usado para a resposta final depois que o
    modelo viu os resultados das ações.
    """
    if _provider_missing_key():
        raise ValueError("Gemini API key is not configured.")

    async def run_primary() -> dict:
        outcome = await _run_action_attempt(
            get_llm_provider(), _PROVIDER_NAME, _current_model,
            history, current_layout, user_profile, orchestration_context, tool_choice,
        )
        outcome.setdefault('provider', _PROVIDER_NAME)
        outcome['fallback_provider_used'] = False
        _note_attempt(_PROVIDER_NAME, outcome)
        return outcome

    # Circuito aberto + fallback disponível: não paga o timeout do primário de novo.
    fallback_provider, skip_primary = _plan_failover('action')
    if skip_primary:
        result = {
            'status': 'error', 'error_reason': 'CIRCUIT_OPEN', 't_llm_ms': 0,
            'retry_count': 0, 'initial_model': _current_model,
        }
    else:
        result = await run_primary()

    if result.get('status') != 'error':
        return result

    fallback_provider = fallback_provider or get_fallback_provider()
    if fallback_provider is None:
        return result

    fb_name = get_fallback_provider_name() or fallback_provider.name
    fb_model = _fallback_provider_model() or _provider_default_model(fb_name)
    logger.warning(
        f"Provider '{_PROVIDER_NAME}' falhou ({result.get('error_reason')}); "
        f"tentando fallback '{fb_name}'."
    )
    fb_result = await _run_action_attempt(
        fallback_provider, fb_name, fb_model,
        history, current_layout, user_profile, orchestration_context, tool_choice,
    )
    primary_ms = int(result.get('t_llm_ms') or 0)
    fb_result['t_llm_ms'] = primary_ms + int(fb_result.get('t_llm_ms') or 0)
    fb_result['retry_count'] = (
        int(result.get('retry_count') or 0) + 1 + int(fb_result.get('retry_count') or 0)
    )
    fb_result['initial_model'] = result.get('initial_model') or _current_model
    fb_result['initial_provider'] = _PROVIDER_NAME
    fb_result['fallback_used'] = True
    fb_result['fallback_provider_used'] = True
    if fb_result.get('status') == 'error':
        logger.error(
            f"Fallback provider '{fb_name}' também falhou: {fb_result.get('error_reason')}"
        )
        if skip_primary:
            # O primário foi pulado e o reserva falhou: tenta o primário mesmo assim
            # (o circuito pode estar velho) e devolve o erro DELE, o provider escolhido.
            last = await run_primary()
            last['t_llm_ms'] = int(fb_result.get('t_llm_ms') or 0) + int(last.get('t_llm_ms') or 0)
            last['retry_count'] = int(fb_result.get('retry_count') or 0) + int(last.get('retry_count') or 0)
            return last
    return fb_result


async def _stream_with_provider(
    provider: LLMProvider,
    provider_name: str,
    initial_model: str,
    history: list,
    current_layout: dict | None = None,
    user_profile: dict | None = None,
    orchestration_context: str = "",
    tool_choice: str = "auto",
):
    """
    Streaming contra UM provider (com retry e fallback de modelo dentro dele).
    Emite 'text' e, ao final, 'complete'; em falha terminal emite 'error' e encerra.
    """
    selected_schemas, tool_name_map, offered = _orchestrator_catalog(provider_name, _stream_logger)
    provider_tools = (
        [ToolSpec.from_schema_dict(schema) for schema in selected_schemas] or None
        if tool_choice != 'none' else None
    )
    full_system_prompt, layout_context = _orchestrator_prompt(
        history, current_layout, user_profile, orchestration_context,
    )

    accumulated_text = ""
    accumulated_calls: list = []
    reasoning: str | None = None
    tokens_in = 0
    tokens_out = 0

    _MAX_STREAM_ATTEMPTS = 2  # modelo ativo + 1 fallback (cobre falha ao conectar E tool-call vazada)
    _LEAK_BUFFER_MIN = 40     # chars retidos antes de emitir, aguardando decidir se é leak

    t0 = time.perf_counter()
    fallback_model = _fallback_model_for(provider_name)
    model = initial_model  # pode cair para fallback_model em falha/leak
    retry_count = 0

    def _stream_error_chunk(content: str, reason: str, *, provider_error: bool = False) -> dict:
        chunk = {
            "type": "error",
            "content": content,
            "error_reason": reason,
            "t_llm_ms": int((time.perf_counter() - t0) * 1000),
            "initial_model": initial_model,
            "model": model,
            "fallback_used": model != initial_model,
            "retry_count": retry_count,
            "tools_sent": offered,
        }
        if provider_error:  # falha do provider (exceção/timeout) — alimenta o circuito
            chunk["provider_error"] = True
        return chunk

    for attempt in range(_MAX_STREAM_ATTEMPTS):
        accumulated_text = ""
        accumulated_calls = []
        # Buffer de texto retido enquanto decidimos se é uma resposta normal ou uma
        # tool call vazada como pseudo-código (ver _looks_like_leaked_tool_call). Só
        # emitimos ao cliente ('type': 'text') depois de resolver.
        pending_text = ""
        leak_check_resolved = False
        leak_detected = False

        received_output = False
        stream_exception: Exception | None = None
        try:
            async for event in _with_stream_deadlines(
                provider.stream(
                    model=model,
                    system=full_system_prompt,
                    messages=history,
                    tools=provider_tools,
                    temperature=_ORCHESTRATION_TEMPERATURE,
                    tool_choice=tool_choice,
                ),
                event_timeout=_EVENT_TIMEOUT_S,
                total_timeout=_TURN_BUDGET_S,
            ):
                if event['type'] == 'complete':
                    final_response = event['response']
                    tokens_in = final_response.tokens_in or tokens_in
                    tokens_out = final_response.tokens_out or tokens_out
                    reasoning = final_response.reasoning
                    if final_response.tool_calls:
                        received_output = True
                        accumulated_calls = list(final_response.tool_calls)
                    continue

                if event['type'] != 'text':
                    continue

                text = event['content']
                received_output = True

                if leak_check_resolved:
                    accumulated_text += text
                    yield {"type": "text", "content": text}
                    continue

                # Ainda decidindo: acumula sem emitir ao cliente.
                pending_text += text
                if len(pending_text) < _LEAK_BUFFER_MIN and 'default_api.' not in pending_text:
                    continue  # espera mais texto antes de decidir

                if _looks_like_leaked_tool_call(pending_text):
                    leak_detected = True
                    break
                leak_check_resolved = True
                accumulated_text += pending_text
                yield {"type": "text", "content": pending_text}
                pending_text = ""

            # Fim natural do stream: texto retido no buffer que nunca cresceu o
            # suficiente para decidir (ex: resposta curta tipo "Ok!") — resolve agora.
            if pending_text and not leak_check_resolved and not leak_detected:
                if _looks_like_leaked_tool_call(pending_text):
                    leak_detected = True
                else:
                    accumulated_text += pending_text
                    yield {"type": "text", "content": pending_text}
                    pending_text = ""

        except Exception as e:
            stream_exception = e
            _stream_logger.exception('erro durante o streaming')

        if stream_exception is not None:
            account_failure = None if received_output else _provider_failure(stream_exception)
            if account_failure is not None:
                reason, message = account_failure
                _stream_logger.warning("falha da conta do provider no modelo '%s': %s — sem novas tentativas", model, reason)
                yield _stream_error_chunk(message, reason, provider_error=True)
                return
            if not received_output and attempt < _MAX_STREAM_ATTEMPTS - 1:
                # Falha antes de qualquer saída: tenta de novo, caindo para o fallback de modelo.
                is_timeout = isinstance(stream_exception, asyncio.TimeoutError) or 'timeout' in str(stream_exception).lower()
                reason = 'TIMEOUT' if is_timeout else type(stream_exception).__name__
                _stream_logger.warning(
                    "falha ao iniciar no modelo '%s': %s — %s",
                    model, reason, str(stream_exception)[:150],
                )
                if fallback_model and model != fallback_model:
                    _stream_logger.info("fallback de modelo: '%s' -> '%s'", model, fallback_model)
                    model = fallback_model
                retry_count += 1
                log_event(
                    'llm_retry',
                    attempt=attempt + 1,
                    retry_count=retry_count,
                    reason=reason,
                    initial_model=initial_model,
                    model=model,
                    fallback_used=model != initial_model,
                    delay_s=0,
                )
                continue

            if not received_output:
                # Tentativas esgotadas sem nenhuma saída — erro amigável, sem internals.
                err_str = str(stream_exception)
                if isinstance(stream_exception, asyncio.TimeoutError) or 'timeout' in err_str.lower():
                    yield _stream_error_chunk(
                        "Isso demorou mais que o normal. Pode tentar de novo?",
                        'TIMEOUT',
                        provider_error=True,
                    )
                elif "503" in err_str or "high demand" in err_str or "UNAVAILABLE" in err_str:
                    yield _stream_error_chunk(
                        "Estou com alta demanda neste momento. Aguarde alguns segundos e tente novamente.",
                        type(stream_exception).__name__,
                        provider_error=True,
                    )
                else:
                    yield _stream_error_chunk(
                        "Tive um problema inesperado ao gerar a resposta. Tente novamente.",
                        type(stream_exception).__name__,
                        provider_error=True,
                    )
                return

            # Mesmo que algum texto/tool call já tenha chegado, a tentativa é
            # incompleta. Nunca transforme um stream interrompido em ``complete``:
            # isso poderia executar apenas parte de um lote composto.
            yield _stream_error_chunk(
                "Tive um problema no meio da resposta. Pode tentar de novo?",
                type(stream_exception).__name__,
                provider_error=True,
            )
            return

        if leak_detected:
            _stream_logger.warning(
                "tool call vazada como texto pelo modelo '%s' (padrão tool_code/default_api) — descartando tentativa.", model
            )
            if attempt < _MAX_STREAM_ATTEMPTS - 1:
                if fallback_model and model != fallback_model:
                    _stream_logger.info("fallback de modelo (tool_code leak): '%s' -> '%s'", model, fallback_model)
                    model = fallback_model
                retry_count += 1
                log_event(
                    'llm_retry',
                    attempt=attempt + 1,
                    retry_count=retry_count,
                    reason='TOOL_CODE_LEAK',
                    initial_model=initial_model,
                    model=model,
                    fallback_used=model != initial_model,
                    delay_s=1,
                )
                await asyncio.sleep(1)
                continue
            yield _stream_error_chunk(
                "Não consegui montar essa ação direito. Pode reformular o pedido?",
                'TOOL_CODE_LEAK',
            )
            return

        break  # tentativa concluída sem leak — segue pro 'complete'

    fc_list, unknown_tool = _resolve_tool_calls(accumulated_calls, tool_name_map, offered)
    if unknown_tool:
        _stream_logger.warning("tool outside the catalogue: '%s'.", unknown_tool)
        yield _stream_error_chunk(
            'Não consegui montar esse pedido corretamente. Pode reformular o que deseja fazer?',
            'UNKNOWN_TOOL',
        )
        return
    for call in fc_list:
        _stream_logger.info('tool call: %s -> %s.%s', call['name'], call['plugin'], call['action'])

    t_llm_ms = int((time.perf_counter() - t0) * 1000)
    yield {
        "type": "complete",
        "result": {
            "status": "success",
            "text_response": accumulated_text or None,
            "function_calls": fc_list,
            "reasoning": reasoning,
            "layout_context_sent": layout_context,
            "t_llm_ms": t_llm_ms,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "initial_model": initial_model,
            "model": model,
            "provider": provider_name,
            "fallback_used": model != initial_model,
            "retry_count": retry_count,
            "tools_sent": offered,
        },
    }


async def stream_llm_response(
    history: list,
    current_layout: dict | None = None,
    user_profile: dict | None = None,
    orchestration_context: str = "",
    tool_choice: str = "auto",
):
    """
    Async generator — versão streaming de get_action_from_history.
    Produz dicts com type='text' (chunk de texto) e type='complete' (resultado final).

    Se o provider ativo falhar de vez ANTES de emitir qualquer saída, tenta uma
    vez o provider de fallback. Uma vez emitido texto, não há troca (evita juntar
    duas respostas) — a falha continua sendo terminal.
    """
    if _provider_missing_key():
        yield {"type": "error", "content": "Gemini API key não configurada."}
        return

    def primary_stream():
        return _stream_with_provider(
            get_llm_provider(), _PROVIDER_NAME, _current_model,
            history, current_layout, user_profile, orchestration_context, tool_choice,
        )

    # Circuito aberto + fallback disponível: não paga o timeout do primário de novo.
    fallback_provider, skip_primary = _plan_failover('stream')
    emitted = False
    primary_error: dict | None = None
    if skip_primary:
        primary_error = {
            'type': 'error', 'content': '', 'error_reason': 'CIRCUIT_OPEN',
            'initial_model': _current_model,
        }
    else:
        async for event in primary_stream():
            if event['type'] == 'error':
                primary_error = event
                break
            emitted = True
            yield event
            if event['type'] == 'complete':
                _note_outcome(_PROVIDER_NAME, ok=True)
                return
        if primary_error is not None and primary_error.get('provider_error'):
            _note_outcome(_PROVIDER_NAME, ok=False)

    if emitted:
        fallback_provider = None
    elif fallback_provider is None:
        fallback_provider = get_fallback_provider()
    if primary_error is None or fallback_provider is None:
        if primary_error is not None:
            yield primary_error
        return

    fb_name = get_fallback_provider_name() or fallback_provider.name
    fb_model = _fallback_provider_model() or _provider_default_model(fb_name)
    _stream_logger.warning(
        f"provider '{_PROVIDER_NAME}' falhou ({primary_error.get('error_reason')}); "
        f"tentando fallback '{fb_name}'."
    )
    fb_error: dict | None = None
    fb_emitted = False
    async for event in _stream_with_provider(
        fallback_provider, fb_name, fb_model,
        history, current_layout, user_profile, orchestration_context, tool_choice,
    ):
        if event['type'] == 'error':
            fb_error = event
            break
        if event['type'] == 'complete':
            result = event.get('result') or {}
            result['initial_model'] = primary_error.get('initial_model') or _current_model
            result['initial_provider'] = _PROVIDER_NAME
            result['fallback_used'] = True
            result['fallback_provider_used'] = True
            event['result'] = result
        fb_emitted = True
        yield event
        if event['type'] == 'complete':
            return

    _stream_logger.error(f"fallback provider '{fb_name}' também falhou: {(fb_error or {}).get('error_reason')}")
    if skip_primary and not fb_emitted:
        # O primário foi pulado e o reserva falhou antes de emitir qualquer coisa: tenta
        # o primário mesmo assim (o circuito pode estar velho) e entrega o erro DELE.
        last_error: dict | None = None
        async for event in primary_stream():
            if event['type'] == 'error':
                last_error = event
                break
            yield event
            if event['type'] == 'complete':
                _note_outcome(_PROVIDER_NAME, ok=True)
                return
        if last_error is not None and last_error.get('provider_error'):
            _note_outcome(_PROVIDER_NAME, ok=False)
        yield last_error or fb_error or primary_error
        return
    yield fb_error or primary_error
