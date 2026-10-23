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

WidgetType = Literal['button', 'button_grid', 'slider', 'text', 'timer', 'stat', 'media_player', 'html', 'system_monitor', 'pomodoro', 'reminder', 'weather', 'clock', 'stopwatch', 'battery', 'action_panel']
WidgetSize = Literal['small', 'medium', 'wide', 'full', 'tall', 'large', 'big', 'banner', 'column', 'portrait', 'hero', 'screen']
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
    _source_plugin: str
    # CSS custom properties sobrepostas ao wrapper do widget
    # Ex: {"--accent": "#a855f7"} muda cor de destaque só neste widget
    _style: dict[str, str]


# ---------------------------------------------------------------------------
# Tipos concretos de widget (espelham as interfaces TypeScript)
# ---------------------------------------------------------------------------

class ButtonWidget(BaseWidget, total=False):
    icon: str
    action: ActionPayload   # obrigatório para button


class ButtonItem(TypedDict, total=False):
    label: str              # obrigatório
    icon: str
    sublabel: str
    action: ActionPayload   # obrigatório — command DEVE existir no command_registry
    accent: str


class ButtonGridWidget(BaseWidget, total=False):
    buttons: list[ButtonItem]  # obrigatório — deck estilo Stream Deck (botões nativos)
    columns: int               # colunas internas do deck (2|3|4); ausente = deriva da contagem


class SliderWidget(BaseWidget, total=False):
    min: float              # obrigatório
    max: float              # obrigatório
    value: float            # obrigatório
    action: ActionPayload   # obrigatório


class TextWidget(BaseWidget, total=False):
    content: str            # obrigatório


class TimerWidget(BaseWidget, total=False):
    mode: Literal['countdown', 'alarm']  # obrigatório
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
    _state: dict                # estado interativo persistido do iframe sandboxed
    _dynamic_html: str
    _dynamic_description: str
    _html_variants: dict[WidgetSize, str]
    _html_variant_active: WidgetSize


class PomodoroWidget(BaseWidget, total=False):
    phase: Literal['focus', 'short_break', 'long_break']  # obrigatório
    remaining: int          # obrigatório — segundos restantes na fase atual
    running: bool           # obrigatório
    sessions_completed: int # obrigatório — sessões de foco concluídas no ciclo
    total_sessions: int     # obrigatório — sessões antes da pausa longa
    work_duration: int      # obrigatório
    short_break_duration: int  # obrigatório
    long_break_duration: int   # obrigatório
    auto_advance: bool      # obrigatório — avança fase automaticamente


class SystemMonitorWidget(BaseWidget, total=False):
    cpu_percent: float        # obrigatório
    ram_used_mb: int          # obrigatório
    ram_total_mb: int         # obrigatório
    # Opcionais — presentes quando detailed=true
    net_sent_mb: int
    net_recv_mb: int
    disk_used_gb: float
    disk_total_gb: float
    # Controla quais seções são exibidas. Ausente/vazio = mostra tudo.
    display_fields: list[str]
    # HTML de tema visual alternativo (igual ao media_player)
    _skin_html: str


class ReminderWidget(BaseWidget, total=False):
    title: str          # obrigatório — o que lembrar
    time: str           # obrigatório — HH:MM (24h)
    done: bool          # obrigatório — feito hoje
    due: bool           # obrigatório — chegou a hora e não foi feito
    _last_reset: str    # YYYY-MM-DD do último reset diário


class WeatherForecastDay(TypedDict, total=False):
    label: str   # obrigatório — dia da semana abreviado em PT-BR (SEG/TER/QUA/...)
    temp: int    # obrigatório — temperatura máxima do dia


class WeatherWidget(BaseWidget, total=False):
    city: str                          # obrigatório
    value: str                         # obrigatório — temperatura atual (string, mesmo padrão do StatWidget)
    unit: str                          # obrigatório — '°C'
    condition: str                     # obrigatório — 'clear'|'clouds'|'fog'|'rain'|'snow'|'storm'
    is_day: bool                       # obrigatório — dia/noite real do local (current_weather.is_day)
    temp_trend: Literal['up', 'down', 'same']  # obrigatório — comparado ao máximo de ontem
    forecast: list[WeatherForecastDay] # próximos 3 dias
    last_updated: str | None
    interval: int                      # obrigatório — segundos entre atualizações


class ClockWidget(BaseWidget, total=False):
    timezone: str | None      # IANA; None = timezone local do device
    use_24h: bool             # obrigatório
    show_seconds: bool        # obrigatório
    show_date: bool           # obrigatório


class StopwatchLap(TypedDict, total=False):
    index: int       # obrigatório — 1-based
    total_cs: int    # obrigatório — tempo acumulado no momento da volta


class StopwatchWidget(BaseWidget, total=False):
    running: bool               # obrigatório
    elapsed_cs: int             # obrigatório — centésimos de segundo
    laps: list[StopwatchLap]    # voltas (mais recentes por último)


class BatteryWidget(BaseWidget, total=False):
    present: bool           # obrigatório — False = host sem bateria
    percent: float          # obrigatório
    plugged: bool           # obrigatório — carregando/na tomada
    time_left_min: int | None


# Union — qualquer widget válido
Widget = ButtonWidget | ButtonGridWidget | SliderWidget | TextWidget | TimerWidget | StatWidget | MediaPlayerWidget | HtmlWidget | SystemMonitorWidget | PomodoroWidget | ReminderWidget | WeatherWidget | ClockWidget | StopwatchWidget | BatteryWidget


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
