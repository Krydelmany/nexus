"""Seleção conservadora de tools para reduzir o contexto enviado ao Gemini.

O roteador nunca decide qual ação executar; ele apenas remove schemas claramente
irrelevantes. Pedidos não reconhecidos continuam recebendo todas as tools.
"""

import re
import unicodedata


_LAYOUT_TOOLS = frozenset({
    'layout_apply_skin',
    'layout_change_columns',
    'layout_change_weather_city',
    'layout_remove_widget',
    'layout_reorder_widget',
    'layout_rollback',
    'layout_swap_widgets',
    'layout_update_html_widget',
    'layout_update_widget',
})

_CONFIRMATION_WORDS = frozenset({
    'beleza', 'claro', 'confirmo', 'isso', 'ok', 'pode', 'sim', 'vai',
})

_CONVERSATIONAL_PHRASES = (
    'bom dia',
    'boa tarde',
    'boa noite',
    'conte uma piada',
    'dicas de produtividade',
    'escreva um poema',
    'escreve um poema',
    'o que voce consegue fazer',
    'o que voce faz',
    'tudo bem',
)

_EXPLICIT_CREATE_RE = re.compile(
    r'\b(?:adicion\w*|colo(?:c|qu)\w*|cri[aeiou]\w*|ger[aeiou]\w*|mont[aeiou]\w*|novo|nova)\b'
)
_REORDER_RE = re.compile(
    r'\b(?:aument\w*|compact\w*|diminu\w*|expand\w*|maximiz\w*|mov[aeiou]\w*|'
    r'maior|menor|posicion\w*|reduz\w*|redimension\w*|reposicion\w*)\b'
)
_UPDATE_RE = re.compile(
    r'\b(?:ajust\w*|arrum\w*|consert\w*|corrig\w*|quebrad\w*|renome\w*|'
    r'ocult\w*)\b'
)
_ADAPTIVE_RESIZE_RE = re.compile(
    r'\b(?:versao|variante|exempl\w*|complet\w*|detalh\w*|conteudo|modulo|modulos|'
    r'secao|secoes|simplific\w*|resum\w*|tutorial|passo a passo)\b'
)
_DOWNSIZE_RE = re.compile(r'\b(?:compact\w*|diminu\w*|menor|reduz\w*)\b')
_EXACT_RESIZE_RE = re.compile(
    r'(?:\b(?:so|somente|apenas)\b.{0,48}\b(?:redimension\w*|tamanho|aument\w*|'
    r'diminu\w*|reduz\w*)\b|\bsem (?:mudar|alterar|mexer)\b.{0,36}\b(?:visual|'
    r'conteudo|design|html|widget)\b|\bmant(?:em|enha)\b.{0,24}\b(?:igual|exatamente|'
    r'o mesmo)\b)'
)
_COMPLETED_ACTION_RE = re.compile(
    r'\b(?:adicionei|configurei|criei|deixei|gerei|montei|removi|reposicionei|atualizei)\b'
)


def _normalize(value: object) -> str:
    if not isinstance(value, str):
        return ''
    decomposed = unicodedata.normalize('NFKD', value.casefold())
    return ''.join(char for char in decomposed if not unicodedata.combining(char))


def _tokens(text: str) -> set[str]:
    return set(re.findall(r'[a-z0-9]+', text))


def _latest_user_text(history: list[dict]) -> str:
    for message in reversed(history or []):
        if message.get('role') == 'user':
            text = _normalize(message.get('content'))
            if text.strip():
                return text.strip()
    return ''


def _routing_text(history: list[dict]) -> str:
    latest = _latest_user_text(history)
    latest_tokens = _tokens(latest)
    if _has_phrase(latest, 'nao era isso', 'desfaz', 'desfazer', 'reverte', 'rollback', 'undo'):
        return latest
    is_short_confirmation = (
        len(latest_tokens) <= 8
        and bool(latest_tokens & _CONFIRMATION_WORDS)
    )
    previous_model = ''
    found_latest_user = False
    for message in reversed(history or []):
        content = _normalize(message.get('content')).strip()
        if not content:
            continue
        if not found_latest_user:
            if message.get('role') == 'user':
                found_latest_user = True
            continue
        if message.get('role') == 'model':
            previous_model = content
            break

    # Uma resposta mais longa também pode apenas completar um briefing solicitado
    # pelo modelo (ex.: formato + tamanho). Nesse caso, o pedido de criação está nos
    # turnos imediatamente anteriores e precisa continuar participando do roteamento.
    previous_turn_completed = bool(_COMPLETED_ACTION_RE.search(previous_model))
    is_clarification_answer = bool(
        previous_model and '?' in previous_model and not previous_turn_completed
    )
    should_carry_context = (
        not previous_turn_completed
        and (is_short_confirmation or is_clarification_answer)
    )
    if not should_carry_context:
        return latest

    # Use somente falas do usuário. Texto do modelo pode citar o widget que será
    # removido ("lembrete") e não deve reabrir por engano a tool de criação dele.
    # Seis mensagens cobrem: pedido → pergunta → resposta → autorização → confirmação.
    recent = [
        _normalize(message.get('content')).strip()
        for message in (history or [])[-6:]
        if message.get('role') == 'user' and _normalize(message.get('content')).strip()
    ]
    return ' '.join(recent)


def _layout_widget_types(current_layout: dict | None) -> tuple[list[dict], set[str]]:
    raw_widgets = (current_layout or {}).get('widgets', [])
    widgets = raw_widgets if isinstance(raw_widgets, list) else []
    return widgets, {
        str(widget.get('type', ''))
        for widget in widgets
        if isinstance(widget, dict)
    }


def _mentions_widget(widget: dict, text: str) -> bool:
    for field in ('label', 'type'):
        value = _normalize(widget.get(field)).strip()
        if value and value in text:
            return True
    return False


def _has_phrase(text: str, *phrases: str) -> bool:
    return any(phrase in text for phrase in phrases)


def select_tool_schemas(
    schemas: list[dict],
    history: list[dict],
    current_layout: dict | None = None,
) -> list[dict]:
    """Retorna schemas relevantes, preservando todos em intenções desconhecidas."""
    if not schemas:
        return []

    available = {
        schema.get('name'): schema
        for schema in schemas
        if isinstance(schema, dict) and schema.get('name')
    }
    text = _routing_text(history)
    words = _tokens(text)
    widgets, widget_types = _layout_widget_types(current_layout)
    current_columns = (current_layout or {}).get('columns')
    selected: set[str] = set()
    recognized = False

    # Operações de layout têm precedência sobre criação: isso evita oferecer uma
    # segunda criação para follow-ups como "diminua ele" ou "deixe no modo claro".
    if _has_phrase(text, 'nao era isso', 'desfaz', 'desfazer', 'reverte', 'rollback', 'undo'):
        selected.add('layout_rollback')
        recognized = True

    if words & {'apaga', 'apague', 'exclui', 'excluir', 'remove', 'remova', 'remover', 'retira', 'retirar'}:
        selected.add('layout_remove_widget')
        recognized = True

    if (
        _has_phrase(text, 'troca de lugar', 'trocar de lugar', 'troca o lugar', 'inverte os')
        or re.search(r'\btroc\w*.{0,40}\b(?:de )?lugar\b', text)
        or 'swap' in words
    ):
        selected.add('layout_swap_widgets')
        recognized = True

    column_intent = bool(words & {'coluna', 'colunas', 'grid'})
    if column_intent:
        selected.add('layout_change_columns')
        recognized = True

    full_screen_intent = _has_phrase(
        text,
        'fullscreen',
        'tela cheia',
        'toda a tela',
        'todo o espaco',
        'ocupar tudo',
    )
    size_intent = bool(
        full_screen_intent
        or _REORDER_RE.search(text)
        or re.search(r'\b[1-4]\s*[x×]\s*[1-4]\b', text)
        or words & {'canto', 'linha', 'posicao', 'tamanho'}
    )
    if size_intent:
        selected.add('layout_reorder_widget')
        recognized = True
    if full_screen_intent and current_columns != 4:
        selected.add('layout_change_columns')

    weather_city_change = (
        'weather' in widget_types
        and ('cidade' in words or _has_phrase(text, 'clima para', 'temperatura para'))
        and bool(words & {'altera', 'alterar', 'muda', 'mudar', 'troca', 'trocar'})
    )
    if weather_city_change:
        selected.add('layout_change_weather_city')
        recognized = True

    style_intent = bool(
        words & {'cor', 'cores', 'escuro', 'estilo', 'fonte', 'light', 'skin', 'tema'}
        or _has_phrase(text, 'modo claro', 'modo escuro')
    )
    skin_intent = bool(
        'skin' in words
        or re.search(r'\baplic\w*.{0,24}\b(?:estilo|tema)\b', text)
    )
    targeted_html = any(
        widget.get('type') == 'html' and _mentions_widget(widget, text)
        for widget in widgets
        if isinstance(widget, dict)
    )
    if len(widgets) == 1 and widgets[0].get('type') == 'html':
        targeted_html = True

    html_variant_intent = bool(
        targeted_html
        and size_intent
        and words & {'variante', 'versao'}
    )
    adaptive_html_resize = bool(
        targeted_html
        and size_intent
        and not _EXACT_RESIZE_RE.search(text)
        and (
            html_variant_intent
            or _ADAPTIVE_RESIZE_RE.search(text)
            or _DOWNSIZE_RE.search(text)
        )
    )
    if adaptive_html_resize:
        selected.add('layout_update_html_widget')
        recognized = True

    generic_update = bool(_UPDATE_RE.search(text))
    focused_native_update = bool(
        widgets
        and words & {'apenas', 'ram', 'so'}
        and words & {'monitor', 'ram', 'sistema'}
    )
    if widgets and (style_intent or generic_update or focused_native_update):
        recognized = True
        if targeted_html:
            selected.add('layout_update_html_widget')
        elif skin_intent:
            selected.add('layout_apply_skin')
        else:
            selected.add('layout_update_widget')

    # "Crie uma versão maior/menor" aponta para o HTML existente: é uma adaptação,
    # não a criação de um segundo widget concorrente.
    explicit_creation = bool(_EXPLICIT_CREATE_RE.search(text)) and not html_variant_intent
    if full_screen_intent and widgets and (len(widgets) > 1 or explicit_creation):
        selected.add('layout_remove_widget')
    has_layout_intent = bool(selected & _LAYOUT_TOOLS)
    route_creation = explicit_creation or not has_layout_intent or not widgets

    if route_creation:
        creation_matches: set[str] = set()

        if 'pomodoro' in words:
            creation_matches.add('pomodoro_create')
        elif words & {'cronometro', 'timer'} or _has_phrase(text, 'contagem regressiva'):
            creation_matches.add('timer_create')

        if words & {'lembrete', 'lembrar', 'lembra', 'remedio'}:
            creation_matches.add('reminder_create')

        if words & {'clima', 'previsao', 'temperatura'}:
            creation_matches.add('weather_get')

        if words & {'api', 'bitcoin', 'cotacao', 'cripto', 'dolar', 'ethereum', 'euro'}:
            creation_matches.add('http_monitor_create')

        if words & {'cpu', 'disco', 'memoria', 'ram'}:
            creation_matches.add('system_stats_get')

        deck_intent = bool(words & {'atalho', 'atalhos', 'botao', 'botoes', 'deck'})
        if words & {'midia', 'musica', 'player', 'spotify', 'volume'} and not deck_intent:
            creation_matches.add('media_create')

        if deck_intent:
            creation_matches.add('controls_deck_create')

        custom_specific = bool(words & {
            'calendario', 'checklist', 'grafico', 'habitos', 'jogo', 'lousa',
            'progresso', 'relogio', 'simulador', 'trilha',
        })
        generic_custom = bool(words & {'dashboard', 'painel', 'widget'})
        custom_visual = custom_specific or (generic_custom and not creation_matches)
        pure_computation = bool(
            words & {'calculo', 'codigo', 'conversao', 'python'}
            or _has_phrase(text, 'faltam ate', 'quantos dias')
        )
        if custom_visual:
            creation_matches.add('ai_dynamic_html_create')
        if pure_computation:
            creation_matches.add('ai_dynamic_create')
        if 'contador' in words:
            creation_matches.update({'ai_dynamic_create', 'ai_dynamic_html_create'})

        # Pedido explícito de criação sem domínio reconhecido é, por definição,
        # um widget personalizado. Mantém os nativos fora sem impedir o fallback
        # global para frases que o roteador realmente não entendeu.
        if explicit_creation and not creation_matches:
            creation_matches.add('ai_dynamic_html_create')

        if creation_matches:
            selected.update(creation_matches)
            recognized = True

    if not recognized:
        if any(phrase in text for phrase in _CONVERSATIONAL_PHRASES):
            return []
        return schemas

    # Se uma capacidade reconhecida não existe nesta plataforma (ex.: media no
    # Linux), não oferecemos uma tool diferente como substituto enganoso.
    selected_available = selected & available.keys()
    return [schema for schema in schemas if schema.get('name') in selected_available]
