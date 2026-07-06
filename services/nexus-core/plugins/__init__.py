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

# Media control só funciona no Windows (usa WinRT/SMTC)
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
]

if sys.platform == 'win32':
    try:
        from .media_control import MediaControlPlugin
        AVAILABLE_PLUGINS.append(MediaControlPlugin)
    except ImportError as e:
        print(f"[AVISO] Plugin media_control não carregado: {e}")

    # open_app (Tier 2): abre apps do desktop via catálogo descoberto. Windows-only
    # (App Paths/Menu Iniciar + os.startfile).
    try:
        from .system_actions import AppControlPlugin
        AVAILABLE_PLUGINS.append(AppControlPlugin)
    except ImportError as e:
        print(f"[AVISO] Plugin system_actions (open_app) não carregado: {e}")
