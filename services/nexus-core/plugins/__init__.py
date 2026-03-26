import sys

from .timer import TimerPlugin
from .system_stats import SystemStatsPlugin
from .http_monitor import HttpMonitorPlugin
from .weather import WeatherPlugin

# Media control só funciona no Windows (usa WinRT/SMTC)
AVAILABLE_PLUGINS = [
    TimerPlugin,
    SystemStatsPlugin,
    HttpMonitorPlugin,
    WeatherPlugin,
]

if sys.platform == 'win32':
    try:
        from .media_control import MediaControlPlugin
        AVAILABLE_PLUGINS.append(MediaControlPlugin)
    except ImportError as e:
        print(f"[AVISO] Plugin media_control não carregado: {e}")
