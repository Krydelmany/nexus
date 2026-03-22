from .timer import TimerPlugin
from .system_stats import SystemStatsPlugin
from .media_control import MediaControlPlugin
from .http_monitor import HttpMonitorPlugin
from .weather import WeatherPlugin
from .notification import NotificationPlugin

# Easy export of available plugins
AVAILABLE_PLUGINS = [
    TimerPlugin,
    SystemStatsPlugin,
    MediaControlPlugin,
    HttpMonitorPlugin,
    WeatherPlugin,
    NotificationPlugin,
]
