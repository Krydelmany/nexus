"""
Nexus Core — Widget Models
Espelho Python do contrato TypeScript em packages/shared-types/src/index.ts.

Usa TypedDict para:
  - Documentar os campos obrigatórios e opcionais de cada tipo de widget
  - Habilitar verificação estática (mypy/pyright) sem custo em runtime
  - Servir de referência para os plugins ao construir widgets

Não adiciona dependências externas — TypedDict é stdlib (Python 3.8+).

IMPORTANTE: ao alterar shared-types/src/index.ts, reflita as mudanças aqui.
"""

from typing import Literal, NotRequired, TypedDict

# ---------------------------------------------------------------------------
# Aliases de tipo
# ---------------------------------------------------------------------------

WidgetType = Literal['button', 'slider', 'text', 'timer', 'stat', 'media_player', 'html']
WidgetSize = Literal['small', 'medium', 'tall', 'large', 'full', 'screen']
Columns = Literal[2, 3, 4]

# ---------------------------------------------------------------------------
# Tipos auxiliares
# ---------------------------------------------------------------------------

class ActionPayload(TypedDict, total=False):
    command: str   # obrigatório
    args: dict     # opcional


# ---------------------------------------------------------------------------
# Tipo base de widget (campos comuns a todos os widgets)
# ---------------------------------------------------------------------------

class BaseWidget(TypedDict, total=False):
    # Campos obrigatórios — todo widget DEVE ter id e type
    id: str           # obrigatório
    type: WidgetType  # obrigatório
    # Campos opcionais comuns
    label: str
    gridColumn: int
    gridRow: int
    size: WidgetSize


# ---------------------------------------------------------------------------
# Tipos concretos de widget (espelham as interfaces TypeScript)
# ---------------------------------------------------------------------------

class ButtonWidget(BaseWidget, total=False):
    icon: str
    action: ActionPayload   # obrigatório para button


class SliderWidget(BaseWidget, total=False):
    min: float              # obrigatório
    max: float              # obrigatório
    value: float            # obrigatório
    action: ActionPayload   # obrigatório


class TextWidget(BaseWidget, total=False):
    content: str            # obrigatório


class TimerWidget(BaseWidget, total=False):
    mode: Literal['countdown', 'pomodoro', 'alarm']  # obrigatório
    duration: int    # obrigatório
    remaining: int   # obrigatório
    running: bool    # obrigatório


class StatWidget(BaseWidget, total=False):
    value: str       # obrigatório
    unit: str
    last_updated: str | None
    interval: int    # obrigatório


class MediaPlayerActionsDict(TypedDict, total=False):
    play_pause: ActionPayload
    next: ActionPayload
    previous: ActionPayload
    set_volume: ActionPayload
    seek: ActionPayload


class MediaPlayerWidget(BaseWidget, total=False):
    title: str       # obrigatório
    artist: str      # obrigatório
    album: str       # obrigatório
    playing: bool    # obrigatório
    position_s: int  # obrigatório
    duration_s: int  # obrigatório
    volume: int      # obrigatório
    thumbnail_b64: str | None
    actions: MediaPlayerActionsDict  # obrigatório


class HtmlWidget(BaseWidget, total=False):
    html: str                   # obrigatório — HTML gerado pelo LLM
    _config_schema: list        # schema de campos configuráveis
    _config: dict               # valores atuais (persistidos em layout.json)
    _dynamic_html: str
    _dynamic_description: str


# Union — qualquer widget válido
Widget = ButtonWidget | SliderWidget | TextWidget | TimerWidget | StatWidget | MediaPlayerWidget | HtmlWidget


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

class DeviceLayout(TypedDict, total=False):
    widgets: list[dict]   # obrigatório
    columns: Columns      # obrigatório
    rows: int
    theme: dict[str, str]


# ---------------------------------------------------------------------------
# Contrato de retorno dos plugins (base.py → execute())
# ---------------------------------------------------------------------------

class PluginResult(TypedDict, total=False):
    """
    Formato de retorno esperado de plugin.execute().

    Casos de uso:
      - Sucesso com widget único:  { 'widget': {...} }
      - Sucesso com múltiplos:     { 'widgets': [...] }
      - Atualização de widget:     { 'status': 'widget_update', 'widget': {...} }
      - Erro:                      { 'status': 'error', 'message': '...' }
    """
    status: Literal['success', 'error', 'widget_update']
    widget: dict
    widgets: list[dict]
    message: str


# ---------------------------------------------------------------------------
# Validação de fronteira
# ---------------------------------------------------------------------------

# Campos que todo widget deve ter antes de entrar no layout.
# Plugins que não retornarem esses campos causarão um ValueError imediato,
# em vez de um KeyError silencioso em algum ponto distante do código.
_REQUIRED_WIDGET_FIELDS: frozenset[str] = frozenset({'id', 'type'})


def validate_widget(widget: dict, origin: str = '') -> dict:
    """
    Verifica os campos obrigatórios de um widget na fronteira de entrada do sistema.

    Deve ser chamado logo após plugin.execute() retornar um widget, antes de
    adicioná-lo ao layout. Isso garante que erros de estrutura sejam detectados
    com contexto claro (qual plugin, qual ação) em vez de KeyError genérico.

    Args:
        widget: dict representando o widget a validar.
        origin: string descritiva da origem (ex: "media.create") para contexto no erro.

    Returns:
        O mesmo `widget` recebido, sem modificações.

    Raises:
        ValueError: se algum campo obrigatório estiver ausente.
    """
    missing = _REQUIRED_WIDGET_FIELDS - widget.keys()
    if missing:
        context = f" (origem: {origin})" if origin else ""
        raise ValueError(
            f"Widget inválido{context}: campos obrigatórios ausentes {sorted(missing)}. "
            f"Recebido: {widget}"
        )
    return widget
