# This file makes the plugins directory a python module package
from .system import SystemPlugin
from .ai_dynamic import AiDynamicPlugin
from .timer import TimerPlugin
from .system_stats import SystemStatsPlugin

# Easy export of available plugins
AVAILABLE_PLUGINS = [
    SystemPlugin,
    AiDynamicPlugin,
    TimerPlugin,
    SystemStatsPlugin
]
