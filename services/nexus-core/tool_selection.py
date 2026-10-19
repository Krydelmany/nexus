"""Seleção conservadora de tools para reduzir o contexto enviado ao Gemini.

O roteador nunca decide qual ação executar; ele apenas remove schemas claramente
irrelevantes. Pedidos não reconhecidos continuam recebendo todas as tools.
"""

import re

from intent_signals import (
    analyze_intent,
    is_incomplete_action,
    is_short_affirmative,
    normalize_text,
    text_tokens,
)
from typesafe_router import TurnSignals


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
_SKIN_COMPATIBLE_CREATION_TOOLS = frozenset({
    'controls_deck_create',
    'media_create',
    'system_stats_get',
})

_TYPESAFE_DOMAIN_TOOLS = {
    'timer': 'timer_create',
    'reminder': 'reminder_create',
    'weather': 'weather_get',
    'http_monitor': 'http_monitor_create',
    'system_monitor': 'system_stats_get',
    'media': 'media_create',
    'shortcuts_deck': 'controls_deck_create',
    'custom_html': 'ai_dynamic_html_create',
    'custom_computation': 'ai_dynamic_create',
    'clock': 'clock_create',
    'stopwatch': 'stopwatch_create',
    'battery': 'battery_get',
}
_TYPESAFE_ACTION_TOOLS = {
    'remove': 'layout_remove_widget',
    'move_or_resize': 'layout_reorder_widget',
    'apply_skin': 'layout_apply_skin',
    'change_columns': 'layout_change_columns',
    'undo': 'layout_rollback',
}

_CONVERSATIONAL_PHRASES = (
    'oi',
    'ola',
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
    'obrigado',
    'obrigada',
    'valeu',
)

_EXPLICIT_CREATE_RE = re.compile(
    r'\b(?:adicion\w*|colo(?:c|qu)\w*|cri[aeiou]\w*|ger[aeiou]\w*|mont[aeiou]\w*|novo|nova)\b'
)
_REORDER_RE = re.compile(
    r'\b(?:aument\w*|compact\w*|diminu\w*|expand\w*|maximiz\w*|mov[aeiou]\w*|'
    r'maior|menor|posicion\w*|reduz\w*|redimension\w*|reposicion\w*|'
    r'larg[oa]\w*|estreit\w*)\b'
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
_SKIN_REQUEST_RE = re.compile(
    r'\bskins?\b|'
    # "aplique o tema" também é uma ação de skin, mesmo quando o tema foi
    # descrito no turno anterior.
    r'\baplic\w*(?:\s+[a-z0-9]+){0,4}\s+(?:tema|estilo|visual)\b|'
    # Tema/visual/estilo com uma referência concreta: "tema do Homem de
    # Ferro", "tema terminal", "visual inspirado em GTA 6". Não tratamos
    # "tema claro/escuro/padrão" como skin para preservar o update nativo.
    # "Visual Studio"/"Visual Studio Code" são nomes de produtos (listas de
    # atalhos), não pedido de skin (bug real: deck de atalhos virou skin).
    r'\b(?:tema|visual|estilo)\s+(?:(?:do|da|de)\s+|'
    r'(?:inspirad\w*\s+(?:em\s+)?|tipo\s+))?'
    r'(?!claro\b|escuro\b|padrao\b|studio\b|code\b|basic\b)[a-z0-9]|'
    r'\binspirad\w*\s+(?:em\s+)?[a-z0-9]'
)
_COMPLETED_ACTION_RE = re.compile(
    r'\b(?:adicionei|configurei|criei|deixei|gerei|montei|removi|reposicionei|atualizei)\b'
)
_NEGATED_CREATION_RE = re.compile(
    r'\b(?:nao|nunca|nem|evit\w*)\b.{0,40}'
    r'\b(?:adicion\w*|colo(?:c|qu)\w*|cri\w*|ger\w*|inclu\w*|mont\w*|quero)\b'
)
_INFORMATIONAL_REQUEST_RE = re.compile(
    r'^\s*(?:qual|quais|como|por que|porque|explique|explica|compare|compara|'
    r'o que|devo|deveria|vale a pena|seria (?:bom|melhor)|quero saber|'
    r'gostaria de saber|(?:voce|vc)\s+(?:me\s+)?(?:recomenda|sugere|indica)|'
    r'(?:voce|vc)\s+(?:pode|poderia)\s+(?:me\s+)?(?:explic\w*|dizer))\b'
)
_NEGATION_BEFORE_CAPABILITY_RE = re.compile(
    r'\b(?:nao|nem|sem|menos|exceto)\b(?:\s+[a-z0-9]+){0,5}\s*$'
)
_ADVICE_REQUEST_RE = re.compile(
    r'\b(?:mas|antes|primeiro)\b.{0,60}\b(?:qual|como|suger\w*|recomend\w*|ajud\w*)\b|'
    r'[,;]\s*(?:qual|quais|como)\b|'
    r'^(?:(?:me|nos)\s+)?(?:recomend\w*|sug[ei]r\w*|sugest\w*|indic\w*)\b|'
    r'^(?:(?:me|nos)\s+)?ajud\w*(?:\s+(?:a\s+)?(?:entender|escolher|decidir)\b|\s*$)|'
    r'\b(?:me|nos)\s+ajud\w*\s+a\s+(?:entender|escolher|decidir)\b'
)
_EXTRA_RECOMMENDATION_RE = re.compile(
    r'\b(?:e\s+mais\s+(?:um|uma)|e\s+outro|e\s+outra)\b.{0,48}'
    r'\b(?:recomend\w*|suger\w*|indic\w*)\b'
)
# Cláusula de AÇÃO explícita dentro de uma frase que começa como pergunta
# ("como está a bateria? mostra no painel"). Só verbos de exibição/colocação —
# verbos de criação ("cria uma skin, mas qual você sugere") continuam sob o gate
# de conselho, que exige a resposta antes de agir.
_ACTION_CLAUSE_RE = re.compile(
    r'\b(?:mostra|mostrar|exibe|exibir|bota|botar|poe|p[oõ]e)\b'
)
# Pedido de geometria (tamanho/posição) reconhecido pelo seletor: oferece a tool de
# reorder mesmo quando a frase não usa verbos como "aumenta"/"move" (ex.: "deixa ele
# 3×2 no topo"). Oferecer o schema a mais é inócuo; quem não pediu geometria continua
# recebendo o mesmo conjunto de antes.
_GEOMETRY_WORDS = frozenset({
    'canto', 'linha', 'posicao', 'tamanho', 'topo', 'base', 'centro', 'meio',
    # Tamanho coloquial (pessoa leiga): "um relógio grandão", "bem pequenininho"
    'grandao', 'grande', 'gigante', 'enorme', 'pequeno', 'pequena',
    'pequenininho', 'minusculo',
})
_GEOMETRY_SPAN_RE = re.compile(r'\b[1-4]\s*(?:[x×]|por)\s*[1-4]\b')
_GEOMETRY_PHRASES = ('tela cheia', 'ocupa tudo', 'modo foco', 'canto ', 'no topo', 'na base')


def has_geometry_intent(text: str) -> bool:
    """True quando a fala pede tamanho/posição explícita de um cartão."""
    normalized = _normalize(text)
    words = _tokens(normalized)
    return bool(
        _GEOMETRY_SPAN_RE.search(normalized)
        or _REORDER_RE.search(normalized)
        or words & _GEOMETRY_WORDS
        or any(phrase in normalized for phrase in _GEOMETRY_PHRASES)
    )


# Palavras que LIBERAM espaço no mesmo pedido (remoção, troca, encolhimento ou
# mudança de colunas): com elas, a criação deixa de ser bloqueada pela grade cheia.
_FREES_SPACE_RE = re.compile(
    r'\b(?:apaga\w*|exclu\w*|remov\w*|retir\w*|tir[ae]\w*|troc\w*|swap|substitu\w*|'
    r'diminu\w*|reduz\w*|compact\w*|coluna\w*|colunas|grid)\b'
)


def _layout_is_full(layout: dict | None) -> bool:
    """True quando todas as células da grade estão ocupadas (nenhum preset cabe)."""
    from layout_grid import DEFAULT_COLUMNS, DEFAULT_ROWS, build_occupied_grid

    widgets = (layout or {}).get('widgets') or []
    if not widgets:
        return False
    columns = int((layout or {}).get('columns') or DEFAULT_COLUMNS)
    rows = int((layout or {}).get('rows') or DEFAULT_ROWS)
    grid = build_occupied_grid(widgets, columns, rows)
    return bool(grid) and all(all(row) for row in grid)


def full_grid_creation_blocked(history: list[dict], layout: dict | None) -> bool:
    """True quando a fala ATUAL pede criação mas a grade está 100% ocupada.

    Nesse turno o seletor devolve zero tools de propósito: emitir criação só
    geraria preflight rejeitado. O chamador (llm) usa isto para avisar o modelo
    a responder com uma proposta de remoção/troca em texto, sem tentar tool
    alguma. Olha só a fala atual (um "sim" de follow-up não pode ser bloqueado
    por contexto antigo) e pedidos que liberam espaço no mesmo turno passam.
    """
    latest_text = _latest_user_text(history)
    latest_normalized = _normalize(latest_text)
    latest_creations = requested_creation_tools(
        latest_text,
        allow_recommendation_default=False,
    )
    latest_explicit_creation = bool(_EXPLICIT_CREATE_RE.search(latest_normalized))
    return bool(
        (latest_creations or latest_explicit_creation)
        and _layout_is_full(layout)
        and not _FREES_SPACE_RE.search(latest_normalized)
    )
_CHOICE_FOLLOWUP_RE = re.compile(
    r'^(?:(?:faz|faca|aplica|aplique|coloca|coloque|quero|prefiro|escolho)\s+)?'
    r'(?:(?:o|a)\s+)?(?:opcao\s+)?(?:[1-9]|primeir[oa]|segund[oa]|terceir[oa])'
    r'(?:\s+opcao)?(?:\s+por\s+favor)?[.!]*$|'
    r'^(?:coloca|coloque|aplica|aplique|faz|faca|cria|crie)\s+'
    r'(?:(?:o|a)\s+)?(?:que|qual)\s+(?:(?:voce|vc)\s+)?'
    r'(?:recomend\w*|suger\w*|prefer\w*|achar\s+melhor)[.!]*$'
)
_CLARIFICATION_DETAIL_RE = re.compile(
    r'\b(?:prefere|qual|quais|como|tamanho|formato|tema|cor|cidade|duracao|'
    r'durante|horario|titulo|nome|detalh\w*|2\s*[x×]\s*2|tela\s+cheia)\b'
)
_CREATION_CAPABILITY_PATTERNS = {
    'pomodoro_create': re.compile(r'\bpomodoro\b'),
    'timer_create': re.compile(r'\b(?:timer|contagem\s+regressiva)\b'),
    'stopwatch_create': re.compile(r'\b(?:cronometro)\b'),
    'clock_create': re.compile(r'\b(?:relogio)\b'),
    'battery_get': re.compile(r'\b(?:bateria|carga|carregando)\b'),
    'reminder_create': re.compile(r'\b(?:lembrete|lembrar|lembra|remedio)\b'),
    'weather_get': re.compile(r'\b(?:clima|previsao|temperatura)\b|'
                              r'\b(?:vai fazer sol|faz sol|vai chover|vai fazer calor|vai fazer frio)\b'),
    'http_monitor_create': re.compile(r'\b(?:api|bitcoin|cotacao|cripto|dolar|ethereum|euro)\b'),
    'system_stats_get': re.compile(
        r'\b(?:cpu|disco|memoria|ram|sistem\w*|system|sistrm|monitor)\b'
    ),
    'media_create': re.compile(
        r'\b(?:midia|musica|player|spotify|volume|play|pausar|proxima|anterior|faixa)\b'
    ),
    'controls_deck_create': re.compile(r'\b(?:atalho|atalhos|botao|botoes|deck)\b'),
    'ai_dynamic_create': re.compile(r'\b(?:calculo|codigo|conversao|python|contador)\b'),
    'ai_dynamic_html_create': re.compile(
        r'\b(?:calendario|checklist|contador|dashboard|diagrama|explicacao|grafico|'
        r'habitos|jogo|lousa|painel|progresso|relogio|simulador|trilha|tutorial|widget)\b'
    ),
}
_NON_SYSTEM_MONITOR_TERMS = frozenset({
    'api', 'bitcoin', 'cotacao', 'cripto', 'dolar', 'ethereum', 'euro',
    'http', 'site', 'url', 'web',
})


def _normalize(value: object) -> str:
    return normalize_text(value)


def _tokens(text: str) -> set[str]:
    return text_tokens(text)


def is_skin_request(value: object) -> bool:
    """Reconhece pedidos de tema que exigem o gerador de skin dedicado.

    A função é deliberadamente mais estreita que uma mudança visual genérica:
    cor, fonte e os modos claro/escuro continuam sendo atualizações nativas. Ela
    é compartilhada pelo seletor de schemas e pelo contrato do turno para que
    ambos tratem a mesma frase composta da mesma forma.
    """
    return bool(_SKIN_REQUEST_RE.search(_normalize(value)))


def is_skin_suggestion_question(value: object) -> bool:
    """Pedido de SUGESTÃO de tema, não ordem de aplicação.

    Ex.: "crie uma skin para o monitor, mas qual vc sugere?" ou
    "me sugere uma skin para o monitor". Nesses casos a IA deve responder
    SÓ com texto (as opções) e só agir depois que o usuário escolher.
    Sem este gate, o "sugere" era lido como autorização para o default
    de recomendação (Pomodoro) e o "crie" disparava skin com briefing eco.
    """
    text = _normalize(value)
    return bool(
        is_skin_request(text)
        and _ADVICE_REQUEST_RE.search(text)
    )


# Verbo de remoção regendo DIRETAMENTE uma capacidade ("remove o [widget de]
# cronômetro"): a menção é para excluir, não para criar. Só a regência direta
# conta — "troque X por Y" e "remove X e adiciona Y" continuam autorizando a
# criação de Y, porque o verbo de remoção não termina junto da palavra de Y.
_REMOVAL_GOVERNED_PREFIX_RE = re.compile(
    r'\b(?:apag\w*|exclu\w*|remov\w*|retir\w*|tir\w*)\s+'
    r'(?:(?:o|a|os|as|um|uma|esse|essa|este|esta|aquele|aquela|meu|minha)\s+)?'
    r'(?:widgets?\s+(?:(?:de|do|da)\s+)?)?\s*$'
)

# Capacidades sem entrada em _CREATION_CAPABILITY_PATTERNS, só para o teste de
# regência de remoção (deck via palavras, HTML genérico, cálculo).
_REMOVAL_GOVERNED_EXTRA_PATTERNS = {
    'controls_deck_create': re.compile(r'\b(?:atalhos?|bot[ao]es?|deck)\b'),
    'ai_dynamic_html_create': re.compile(
        r'\b(?:calendario|checklist|dashboard|diagrama|explicacao|grafico|'
        r'habitos|jogo|lousa|paineis|painel|progresso|simulador|trilha|tutorial|widget)\b'
    ),
    'ai_dynamic_create': re.compile(r'\b(?:calcul\w*|codig\w*|convers\w*|python|contador)\b'),
}


def _is_removal_governed(normalized: str, start: int) -> bool:
    """True quando a palavra em `start` é objeto direto de verbo de remoção."""
    window = normalized[max(0, start - 48):start]
    return bool(_REMOVAL_GOVERNED_PREFIX_RE.search(window))


def removal_governed_creation_tools(text: str) -> set[str]:
    """Tools cuja menção é objeto direto de verbo de remoção.

    "remove o cronômetro" menciona o cronômetro para EXCLUIR: oferecer
    stopwatch_create nesse caso armava o modelo para o erro remove+recria no
    mesmo turno (removeu o pedido e recriou igual). Só suprime quando TODAS as
    menções da capacidade são regidas por remoção — "remove X e adiciona Y"
    mantém Y, porque Y tem verbo de criação próprio.
    """
    normalized = _normalize(text)
    governed: set[str] = set()
    patterns = dict(_CREATION_CAPABILITY_PATTERNS)
    patterns.update(_REMOVAL_GOVERNED_EXTRA_PATTERNS)
    for tool_name, pattern in patterns.items():
        matches = list(pattern.finditer(normalized))
        if matches and all(_is_removal_governed(normalized, match.start()) for match in matches):
            governed.add(tool_name)
    return governed


_DANGLING_ENDINGS = frozenset({
    'o', 'a', 'os', 'as', 'um', 'uma', 'uns', 'umas',
    'de', 'do', 'da', 'dos', 'das', 'em', 'no', 'na', 'nos', 'nas',
    'para', 'pra', 'com', 'sem', 'sobre',
    'esse', 'essa', 'isso', 'este', 'esta', 'aquele', 'aquela',
})


def is_incomplete_utterance(value: object) -> bool:
    """Mensagem curta truncada em artigo/preposição/demonstrativo.

    Ex.: "faz o" (provável "faz o 1/2" incompleto). A IA deve pedir
    clarificação em texto em vez de chutar uma das opções. Pedidos que
    terminam em número ("faz o 2") ou com mais contexto não são afetados.
    """
    tokens = re.findall(r'[a-z0-9]+', _normalize(value))
    return bool(
        2 <= len(tokens) <= 4
        and tokens[-1] in _DANGLING_ENDINGS
    )


def _assistant_offer_context(text: str) -> str:
    """Extrai apenas capacidades oferecidas/assumidas pelo assistente.

    Incluir a fala inteira reabria tools citadas só como objetos de remoção
    ("posso remover o lembrete?"). Mantemos somente sentenças de recomendação ou
    compromisso e descartamos qualquer sentença de remoção.
    """
    normalized = _normalize(text)
    kept: list[str] = []
    for sentence in re.split(r'[.!?\n]+', normalized):
        if not sentence.strip() or re.search(r'\bremov\w*\b', sentence):
            continue
        if re.search(
            r'\b(?:recomend\w*|suger\w*|vou\s+seguir|vamos\s+seguir|inclu\w*|'
            r'adicion\w*|colo(?:c|qu)\w*)\b',
            sentence,
        ):
            kept.append(sentence.strip())
    return ' '.join(kept)


def _latest_user_text(history: list[dict]) -> str:
    for message in reversed(history or []):
        if message.get('role') == 'user':
            text = _normalize(message.get('content'))
            if text.strip():
                return text.strip()
    return ''


def _previous_model_text(history: list[dict]) -> str:
    """Última fala útil do modelo anterior à última fala do usuário."""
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
            return content
    return ''


def _is_conversational_turn(text: str) -> bool:
    normalized = re.sub(r'[!.,;:]+', ' ', text).strip()
    return normalized in _CONVERSATIONAL_PHRASES


def _is_detail_clarification(model_text: str) -> bool:
    """Diferencia uma pergunta de briefing de uma oferta conversacional genérica."""
    return bool(
        model_text
        and '?' in model_text
        and not _COMPLETED_ACTION_RE.search(model_text)
        and _CLARIFICATION_DETAIL_RE.search(model_text)
    )


def recommendation_is_authorized(history: list[dict]) -> bool:
    """Só um pedido explícito de cartão extra autoriza o default automático."""
    latest = _latest_user_text(history)
    # A confirmação preserva a oferta explícita via contexto; uma recomendação
    # de estilo não autoriza a inserção automática de outro cartão.
    return _has_non_negated_match(latest, _EXTRA_RECOMMENDATION_RE)


def requires_text_response(history: list[dict]) -> bool:
    """Casos claros de conselho/pergunta/corte não autorizam operações.

    O modelo continua interpretando linguagem e escrevendo a resposta. Este gate
    apenas impede o reparo de cobertura de converter conversa em execução.
    """
    latest = _latest_user_text(history)
    # Uma pergunta pode carregar uma ação concreta na sequência ("...? mostra no
    # painel"). Nesse caso a ação vence: bloquear as tools tornaria o pedido
    # impossível de atender.
    action_clause = bool(_ACTION_CLAUSE_RE.search(latest))
    return bool(
        is_incomplete_action(latest)
        or _is_conversational_turn(latest)
        or (
            not action_clause
            and (
                _INFORMATIONAL_REQUEST_RE.search(latest)
                or _ADVICE_REQUEST_RE.search(latest)
            )
        )
    )


def is_choice_followup(history: list[dict]) -> bool:
    """Uma referência curta retoma a oferta imediata, inclusive sem interrogação."""
    return bool(
        _CHOICE_FOLLOWUP_RE.search(_latest_user_text(history))
        and _previous_model_text(history)
    )


def _routing_text(history: list[dict]) -> str:
    latest = _latest_user_text(history)
    if requires_text_response(history):
        return latest
    if _has_phrase(latest, 'nao era isso', 'desfaz', 'desfazer', 'reverte', 'rollback', 'undo'):
        return latest
    is_short_confirmation = is_short_affirmative(latest)
    previous_model = _previous_model_text(history)

    if is_choice_followup(history):
        # Uma escolha pode ter verbo explícito e a oferta pode não terminar em
        # pergunta. Carregue só o turno imediatamente anterior, sem ressuscitar
        # pedidos antigos nem tornar suas tools obrigatórias.
        users = [
            _normalize(message.get('content')).strip()
            for message in history if message.get('role') == 'user'
        ]
        previous_user = users[-2] if len(users) > 1 else ''
        return ' '.join((latest, previous_user, previous_model))

    # Uma resposta mais longa também pode apenas completar um briefing solicitado
    # pelo modelo (ex.: formato + tamanho). Nesse caso, o pedido de criação está nos
    # turnos imediatamente anteriores e precisa continuar participando do roteamento.
    previous_turn_completed = bool(_COMPLETED_ACTION_RE.search(previous_model))
    is_clarification_answer = _is_detail_clarification(previous_model)
    should_carry_context = (
        not previous_turn_completed
        and (is_short_confirmation or is_clarification_answer)
    )
    if not should_carry_context:
        return latest

    # Mantém apenas o segmento de usuário desde a última ação concluída. Isso
    # sustenta briefing → confirmação (que pode ter duas respostas do usuário),
    # sem ressuscitar widgets de turnos já finalizados.
    current_segment: list[str] = []
    for message in history or []:
        role = message.get('role')
        content = _normalize(message.get('content')).strip()
        if role == 'model' and _COMPLETED_ACTION_RE.search(content):
            current_segment = []
        elif role == 'user' and content:
            current_segment.append(content)
    context = current_segment or [latest]
    # O contexto de oferta é seguro somente em uma confirmação curta. Uma resposta
    # de briefing mais longa deve ser guiada pelo que o usuário acabou de especificar.
    if is_short_confirmation:
        offer_context = _assistant_offer_context(previous_model)
        if offer_context:
            context.append(offer_context)
    # A pergunta antiga fornece o assunto, mas não define a intenção deste turno.
    return ' '.join([latest, *(part for part in context if part and part != latest)])


def routing_text(history: list[dict]) -> str:
    """Texto normalizado usado pelo roteador, exposto para validação de cobertura."""
    return _routing_text(history)


def request_messages(history: list[dict]) -> list[str]:
    """Falas do usuário, no texto original, do pedido em curso.

    Quando o roteador carrega o contexto (resposta a uma pergunta do modelo),
    o pedido começa na última ação concluída; senão é só a última fala. Serve
    para briefings que o gerador lê sem ver a conversa.
    """
    latest = next(
        (str(m.get('content')).strip() for m in reversed(history or [])
         if m.get('role') == 'user' and str(m.get('content') or '').strip()),
        '',
    )
    if not latest or _routing_text(history) == _normalize(latest).strip():
        return [latest] if latest else []
    segment: list[str] = []
    for message in history or []:
        content = str(message.get('content') or '').strip()
        if message.get('role') == 'model' and _COMPLETED_ACTION_RE.search(_normalize(content)):
            segment = []
        elif message.get('role') == 'user' and content:
            segment.append(content)
    return segment or [latest]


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
    # Labels compostos aparecem frequentemente em ordem diferente da fala
    # ("Física do Áudio" vs. "áudio na física"). Um termo distintivo em comum é
    # suficiente; palavras genéricas não identificam alvo.
    generic = {'widget', 'html', 'monitor', 'painel', 'cartao', 'do', 'da', 'de'}
    label_words = _tokens(_normalize(widget.get('label'))) - generic
    if label_words & (_tokens(text) - generic):
        return True
    return False


def _has_phrase(text: str, *phrases: str) -> bool:
    return any(phrase in text for phrase in phrases)


def _match_is_negated(text: str, start: int) -> bool:
    return bool(_NEGATION_BEFORE_CAPABILITY_RE.search(text[max(0, start - 96):start]))


def _has_non_negated_match(text: str, pattern: re.Pattern[str]) -> bool:
    matches = list(pattern.finditer(text))
    return any(not _match_is_negated(text, match.start()) for match in matches)


def negated_creation_tools(text: str) -> set[str]:
    """Tools cujas menções aparecem somente sob negação/exclusão local."""
    normalized = _normalize(text)
    negated: set[str] = set()
    for tool_name, pattern in _CREATION_CAPABILITY_PATTERNS.items():
        matches = list(pattern.finditer(normalized))
        if matches and all(_match_is_negated(normalized, match.start()) for match in matches):
            negated.add(tool_name)
    return negated


def requested_creation_tools(
    text: str,
    *,
    allow_recommendation_default: bool = True,
) -> set[str]:
    """Capacidades de criação explicitamente pedidas, inclusive indisponíveis.

    O resultado não é filtrado pela plataforma. Isso permite que a camada de chat
    explique uma capacidade ausente em vez de simplesmente esquecê-la.
    """
    text = _normalize(text)
    words = _tokens(text)
    signals = analyze_intent(text)
    matches: set[str] = set()

    if 'pomodoro' in words:
        matches.add('pomodoro_create')
    elif 'cronometro' in words:
        matches.add('stopwatch_create')
    elif 'timer' in words or 'despertador' in words or _has_phrase(text, 'contagem regressiva'):
        matches.add('timer_create')

    if 'relogio' in words and 'analogico' not in words:
        matches.add('clock_create')
    if words & {'bateria'} or _has_phrase(text, 'na tomada'):
        matches.add('battery_get')

    if words & {'lembrete', 'lembrar', 'lembra', 'remedio'}:
        matches.add('reminder_create')
    if words & {'clima', 'previsao', 'temperatura'} or _has_phrase(
        text, 'vai fazer sol', 'faz sol', 'vai chover', 'vai fazer calor',
        'vai fazer frio', 'previsao do tempo',
    ):
        matches.add('weather_get')
    if words & {'api', 'bitcoin', 'cotacao', 'cripto', 'dolar', 'ethereum', 'euro'}:
        matches.add('http_monitor_create')
    system_monitor_requested = bool(
        words & {'cpu', 'disco', 'memoria', 'ram', 'sistema', 'system', 'sistrm'}
        or re.search(r'\b(?:sistem\w*|system|sistrm)\b', text)
        # "monitor" sozinho, em um pedido de criação, é o nome natural do
        # monitor de sistema. Domínios de rede/cotação continuam no monitor
        # HTTP em vez de gerar dois widgets concorrentes.
        or ('monitor' in words and not words & _NON_SYSTEM_MONITOR_TERMS)
    )
    if system_monitor_requested:
        matches.add('system_stats_get')

    deck_intent = bool(words & {'atalho', 'atalhos', 'botao', 'botoes', 'deck'})
    # Termos de transporte são inequivocamente mídia; já nomes de app (Spotify)
    # podem ser itens de um deck em construção e não devem derrubar o deck.
    media_transport_terms = {'midia', 'musica', 'player', 'volume', 'play', 'pausar', 'proxima', 'anterior', 'faixa'}
    media_app_terms = {'spotify'}
    media_transport_requested = bool(words & media_transport_terms)
    media_requested = media_transport_requested or (
        bool(words & media_app_terms) and not deck_intent
    )
    if media_requested:
        matches.add('media_create')
    # Um deck que só lista TRANSPORTE ("play/pause, próxima, anterior") é o caso
    # que o prompt proíbe: resolve no media_player nativo. Já "controle de mídia
    # E um deck de atalhos" (sem verbos de transporte) mantém os dois — por isso a
    # supressão olha só os verbos, não os substantivos de mídia.
    media_transport_verbs = {'play', 'pausar', 'pausa', 'tocar', 'proxima', 'anterior'}
    if deck_intent and not (words & media_transport_verbs):
        matches.add('controls_deck_create')

    custom_specific = bool(words & {
        'calendario', 'checklist', 'dashboard', 'diagrama', 'explicacao', 'grafico', 'habitos',
        'jogo', 'lousa', 'progresso', 'simulador', 'trilha', 'tutorial',
        # "relógio analógico/estilizado" continua sendo HTML: o clock nativo é digital.
        'analogico',
    })
    generic_custom = bool(words & {'dashboard', 'painel', 'widget'})
    custom_visual = custom_specific or (generic_custom and not matches)
    pure_computation = bool(
        words & {'calculo', 'codigo', 'conversao', 'python'}
        or _has_phrase(text, 'faltam ate', 'quantos dias')
    )
    if custom_visual:
        matches.add('ai_dynamic_html_create')
    if pure_computation:
        matches.add('ai_dynamic_create')
    if 'contador' in words:
        matches.update({'ai_dynamic_create', 'ai_dynamic_html_create'})

    # Somente um pedido explícito de cartão extra autoriza este default. Pomodoro
    # é o único widget nativo com defaults maduros que não exige cidade/duração.
    # Pedidos de skin ("qual skin sugere?") estão excluídos: sugerir tema não é
    # autorizar um widget extra — a sugestão deve vir primeiro, em texto.
    recommendation_requested = (
        signals.recommendation
        and _has_non_negated_match(text, _EXTRA_RECOMMENDATION_RE)
    )
    if allow_recommendation_default and recommendation_requested and matches:
        if matches == {'ai_dynamic_html_create'} and generic_custom and not custom_specific:
            matches.clear()
        matches.add('pomodoro_create')

    matches.difference_update(negated_creation_tools(text))
    # Menção regida por verbo de remoção ("remove o cronômetro") não autoriza
    # criação — sem isso o seletor oferecia stopwatch_create e o modelo caía no
    # remove+recria no mesmo turno. Compostos ("remove X e adiciona Y") mantêm Y.
    matches.difference_update(removal_governed_creation_tools(text))

    return matches


def is_actionable_creation_request(text: str) -> bool:
    """Distingue um comando de criação de negação ou pergunta informativa.

    ``requested_creation_tools`` identifica capacidades mencionadas e, de propósito,
    não decide se elas devem ser executadas. Esta função é o gate conservador usado
    quando a camada de chat pretende tornar várias chamadas obrigatórias.
    """
    normalized = _normalize(text)
    signals = analyze_intent(normalized)
    return bool(
        signals.creation_request
        and not _NEGATED_CREATION_RE.search(normalized)
        and not _INFORMATIONAL_REQUEST_RE.search(normalized)
        and not _ADVICE_REQUEST_RE.search(normalized)
        and not is_incomplete_action(normalized)
    )


def _typesafe_desired_tools(
    typesafe: TurnSignals | None,
    widgets: list[dict],
) -> set[str]:
    """Tools que o julgamento semântico apoia, sem filtrar disponibilidade.

    Sinal aditivo: o chamador só acrescenta esses candidatos à seleção, nunca
    remove tools que a regex já reconheceu.
    """
    if typesafe is None:
        return set()

    if typesafe.primary_action == 'create':
        if not typesafe.creation_domain:
            return set()
        return {_TYPESAFE_DOMAIN_TOOLS[typesafe.creation_domain]}

    if typesafe.primary_action == 'update':
        has_html = any(
            isinstance(widget, dict) and widget.get('type') == 'html'
            for widget in widgets
        )
        has_native = any(
            isinstance(widget, dict) and widget.get('type') != 'html'
            for widget in widgets
        )
        desired: set[str] = set()
        if has_native or not widgets:
            desired.add('layout_update_widget')
        if has_html:
            desired.add('layout_update_html_widget')
        return desired

    tool_name = _TYPESAFE_ACTION_TOOLS.get(typesafe.primary_action or '')
    return {tool_name} if tool_name else set()


def _typesafe_conversational_only(typesafe: TurnSignals | None) -> bool:
    """Turno de conversa sem nenhuma ação/domínio apoiado pelo julgamento."""
    return bool(
        typesafe is not None
        and typesafe.conversational
        and typesafe.primary_action is None
        and typesafe.creation_domain is None
    )


def select_tool_schemas(
    schemas: list[dict],
    history: list[dict],
    current_layout: dict | None = None,
    *,
    typesafe: TurnSignals | None = None,
) -> list[dict]:
    """Retorna schemas relevantes, preservando todos em intenções desconhecidas.

    ``typesafe`` (opcional) é o julgamento semântico do turno. Em intenções já
    reconhecidas ele é aditivo (acrescenta candidatos, nunca remove); em turnos
    não reconhecidos, força texto para conversa ou estreita o fallback global
    para a família de tools correspondente.
    """
    if not schemas:
        return []
    if requires_text_response(history):
        return []

    available = {
        schema.get('name'): schema
        for schema in schemas
        if isinstance(schema, dict) and schema.get('name')
    }
    text = _routing_text(history)
    words = _tokens(text)
    signals = analyze_intent(text)
    negated_creation = bool(_NEGATED_CREATION_RE.search(text))
    # A pergunta informacional é ancorada no início. No texto de roteamento
    # concatenado, uma pergunta antiga ("O que você pode fazer?") passaria a
    # dominar e bloquear a criação pedida agora — por isso olhamos a fala atual.
    # Pergunta + ação concreta ("...? mostra no painel") não é turno informativo.
    latest_user_text = _latest_user_text(history)
    informational_request = bool(
        _INFORMATIONAL_REQUEST_RE.search(latest_user_text)
        and not _ACTION_CLAUSE_RE.search(latest_user_text)
    )
    # Pergunta de sugestão de skin ("qual skin sugere?"): só texto com opções,
    # nenhuma tool — agir aqui criava widget não pedido e skin com briefing eco.
    if is_skin_suggestion_question(_latest_user_text(history)):
        return []
    # Mensagem truncada ("faz o"): só texto pedindo clarificação, nunca chute.
    if is_incomplete_utterance(text):
        return []
    widgets, widget_types = _layout_widget_types(current_layout)
    current_columns = (current_layout or {}).get('columns')
    selected: set[str] = set()
    recognized = False

    # Operações de layout têm precedência sobre criação: isso evita oferecer uma
    # segunda criação para follow-ups como "diminua ele" ou "deixe no modo claro".
    if _has_phrase(text, 'nao era isso', 'desfaz', 'desfazer', 'reverte', 'rollback', 'undo'):
        selected.add('layout_rollback')
        recognized = True

    if words & {'apaga', 'apague', 'exclui', 'excluir', 'remove', 'remova', 'remover', 'retira', 'retirar', 'tira', 'tire', 'tirar'}:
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

    full_screen_intent = signals.fullscreen
    size_intent = full_screen_intent or has_geometry_intent(text)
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

    skin_intent = is_skin_request(text)
    style_intent = bool(
        skin_intent
        or words & {'cor', 'cores', 'escuro', 'estilo', 'fonte', 'light', 'skin', 'tema'}
        or _has_phrase(text, 'modo claro', 'modo escuro')
    )
    html_widgets = [
        widget for widget in widgets
        if isinstance(widget, dict) and widget.get('type') == 'html'
    ]
    targeted_html = any(
        widget.get('type') == 'html' and _mentions_widget(widget, text)
        for widget in widgets
        if isinstance(widget, dict)
    )
    if len(widgets) == 1 and widgets[0].get('type') == 'html':
        targeted_html = True
    if signals.regenerate and len(html_widgets) == 1:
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

    generic_update = bool(_UPDATE_RE.search(text) or signals.regenerate)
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
    explicit_creation = bool(
        _EXPLICIT_CREATE_RE.search(text)
        and not is_choice_followup(history)
        and not html_variant_intent
        and not (signals.regenerate and targeted_html)
        and not negated_creation
        and not informational_request
    )
    if full_screen_intent and widgets and (len(widgets) > 1 or explicit_creation):
        selected.add('layout_remove_widget')
    has_layout_intent = bool(selected & _LAYOUT_TOOLS)
    route_creation = explicit_creation or not has_layout_intent or not widgets

    creation_matches: set[str] = set()
    if route_creation:
        creation_matches = requested_creation_tools(
            text,
            allow_recommendation_default=recommendation_is_authorized(history),
        )

        # Menções em negações/perguntas servem como contexto de conversa, não como
        # autorização para criar cartões. Marcar como reconhecido mantém o fallback
        # global de schemas fechado nesses dois casos inequívocos.
        if negated_creation or informational_request:
            recognized = True
        # Pergunta pura não autoriza criação; já a negação é POR TOOL (tratada em
        # requested_creation_tools) — "não quero timer, quero um cronômetro" tem
        # uma negação e um pedido positivo na mesma frase, e o positivo vale.
        if creation_matches and informational_request:
            creation_matches.clear()

        # Pedido explícito de criação sem domínio reconhecido é, por definição,
        # um widget personalizado. Mantém os nativos fora sem impedir o fallback
        # global para frases que o roteador realmente não entendeu.
        if explicit_creation and not creation_matches and not negated_creation:
            creation_matches.add('ai_dynamic_html_create')

        # Grade 100% ocupada: nenhum preset cabe. Emitir criação aqui só geraria
        # preflight rejeitado; a pré-condição do prompt manda responder SÓ texto,
        # propondo remover/trocar (o llm ainda avisa isso explicitamente).
        if full_grid_creation_blocked(history, current_layout):
            return []

        if creation_matches:
            selected.update(creation_matches)
            recognized = True

    # O executor resolve ``__last_added__`` depois que a criação ocorreu. Portanto,
    # em um pedido composto para criar um widget compatível e aplicar uma skin, as
    # duas tools precisam chegar ao modelo mesmo quando o layout ainda está vazio.
    if skin_intent and creation_matches & _SKIN_COMPATIBLE_CREATION_TOOLS:
        selected.add('layout_apply_skin')
        recognized = True

    semantic_tools = _typesafe_desired_tools(typesafe, widgets)

    if not recognized:
        if any(phrase in text for phrase in _CONVERSATIONAL_PHRASES):
            return []
        if _typesafe_conversational_only(typesafe):
            return []
        semantic_available = semantic_tools & available.keys()
        if semantic_available:
            return [schema for schema in schemas if schema.get('name') in semantic_available]
        return schemas

    # Em intenção reconhecida o julgamento é aditivo: acrescenta candidatos que
    # apoia, nunca remove os que a regex já selecionou.
    selected |= semantic_tools

    # Se uma capacidade reconhecida não existe nesta plataforma (ex.: media no
    # Linux), não oferecemos uma tool diferente como substituto enganoso.
    selected_available = selected & available.keys()
    return [schema for schema in schemas if schema.get('name') in selected_available]
