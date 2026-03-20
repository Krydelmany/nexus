from .system import SystemPlugin
from .timer import TimerPlugin
from .system_stats import SystemStatsPlugin
from .media_control import MediaControlPlugin
from .http_monitor import HttpMonitorPlugin
from .weather import WeatherPlugin

# Easy export of available plugins
AVAILABLE_PLUGINS = [
    SystemPlugin,
    TimerPlugin,
    SystemStatsPlugin,
    MediaControlPlugin,
    HttpMonitorPlugin,
    WeatherPlugin,
]
