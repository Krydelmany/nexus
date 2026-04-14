import sys

from .timer import TimerPlugin
from .pomodoro import PomodoroPlugin
from .system_stats import SystemStatsPlugin
from .http_monitor import HttpMonitorPlugin
from .weather import WeatherPlugin
from .ai_dynamic import AiDynamicPlugin

# Media control só funciona no Windows (usa WinRT/SMTC)
AVAILABLE_PLUGINS = [
    TimerPlugin,
    PomodoroPlugin,
    SystemStatsPlugin,
    HttpMonitorPlugin,
    WeatherPlugin,
    AiDynamicPlugin,
]

if sys.platform == 'win32':
    try:
        from .media_control import MediaControlPlugin
        AVAILABLE_PLUGINS.append(MediaControlPlugin)
    except ImportError as e:
        print(f"[AVISO] Plugin media_control não carregado: {e}")
