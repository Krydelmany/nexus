"""
Nexus Core — Montagem dos prompts (arquitetura em DOIS ESTÁGIOS).

Estágio 1 — ORQUESTRADOR (build_full_prompt, usado por llm.get_action_from_history):
- identity.py    — IDENTIDADE e tom
- core_rules.py  — escada de decisão + roteamento de tools + tamanhos/grid
- contextos dinâmicos (layout, dimensões, comandos, apps, ações, perfil)
O orquestrador NUNCA escreve HTML: as tools de HTML recebem um briefing em português
(brief/change_brief/skin_brief) — por isso nenhum guia de design entra aqui.

Estágio 2 — GERADOR DE HTML (build_html_generation_prompt, usado por
llm.generate_widget_html): HTML_GENERATOR_ROLE + restrições + guia de design completo
+ dimensões + comandos + exemplos few-shot + perfil. Chamada sem tools, temperatura
criativa, que transforma o briefing em HTML.

As dimensões em px têm UMA fonte: build_dimensions_context (por nº de colunas).
"""

import json
import re
from layout_ops import get_widget_size, DEFAULT_COLUMNS, DEFAULT_ROWS
from layout_grid import SIZE_DIMENSIONS, SIZE_HEIGHT_PX
from user_profile_store import is_neutral_profile

from .identity import IDENTITY
from .core_rules import CORE_RULES

# Versão do prompt — logada em cada llm_call/trace para correlacionar mudanças de
# prompt com as métricas (acerto de tool, tokens, latência). Bump a cada mudança
# de conteúdo: MAJOR = reestruturação, MINOR = regra nova/removida, PATCH = ajuste.
# 3.0.0 = dois estágios (orquestrador com briefings + gerador de HTML dedicado).
# 3.1.0 = regra nova: min-width:0 em filhos flex com texto truncado (nowrap+ellipsis)
# para evitar vazamento de conteúdo (título/artista de mídia longos cortando o card).
# 3.2.0 = AVAILABLE COMMANDS agora marca 'args OBRIGATÓRIOS' e avisa que botão sem eles
# é rejeitado (deck inteiro) — reforça a validação nova de missing_required_args.
# 3.3.0 = SKINS agora cobre button_grid (contrato nexus_buttons) — deck ganhou suporte
# a tema visual igual media_player/system_monitor.
# 3.4.0 = canvas canônico 800×480: alturas 100/210/430 (era 120/248/504), gap 10 e
# grade FIXA de 4 linhas sem scroll — add em grade cheia agora falha com erro honesto.
# 3.4.1 = default do timer: small → large (2×2) — padronização visual dos widgets.
# 3.5.0 = esclarecimento em uma rodada para widgets personalizados subespecificados +
# feedback obrigatório com finalidade, tamanho e suposições após criar/alterar.
# 3.6.0 = resize puro preserva HTML/estado; regeneração fica restrita a mudanças de
# conteúdo, interação ou composição visual.
# 3.7.0 = schemas de tools passam por seleção conservadora por intenção; pedidos
# desconhecidos mantêm o conjunto completo como fallback, sem truncar histórico.
# 3.8.0 = widgets HTML interativos podem salvar/restaurar estado JSON por uma ponte
# postMessage limitada, sem liberar storage, rede ou same-origin no sandbox.
# 3.8.1 = confirmações de remoção necessárias para criar um novo widget em tela cheia
# preservam a intenção original e executam remoção + criação + posicionamento juntas.
# 3.9.0 = resize semântico de HTML gera para o tamanho final; reduções recompõem o
# conteúdo e variantes por size preservam a versão anterior, estado e configuração.
# 3.9.1 = apps HTML com abas preservam viewport estável; evita auto-fit variável entre
# painéis de um widget screen.
# 3.10.0 = pedidos compostos têm cobertura obrigatória; capacidades refletem os plugins
# realmente carregados e confirmações retomam um plano estruturado sem nova solicitação.
# 3.11.0 = criações compatíveis com skin devem emitir as duas tools no mesmo turno;
# widgets sem suporte visual não podem prometer uma skin aplicada.
# 3.12.0 = tema/visual com referência concreta (ex.: "tema do Homem de Ferro")
# é tratado como skin na criação e alteração de widgets compatíveis.
# 3.13.0 = conselho antes de agir, esclarecimento de mensagens cortadas e escolha
# contextual sem widgets extras; ajuda direta sem catálogo obrigatório e skins
# aplicadas antes da próxima criação, respeitando alvos adiados pelo usuário.
# 3.14.0 = controles de mídia usam o player nativo; conflitos de espaço/tipo exigem
# proposta concreta e confirmação antes de emitir tools que falhariam.
# 3.15.1 = 12 presets de tamanho (novos: wide, big, banner, column, portrait, hero)
# espelhados de shared-types/layout_grid nas dimensões do prompt.
# 3.16.0 = widgets nativos clock/stopwatch/battery no roteamento e nas capacidades.
# 3.17.0 = coerência de tamanhos: os 12 presets aparecem no núcleo estático (antes só
# 6 — o modelo negava que 3×2 existia), tradução pedido-numérico→preset, defaults por
# tipo completos, skins não-compatíveis incluem clock/stopwatch/battery, posição
# pedida exige criação+reorder, system_stats sem temperatura, guia HTML com px/alturas
# reais e composição dos presets novos.
# 3.17.1 = posicionamento composto (uma chamada de reorder por widget posicionado) e
# plano ativo completo (remoção + criação + posição no mesmo turno).
# 3.18.0 = APIs verificadas sem contradição com o plugin (wttr.in bloqueada; umidade
# via Open-Meteo) e json_path obrigatório para URL própria (perguntar, não chutar).
# 3.18.1 = checklist/lista/jogo com finalidade clara já é briefing suficiente (criar
# com defaults), sem interrogatório de itens.
# 3.18.2 = posicionamento com exemplo de monitor 3×2 no topo; "vou posicionar" sem
# reorder no lote é promessa vazia.
# 3.19.0 = tratamento preferido derivado de first_name/last_name do perfil.
# 3.19.1 = vocativo é o primeiro nome (idoso ganha tom respeitoso, sem honorífico
# de sobrenome — no Brasil "Sr./Sra." soa estrangeiro e exigiria gênero).
# 3.19.2 = nota de grade cheia em modo texto passa a ser anexada em runtime
# (_FULL_GRID_TEXT_ONLY_NOTE), então turnos com e sem a nota precisam de coortes
# separadas em metrics (llm_call grava prompt_version).
# 4.0.0 = Conversa Principal: catálogo completo em todo turno (3 tools de layout no
# lugar de 9), o modelo vê o resultado das ações antes de responder, registro do que
# foi feito volta no histórico; regras por palavra removidas do código e do prompt.
# 4.1.0 = depois de cada ação o modelo continua até terminar o pedido composto;
# corrigir um valor edita o cartão em vez de remover e recriar.
PROMPT_VERSION = "4.1.0"


# ---------------------------------------------------------------------------
# Builders de contexto dinâmico
# ---------------------------------------------------------------------------


def build_layout_context(current_layout: dict | None) -> str:
    """
    Gera a seção de contexto do layout atual para injetar no prompt do Gemini.
    Inclui uma visualização ASCII da grade e a lista de widgets com IDs, tipos e posições.

    A grade pinta o SPAN completo de cada widget (um 2×2 ocupa 4 células: âncora com o
    label, continuações com '·label') — sem isso o modelo acha que células cobertas
    estão livres e erra decisões de colisão/posicionamento.

    Retorna string vazia se não houver layout ou se estiver vazio.
    """
    if not current_layout:
        return ""

    columns = current_layout.get('columns', DEFAULT_COLUMNS)
    rows = current_layout.get('rows') or DEFAULT_ROWS
    widgets = current_layout.get('widgets', [])

    if not widgets:
        return f"\n\nCURRENT LAYOUT: Grade vazia ({columns} colunas × {rows} linhas). Nenhum widget."

    widgets_summary = []
    for w in widgets:
        summary = {
            "id": w.get("id"),
            "type": w.get("type"),
            "label": w.get("label"),
        }
        if w.get("gridColumn") is not None and w.get("gridRow") is not None:
            summary["position"] = f"({w['gridColumn']}, {w['gridRow']})"
        summary["size"] = get_widget_size(w)
        # Para HTML widgets: expõe descrição para o LLM poder regenerar o HTML ao atualizar
        if w.get("type") == "html" and w.get("_dynamic_description"):
            summary["description"] = w["_dynamic_description"]
        widgets_summary.append(summary)

    # Grade ASCII com spans pintados para raciocínio espacial do LLM
    grid: list[list[str | None]] = [[None] * columns for _ in range(rows)]
    for w in widgets:
        c0, r0 = w.get('gridColumn'), w.get('gridRow')
        if c0 is None or r0 is None:
            continue
        span_c, span_r = SIZE_DIMENSIONS.get(get_widget_size(w), (1, 1))
        label = (w.get('label') or w.get('type') or '?')[:7]
        for r in range(r0, min(r0 + span_r, rows)):
            for c in range(c0, min(c0 + span_c, columns)):
                if grid[r][c] is None:
                    grid[r][c] = label if (r == r0 and c == c0) else ('·' + label)[:7]

    grid_vis = '\n'.join(
        '| ' + ' | '.join(f'{cell or "":<7}' for cell in row) + ' |'
        for row in grid
    )

    return (
        f"\n\nCURRENT LAYOUT (grade: {columns} colunas × {rows} linhas):\n"
        f"Visual ('·label' = continuação de um widget maior que 1 célula; célula em "
        f"branco = LIVRE):\n{grid_vis}\n\n"
        f"Widgets:\n{json.dumps(widgets_summary, ensure_ascii=False, indent=2)}\n"
        f"Use estes IDs em layout_edit_widget e layout_arrange."
    )


# Espelha GRID_GEOMETRY/SIZE_HEIGHT em packages/shared-types/src/index.ts (canvas
# canônico do Pi: 800×480, status bar 30, padding 10, gap 10, 4 linhas de 100px) —
# a largura real de um widget HTML depende do nº de colunas do grid, NÃO é fixa em 780.
# Colspan/alturas vêm de layout_grid (fonte única do backend p/ os 12 presets).
_GRID_TOTAL_W = 780
_GRID_GAP = 10


def build_dimensions_context(current_layout: dict | None) -> str:
    """
    Injeta as dimensões REAIS (px) de cada size para a contagem de colunas ATUAL.
    É a ÚNICA fonte de dimensões do prompt (o núcleo estático não documenta px):
    num grid de 3-4 colunas o mesmo 'large' é mais estreito que em 2 colunas — sem
    isto a IA projeta HTML para 780px e ele vaza quando o iframe é menor.
    """
    if not current_layout:
        return ""
    columns = current_layout.get('columns', DEFAULT_COLUMNS) or DEFAULT_COLUMNS
    col_w = (_GRID_TOTAL_W - (columns - 1) * _GRID_GAP) / columns

    def _w(size: str) -> int:
        eff = min(SIZE_DIMENSIONS[size][0], columns)
        return round(eff * col_w + (eff - 1) * _GRID_GAP)

    lines = []
    for size, (cols, _rows) in SIZE_DIMENSIONS.items():
        note = ' (precisa de 4 colunas; limitado à largura atual)' if cols >= 4 and columns < 4 else ''
        lines.append(f"  {size:<9} → {_w(size)}×{SIZE_HEIGHT_PX[size]}px{note}")

    return (
        f"\n\nACTUAL WIDGET DIMENSIONS — grid ATUAL = {columns} colunas. Projete "
        f"qualquer HTML para ESTES px exatos:\n"
        + "\n".join(lines)
        + f"\n  A largura do iframe MUDA com o nº de colunas: em {columns} colunas, 'large' = {_w('large')}px "
        "(não 780). Se você for mudar as colunas neste mesmo turno, projete para as dimensões DEPOIS da mudança."
        "\n  A grade é FIXA: 4 linhas na tela física de 800×480, SEM scroll. Widget novo que não couber "
        "é rejeitado com erro — se a grade estiver cheia, proponha remover ou diminuir um widget existente."
    )


def build_size_hints_context() -> str:
    """
    Gera hints de tamanho declarados por cada plugin via get_widget_sizes().
    Retorna string vazia se nenhum plugin declarar variantes.
    """
    from plugins import AVAILABLE_PLUGINS

    size_hints = []
    for PluginClass in AVAILABLE_PLUGINS:
        try:
            plugin = PluginClass()
            variants = plugin.get_widget_sizes()
            if variants:
                lines = ', '.join(f"{s}={desc}" for s, desc in variants.items())
                size_hints.append(f"  {plugin.namespace}: {lines}")
        except Exception:
            pass

    if not size_hints:
        return ""

    return "\n\nPLUGIN SIZE VARIANTS:\n" + "\n".join(size_hints)


_CREATION_CAPABILITY_LABELS = {
    'timer_create': 'timer',
    'pomodoro_create': 'Pomodoro',
    'system_stats_get': 'monitor de CPU/RAM',
    'http_monitor_create': 'monitor de API/cotação',
    'weather_get': 'clima',
    'ai_dynamic_create': 'widget de cálculo Python',
    'ai_dynamic_html_create': 'widget visual personalizado',
    'controls_deck_create': 'deck de botões',
    'reminder_create': 'lembrete diário',
    'media_create': 'controle de mídia',
    'clock_create': 'relógio',
    'stopwatch_create': 'cronômetro',
    'battery_get': 'bateria do host',
}


def build_capabilities_context(available_tool_names: list[str] | set[str] | None) -> str:
    """Declara capacidades reais da plataforma para impedir promessas impossíveis."""
    if available_tool_names is None:
        return ""
    available_names = set(available_tool_names)
    available = [
        label for name, label in _CREATION_CAPABILITY_LABELS.items()
        if name in available_names
    ]
    unavailable = [
        label for name, label in _CREATION_CAPABILITY_LABELS.items()
        if name not in available_names
    ]
    return (
        "\n\n## CAPACIDADES DESTA EXECUÇÃO\n\n"
        f"Disponíveis agora: {', '.join(available) or 'nenhuma criação de widget'}.\n"
        f"Indisponíveis nesta plataforma: {', '.join(unavailable) or 'nenhuma'}.\n"
        "Use somente capacidades disponíveis. Se o usuário pedir uma indisponível, "
        "diga isso explicitamente e explique a limitação em uma frase; nunca prometa "
        "executá-la, nunca a omita em silêncio e nunca substitua por um cartão falso."
    )


def build_examples_context(user_prompt: str = "") -> str:
    """
    Injeta a biblioteca de widgets de exemplo (few-shot) para ai_dynamic_html_create.

    Sempre inclui um ÍNDICE compacto de todos (barato em tokens); inclui o HTML
    COMPLETO apenas dos exemplos mais relevantes ao pedido atual (até 2), para não
    inflar o prompt a cada chamada. Sem biblioteca → string vazia.

    Usado apenas pelo estágio 2 (build_html_generation_prompt) — o orquestrador
    não escreve HTML e não precisa dos exemplos.
    """
    from example_widgets import list_examples, select_relevant

    examples = list_examples()
    if not examples:
        return ""

    index = "\n".join(
        f"  - {e['name']} ({e['size']}): {e['when_to_use']}" for e in examples
    )
    out = (
        "\n\nWIDGET EXAMPLE LIBRARY (referência de qualidade para ai_dynamic_html_create):\n"
        "Se o pedido se parecer com um destes, ADAPTE o exemplo (mantenha o padrão visual, as "
        "fontes e a estrutura) em vez de criar do zero — ajuste textos, dados e cores ao pedido. "
        "Se nenhum servir, siga o GUIA DE DESIGN normalmente.\n"
        + index
    )

    relevant = select_relevant(user_prompt, k=2)
    if relevant:
        out += "\n\nEXEMPLOS COMPLETOS mais próximos do pedido atual (use como base):\n"
        for e in relevant:
            out += (
                f"\n### {e['name']} — {e['when_to_use']} "
                f"(intent={e['intent']}, size={e['size']})\n"
                f"```html\n{e['html']}\n```\n"
            )
    return out


_APP_LAUNCH_KEYWORDS = {
    'abrir', 'abra', 'abre', 'app', 'apps', 'aplicativo', 'aplicativos', 'programa',
    'programas', 'deck', 'atalho', 'atalhos', 'launcher', 'setup', 'foco', 'dev',
    'trabalho', 'executar', 'rodar', 'iniciar', 'launch', 'botao', 'botão', 'botoes',
    'botões',
}


def build_apps_context(user_prompt: str = "") -> str:
    """
    Injeta AVAILABLE APPS — o catálogo de apps instalados que o comando app.open pode
    abrir (open_app, Tier 2). Gated para economizar tokens nos turnos sem relação:
    entra se a mensagem tem palavra-chave de "abrir/app/deck" OU se cita o NOME de um
    app do catálogo ("coloca o Spotify aí" não tem keyword, mas tem o nome).
    Catálogo vem do app_discovery (cacheado; vazio fora do win32) → string vazia.
    """
    text = (user_prompt or '').lower()
    if not text:
        return ""
    try:
        from app_discovery import list_apps
        apps = list_apps()
    except Exception:
        return ""
    if not apps:
        return ""

    tokens = set(re.findall(r'\w+', text))
    if not tokens & _APP_LAUNCH_KEYWORDS:
        # Sem keyword — só injeta se algum nome do catálogo aparece na mensagem.
        if not any(a['name'].lower() in text for a in apps):
            return ""

    # 120 dá margem real acima do catálogo típico (~70-90 após o filtro de ruído em
    # app_discovery.py) — 60 cortava apps de verdade fora da lista (bug: Spotify/Steam/
    # Word ficavam depois do corte alfabético só por ruído não filtrado antes deles).
    names = [a['name'] for a in apps][:120]
    return (
        "\n\nAVAILABLE APPS (apps instalados que o comando app.open abre — use o NOME exato da lista):\n  "
        + ", ".join(names)
        + "\n  Para um botão que abre um app, use controls_deck_create com command='app.open' e "
        "args={\"app\":\"<nome da lista>\"}. NUNCA invente apps fora desta lista — se o usuário pedir um "
        "app que não está aqui, responda em texto que não encontrou, em vez de criar um botão morto."
    )


_SYSTEM_ACTION_KEYWORDS = {
    'webhook', 'macro', 'macros', 'perfil', 'perfis', 'profile', 'luz', 'luzes',
    'casa', 'automacao', 'automação', 'notificar', 'notificação', 'notificacao',
    'aviso', 'foco', 'modo', 'rotina', 'rotinas', 'deck', 'botão', 'botao', 'botões',
    'botoes', 'acionar', 'disparar', 'trocar',
}


def build_system_actions_context(user_prompt: str = "") -> str:
    """
    Injeta SYSTEM ACTIONS — os webhooks e macros whitelisted em system_actions.json
    que system.webhook/system.macro podem disparar (Tier 2). Mesmo modelo do
    AVAILABLE APPS: o LLM referencia por NOME, nunca URLs/comandos crus; gated por
    palavras-chave para não inflar turnos sem relação.
    """
    tokens = set(re.findall(r'\w+', (user_prompt or '').lower()))
    if not tokens & _SYSTEM_ACTION_KEYWORDS:
        return ""
    try:
        from system_actions_store import get_webhooks, get_macros
        webhooks = get_webhooks()
        macros = get_macros()
    except Exception:
        return ""
    if not webhooks and not macros:
        return ""

    parts = ["\n\nSYSTEM ACTIONS (whitelist local — use o NOME exato; nunca invente nomes fora destas listas):"]
    if webhooks:
        parts.append("  Webhooks (command='system.webhook', args={\"name\":\"<nome>\"}):")
        for name, hook in sorted(webhooks.items()):
            parts.append(f"    {name} — {hook['label']}")
    if macros:
        parts.append("  Macros (command='system.macro', args={\"name\":\"<nome>\"}):")
        for name, macro in sorted(macros.items()):
            parts.append(f"    {name} — {macro['label']} ({len(macro['steps'])} passos)")
    parts.append(
        "  Também existe system.set_profile (args={\"profile\":\"<id ou nome do perfil>\"}) para "
        "botão de troca de perfil. Se o usuário pedir um webhook/macro que não está aqui, responda "
        "em texto explicando que precisa ser configurado em system_actions.json — não crie botão morto."
    )
    return "\n".join(parts)


def build_commands_context() -> str:
    """
    Injeta os comandos REAIS do command_registry — a fonte de verdade de "o que um
    botão pode disparar". Sem isto, o LLM inventa comandos (`ns.action`, `git.sync`)
    que o device descarta em silêncio (botões fake).
    """
    from command_registry import list_commands

    cmds = list_commands()
    if not cmds:
        return ""

    lines = []
    for c in sorted(cmds, key=lambda x: x['command']):
        scope = c.get('scope', 'global')
        label = c.get('label', '')
        args = c.get('args_schema') or {}
        args_str = f" — args OBRIGATÓRIOS: {', '.join(args.keys())}" if args else ""
        lines.append(f"  {c['command']}  [{scope}]  {label}{args_str}")

    return (
        "\n\nAVAILABLE COMMANDS (os ÚNICOS comandos que um botão/deck pode disparar):\n"
        + "\n".join(lines)
        + "\n  REGRA ABSOLUTA: ao criar botões (controls_deck_create) ou ligar postMessage em HTML, "
        "use SOMENTE comandos desta lista, exatamente como escritos. NUNCA invente comandos nem use "
        "o placeholder 'ns.action' — botão com comando fora desta lista não funciona e é rejeitado. "
        "Comandos [global] funcionam sozinhos num deck; [instance] já funcionam tocando no próprio widget. "
        "Comando com 'args OBRIGATÓRIOS' listado SEMPRE precisa desse args no botão (ex: app.open "
        "SEMPRE leva args={\"app\":\"<nome>\"}) — omitir o args cria um botão que não faz nada; o deck "
        "inteiro é rejeitado se algum botão vier sem o argumento obrigatório do seu comando."
    )


# ---------------------------------------------------------------------------
# Contexto do usuário ativo — adapta widgets ao perfil (TCC: interfaces adaptativas)
# ---------------------------------------------------------------------------

_AGE_LABELS = {
    "child": "criança (6–12 anos)",
    "teen": "adolescente (13–17 anos)",
    "adult": "adulto",
    "elderly": "idoso (60+)",
}
_VISUAL_LABELS = {
    "standard": "visão padrão",
    "low_vision": "baixa visão (precisa fontes muito grandes e alto contraste)",
    "high_contrast": "preferência por alto contraste",
}
_TECH_LABELS = {
    "low": "baixa (não conhece termos técnicos)",
    "medium": "média",
    "high": "alta (desenvolvedor / power user)",
}
_STYLE_LABELS = {
    "playful": "divertido (cores, ícones, animações)",
    "balanced": "equilibrado",
    "minimal": "minimalista (mono, denso, sem decoração)",
}


def build_user_profile_context(profile: dict | None) -> str:
    """
    Gera o bloco de contexto do perfil de usuário ativo para o prompt.

    Retorna string vazia para perfis "neutros" (default sem personalização) —
    evita inflar o prompt sem necessidade. Caso contrário, injeta perfil + diretrizes
    obrigatórias de adaptação para widgets HTML e mensagens de chat.

    Posicionado no FIM do prompt (concatenado por build_full_prompt) para mitigar
    o efeito "Lost in the Middle" — informação no fim recebe mais atenção do LLM.
    """
    if is_neutral_profile(profile):
        return ""

    name = profile.get("name", "Sem nome")
    first = (profile.get("first_name") or "").strip()
    last = (profile.get("last_name") or "").strip()
    age = profile.get("age_range", "adult")
    visual = profile.get("visual_needs", "standard")
    tech = profile.get("tech_familiarity", "medium")
    style = profile.get("interaction_style", "balanced")
    context = (profile.get("context") or "").strip() or "uso geral"
    notes = (profile.get("notes") or "").strip()

    # Vocativo é o primeiro nome: no Brasil o tratamento formal por sobrenome
    # ("Sr./Sra.") soa estrangeiro — e exigiria gênero, que o perfil não tem.
    # Para idoso, o respeito vem do tom, não do honorífico.
    if age == "elderly" and first:
        treatment = f"chame a pessoa pelo primeiro nome ('{first}'), com tom respeitoso — sem gírias nem informalidade excessiva"
    elif first:
        treatment = f"chame a pessoa pelo primeiro nome ('{first}')"
    else:
        treatment = "use o nome informado, sem apelidos"

    block = f"""

## CONTEXTO DO USUÁRIO ATIVO

Você está gerando widgets para uma pessoa específica. Considere SEMPRE este perfil ao responder e ao criar qualquer widget (especialmente via ai_dynamic_html_create):

- Nome: {name}
- Tratamento preferido: {treatment}
- Faixa etária: {_AGE_LABELS.get(age, age)}
- Necessidades visuais: {_VISUAL_LABELS.get(visual, visual)}
- Familiaridade técnica: {_TECH_LABELS.get(tech, tech)}
- Estilo de interação preferido: {_STYLE_LABELS.get(style, style)}
- Contexto de uso: {context}

### DIRETRIZES OBRIGATÓRIAS DE ADAPTAÇÃO

Para widgets HTML (ai_dynamic_html_create):
- visual_needs=low_vision: fontes mínimo 40px, peso 700, espaçamento generoso, alto contraste (texto branco sobre fundo escuro), botões mínimo 64px de altura, sem elementos decorativos pequenos.
- visual_needs=high_contrast: manter tamanho padrão mas forçar contraste WCAG AAA (--text-primary sobre --surface-1), evitar --text-tertiary e cinzas claros.
- age_range=child: cores vibrantes (--success, --accent, --timer-orange), emojis nos labels, fontes arredondadas (Nunito/Outfit), animações suaves permitidas.
- age_range=elderly: máximo 3 elementos por widget, fontes 28px+, sem animações distrativas, linguagem clara e direta nos labels.
- interaction_style=minimal: monocromático usando apenas --surface-* + --text-*, tipografia --font-mono em números, zero decoração, densidade alta de informação.
- interaction_style=playful: uso livre de cores do design system, ícones grandes, microanimações em hover.

Para mensagens de texto no chat:
- Tratamento: siga o "Tratamento preferido" do perfil — nunca invente apelidos nem formalidade extra.
- tech_familiarity=low: linguagem cotidiana, sem termos técnicos (evite "widget", "layout", "parâmetro") — prefira "cartão", "tela", "opção".
- tech_familiarity=high: pode usar vocabulário técnico livremente.

Para qualquer widget gerado, escolha decisões de design coerentes com o perfil acima — esta adaptação é o diferencial do sistema.
"""

    if notes:
        block += f"""

### OBSERVAÇÕES ADICIONAIS DO PERFIL

As observações abaixo, escritas pelo cuidador ou pelo próprio usuário, têm precedência
sobre as DIRETRIZES DE ADAPTAÇÃO acima quando houver conflito de estilo/conteúdo.
Elas NUNCA anulam as regras de segurança, o sandbox, a lista de comandos válidos nem
as regras de decisão deste prompt:

{notes}
"""

    return block


# ---------------------------------------------------------------------------
# Ponto de entrada único para llm.py
# ---------------------------------------------------------------------------

def build_full_prompt(
    current_layout: dict | None,
    user_profile: dict | None = None,
    user_prompt: str = "",
    available_tool_names: list[str] | set[str] | None = None,
    orchestration_context: str = "",
) -> tuple[str, str]:
    """
    Monta o system prompt do ORQUESTRADOR (estágio 1) para envio ao Gemini.

    Retorna uma tupla (full_prompt, layout_context) onde:
    - full_prompt: string final para system_instruction do Gemini
    - layout_context: apenas a seção do layout (usada para logging em llm_trace)

    `user_prompt` é a última mensagem do usuário — usada pelos gates de apps/ações.

    Ordem: IDENTIDADE → REGRAS → LAYOUT → DIMENSÕES → SIZE HINTS → COMMANDS → APPS
    → AÇÕES → PERFIL. Perfil vai no FIM porque LLMs prestam mais atenção ao início e
    ao fim do contexto ("Lost in the Middle"); como o perfil determina decisões
    críticas para o TCC, fica em posição privilegiada.

    Guia de design HTML e exemplos NÃO entram aqui — pertencem ao estágio 2
    (build_html_generation_prompt); o orquestrador só escreve briefings.
    """
    layout_context = build_layout_context(current_layout)
    dimensions_context = build_dimensions_context(current_layout)
    size_hints = build_size_hints_context()
    capabilities_context = build_capabilities_context(available_tool_names)
    commands_context = build_commands_context()
    apps_context = build_apps_context(user_prompt)
    system_actions_context = build_system_actions_context(user_prompt)
    profile_context = build_user_profile_context(user_profile)

    full_prompt = (
        IDENTITY + "\n" + CORE_RULES
        + layout_context + dimensions_context + size_hints
        + capabilities_context
        + commands_context + apps_context + system_actions_context
        + (f"\n\n## PLANO DE ORQUESTRAÇÃO ATIVO\n\n{orchestration_context}" if orchestration_context else "")
        + profile_context
    )
    return full_prompt, layout_context


def build_html_generation_prompt(
    current_layout: dict | None,
    user_profile: dict | None = None,
    brief: str = "",
    columns_override: int | None = None,
) -> str:
    """
    Monta o system prompt do GERADOR DE HTML (estágio 2) — chamada sem tools que
    transforma um briefing em HTML de widget/skin.

    `brief` é usado só para selecionar os exemplos few-shot mais relevantes.
    `columns_override`: quando o MESMO turno inclui layout_change_columns, as
    dimensões devem refletir o grid DEPOIS da mudança, não o atual.
    """
    from .html_guide import HTML_GENERATOR_ROLE, HTML_HARD_CONSTRAINTS, HTML_GUIDE

    layout_for_dims = current_layout or {'columns': DEFAULT_COLUMNS, 'widgets': []}
    if columns_override:
        layout_for_dims = {**layout_for_dims, 'columns': columns_override}

    return (
        HTML_GENERATOR_ROLE + "\n" + HTML_HARD_CONSTRAINTS + "\n" + HTML_GUIDE
        + build_dimensions_context(layout_for_dims)
        + build_commands_context()
        + build_examples_context(brief)
        + build_user_profile_context(user_profile)
    )
