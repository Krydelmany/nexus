"""
Allowlist do agente: só estes comandos/ticks chegam aos plugins locais do PC.

Nada aqui executa shell ou caminho vindo do Core. ``app.open`` resolve o nome no
catálogo do próprio PC (app_discovery), como o plugin sempre fez.
"""
from __future__ import annotations

import asyncio
import base64
import platform
import socket

from agent_link import ELIDED_FIELDS, PROTOCOL_VERSION

from . import AGENT_VERSION

ALLOWED_COMMANDS: dict[str, frozenset[str]] = {
    'media': frozenset({'create', 'play_pause', 'next', 'previous', 'set_volume', 'seek'}),
    'app': frozenset({'open'}),
    'system_stats': frozenset({'get'}),
}
TICK_WIDGET_TYPES: dict[str, str] = {
    'media': 'media_player',
    'system_stats': 'system_monitor',
}
MAX_ICON_BYTES = 512 * 1024


def _error(message: str) -> dict:
    return {'status': 'error', 'message': message}


class Dispatcher:
    def __init__(self, plugins: dict, catalog=None, icon_lookup=None):
        self.plugins = {ns: p for ns, p in plugins.items() if ns in ALLOWED_COMMANDS}
        self._catalog = catalog
        self._icon_lookup = icon_lookup
        self._elided: dict[str, dict] = {}

    def hello(self) -> dict:
        apps = []
        if 'app' in self.plugins and self._catalog:
            apps = [{'slug': slug, 'name': app['name']} for slug, app in self._catalog()]
        return {
            'v': PROTOCOL_VERSION,
            'agent': AGENT_VERSION,
            'hostname': socket.gethostname(),
            'platform': platform.system(),
            'namespaces': sorted(self.plugins),
            'apps': apps,
        }

    def reset(self) -> None:
        """Nova conexão: o Core pode ter perdido a capa, então ela volta a ser enviada."""
        self._elided.clear()

    async def command(self, data) -> dict:
        if not isinstance(data, dict) or data.get('v') != PROTOCOL_VERSION:
            return _error('protocolo não suportado')
        ns, action, args = data.get('namespace'), data.get('action'), data.get('args')
        if ns not in self.plugins or action not in ALLOWED_COMMANDS.get(ns, ()):
            return _error(f'ação não permitida no agente: {ns}.{action}')
        if args is None:
            args = {}
        if not isinstance(args, dict):
            return _error('args inválidos')
        try:
            result = await self.plugins[ns].execute(action, args)
        except Exception as exc:  # falha do plugin não derruba o agente
            return _error(f'{ns}.{action} falhou no PC: {exc}')
        return result if isinstance(result, dict) else _error('resposta inválida do plugin')

    async def tick(self, data) -> dict | None:
        if not isinstance(data, dict) or data.get('v') != PROTOCOL_VERSION:
            return None
        ns, widget = data.get('namespace'), data.get('widget')
        plugin = self.plugins.get(ns)
        if plugin is None or not isinstance(widget, dict):
            return None
        if widget.get('type') != TICK_WIDGET_TYPES.get(ns) or not isinstance(widget.get('id'), str):
            return None
        cache = self._elided.setdefault(widget['id'], {})
        try:
            result = await plugin.on_tick({**widget, **cache})
        except Exception:
            return None
        if not isinstance(result, dict):
            return None
        result = dict(result)
        unchanged = []
        for field in ELIDED_FIELDS:
            if field not in result:
                continue
            if field in cache and result[field] == cache[field]:
                del result[field]
                unchanged.append(field)
            else:
                cache[field] = result[field]
        if unchanged:
            result['_unchanged'] = unchanged
        return result

    async def icon(self, data) -> dict | None:
        if not isinstance(data, dict) or 'app' not in self.plugins or self._icon_lookup is None:
            return None
        slug = data.get('slug')
        if not isinstance(slug, str) or not slug:
            return None
        resolved = await asyncio.to_thread(self._icon_lookup, slug)
        if not resolved:
            return None
        path, media_type = resolved
        content = await asyncio.to_thread(path.read_bytes)
        if len(content) > MAX_ICON_BYTES:
            return None
        return {'media_type': media_type, 'b64': base64.b64encode(content).decode('ascii')}
