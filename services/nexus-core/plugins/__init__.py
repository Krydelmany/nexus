import sys

from .timer import TimerPlugin
from .pomodoro import PomodoroPlugin
from .system_stats import SystemStatsPlugin
from .http_monitor import HttpMonitorPlugin
from .weather import WeatherPlugin
from .ai_dynamic import AiDynamicPlugin
from .controls import ControlsPlugin
from .reminder import ReminderPlugin
from .system_actions import SystemActionsPlugin
from .clock import ClockPlugin
from .stopwatch import StopwatchPlugin
from .battery import BatteryPlugin

AVAILABLE_PLUGINS = [
    TimerPlugin,
    PomodoroPlugin,
    SystemStatsPlugin,
    HttpMonitorPlugin,
    WeatherPlugin,
    AiDynamicPlugin,
    ControlsPlugin,
    ReminderPlugin,
    SystemActionsPlugin,  # webhook/set_profile/macro — cross-platform
    ClockPlugin,
    StopwatchPlugin,
    BatteryPlugin,
]


def _register_platform_plugins(registry: list | None = None) -> list:
    """
    Registra plugins dependentes de SO por capacidade real (import seguro):
      - media_control: SMTC/WinRT no Windows; MPRIS (playerctl/dbus-send) no Linux.
      - app.open: catálogo do SO (App Paths/Menu Iniciar no Windows; .desktop no Linux).
    Fora de win32/linux não registra (log de aviso) e nunca derruba o import.
    """
    out = AVAILABLE_PLUGINS if registry is None else registry
    if not (sys.platform == 'win32' or sys.platform.startswith('linux')):
        print(f"[AVISO] Plugins media_control/app indisponíveis em {sys.platform}")
        return out

    try:
        from .media_control import MediaControlPlugin
        out.append(MediaControlPlugin)
    except ImportError as e:
        print(f"[AVISO] Plugin media_control não carregado: {e}")

    try:
        from .system_actions import AppControlPlugin
        out.append(AppControlPlugin)
    except ImportError as e:
        print(f"[AVISO] Plugin system_actions (open_app) não carregado: {e}")

    return out


_register_platform_plugins()
