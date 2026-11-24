"""
Nexus Core — ligação com o Nexus Agent do PC (issue #31).

O Core roda no Raspberry Pi; mídia, programas e CPU/RAM do PC ficam num agente
determinístico no Windows que liga para cá pelo namespace Socket.IO ``/agent``.
Os plugins ``media``, ``app`` e ``system_stats`` são embrulhados por
``AgentProxyPlugin``: com o agente conectado, ``execute``/``on_tick`` vão para o PC;
sem agente desde o boot, o plugin local continua valendo (Core sozinho no PC ou
num Linux de mesa não muda). Desenho: docs/superpowers/specs/2026-10-21-nexus-agent-design.md
"""
from __future__ import annotations

import asyncio
import hmac
import os

import app_discovery
import nexus_auth
from logger import setup_logger
from metrics import log_event

logger = setup_logger('agent_link')

NAMESPACE = '/agent'
PROTOCOL_VERSION = 1
PROXIED_NAMESPACES = ('media', 'app', 'system_stats')
# Campos grandes que só viajam quando mudam (a capa da mídia chega a ~200 KB).
ELIDED_FIELDS = ('thumbnail_b64',)
COMMAND_TIMEOUT_S = 4.0
TICK_TIMEOUT_S = 2.5
OFFLINE_MESSAGE = 'PC desconectado: ligue o Nexus Agent no computador.'
OFFLINE_MEDIA_TITLE = 'PC desconectado'


def agent_token() -> str:
    return (os.getenv('NEXUS_AGENT_TOKEN') or os.getenv('NEXUS_API_TOKEN') or '').strip()


def agent_token_ok(provided) -> bool:
    expected = agent_token()
    if expected:
        if not isinstance(provided, str):
            return False
        try:
            return hmac.compare_digest(
                provided.encode('utf-8'),
                expected.encode('utf-8'),
            )
        except UnicodeEncodeError:
            return False
    # Fail-closed: quando a autenticação do Core está ativa (ex.: apenas
    # NEXUS_OPERATOR_TOKENS), o agente do PC nunca pode conectar sem
    # NEXUS_AGENT_TOKEN (ou NEXUS_API_TOKEN) configurado.
    if nexus_auth.is_auth_enforced():
        return False
    return True


class AgentHub:
    """Estado do agente conectado e RPC Pi → PC."""

    def __init__(self, sio=None):
        self.sio = sio
        self.sid: str | None = None
        self.info: dict = {}
        self.seen = False

    @property
    def connected(self) -> bool:
        return self.sid is not None

    def serves(self, namespace: str) -> bool:
        return self.connected and namespace in (self.info.get('namespaces') or ())

    def attach(self, sid: str, hello: dict) -> None:
        self.sid = sid
        self.info = {
            'agent': str(hello.get('agent') or ''),
            'hostname': str(hello.get('hostname') or ''),
            'platform': str(hello.get('platform') or ''),
            'namespaces': [ns for ns in (hello.get('namespaces') or []) if ns in PROXIED_NAMESPACES],
        }
        self.seen = True
        apps = hello.get('apps')
        if isinstance(apps, list) and 'app' in self.info['namespaces']:
            app_discovery.set_remote_catalog(_sanitize_catalog(apps))

    def detach(self, sid: str) -> bool:
        if sid != self.sid:
            return False
        self.sid = None
        return True

    async def _call(self, event: str, payload: dict, timeout: float):
        if not self.connected or self.sio is None:
            return None
        return await self.sio.call(
            event, {'v': PROTOCOL_VERSION, **payload},
            to=self.sid, namespace=NAMESPACE, timeout=timeout,
        )

    async def command(self, namespace: str, action: str, args: dict) -> dict:
        try:
            result = await self._call('command', {'namespace': namespace, 'action': action, 'args': args or {}},
                                      COMMAND_TIMEOUT_S)
        except Exception as exc:  # timeout/desconexão no meio da chamada
            logger.warning('Agente: %s.%s falhou: %s', namespace, action, exc)
            log_event('remote_command_timeout', namespace=namespace, action=action)
            return {'status': 'error', 'message': 'O PC não respondeu a tempo.'}
        if not isinstance(result, dict):
            return {'status': 'error', 'message': OFFLINE_MESSAGE}
        ok = result.get('status') != 'error'
        log_event('remote_command_completed' if ok else 'remote_command_rejected',
                  namespace=namespace, action=action)
        return result

    async def tick(self, namespace: str, widget: dict) -> dict | None:
        sent = {k: v for k, v in widget.items() if k not in ELIDED_FIELDS}
        try:
            result = await self._call('tick', {'namespace': namespace, 'widget': sent}, TICK_TIMEOUT_S)
        except Exception as exc:
            logger.debug('Agente: tick %s falhou: %s', namespace, exc)
            return None
        if not isinstance(result, dict) or result.get('id') != widget.get('id'):
            return None
        return merge_elided(widget, result)

    async def icon(self, slug: str) -> dict | None:
        try:
            result = await self._call('icon', {'slug': slug}, COMMAND_TIMEOUT_S)
        except Exception:
            return None
        if isinstance(result, dict) and isinstance(result.get('b64'), str):
            return result
        return None


def merge_elided(current: dict, result: dict) -> dict:
    """Aplica a resposta do agente mantendo os campos que ele marcou como inalterados."""
    unchanged = set(result.get('_unchanged') or ())
    merged = {k: v for k, v in result.items() if k != '_unchanged'}
    for field in ELIDED_FIELDS:
        if field in unchanged and field in current:
            merged[field] = current[field]
    return merged


def _sanitize_catalog(apps: list) -> dict:
    """Do PC só vem nome + slug; o Pi nunca recebe nem usa caminhos de executáveis."""
    catalog: dict = {}
    for item in apps:
        if not isinstance(item, dict):
            continue
        slug, name = item.get('slug'), item.get('name')
        if isinstance(slug, str) and isinstance(name, str) and slug and name:
            catalog[slug[:80]] = {'name': name[:80]}
    return catalog


class AgentProxyPlugin:
    """Embrulha um plugin local e desvia execução/tick para o agente quando ele serve o namespace."""

    def __init__(self, local, hub: AgentHub):
        self._local = local
        self._hub = hub

    def __getattr__(self, name):
        return getattr(self._local, name)

    @property
    def namespace(self) -> str:
        return self._local.namespace

    @property
    def widget_type(self):
        return self._local.widget_type

    @property
    def is_singleton(self) -> bool:
        return self._local.is_singleton

    def _offline(self) -> bool:
        return self._hub.seen and not self._hub.serves(self.namespace) and self.namespace != 'system_stats'

    async def execute(self, action: str, args: dict) -> dict:
        if self._hub.serves(self.namespace):
            return await self._hub.command(self.namespace, action, args)
        if self._offline():
            if self.namespace == 'media' and action == 'create':
                result = await self._local.execute(action, args)
                if isinstance(result.get('widget'), dict):
                    result['widget'].update(_offline_media_fields())
                return result
            return {'status': 'error', 'message': OFFLINE_MESSAGE}
        return await self._local.execute(action, args)

    async def on_tick(self, widget: dict) -> dict:
        if self._hub.serves(self.namespace):
            updated = await self._hub.tick(self.namespace, widget)
            return updated if updated is not None else widget
        if self._offline():
            if self.namespace == 'media':
                return {**widget, **_offline_media_fields()}
            return widget
        return await self._local.on_tick(widget)


def _offline_media_fields() -> dict:
    return {'title': OFFLINE_MEDIA_TITLE, 'artist': '', 'album': '', 'playing': False,
            'position_s': 0, 'duration_s': 0, 'thumbnail_b64': None}


def wrap_plugins(plugins: dict, hub: AgentHub) -> None:
    for ns in PROXIED_NAMESPACES:
        if ns in plugins:
            plugins[ns] = AgentProxyPlugin(plugins[ns], hub)


def register_agent_namespace(sio, hub: AgentHub) -> None:
    hub.sio = sio

    @sio.on('connect', namespace=NAMESPACE)
    async def agent_connect(sid, environ, auth=None):
        try:
            token = nexus_auth.extract_auth_token(auth)
            if not agent_token_ok(token):
                logger.warning('Agente recusado: token inválido/ausente (sid=%s)', sid)
                return False
        except Exception as exc:
            logger.warning(
                'Agente recusado por erro na validação de auth (sid=%s): %s',
                sid,
                type(exc).__name__,
            )
            return False
        logger.info('Agente conectando (sid=%s)', sid)
        return True

    @sio.on('hello', namespace=NAMESPACE)
    async def agent_hello(sid, data):
        if not isinstance(data, dict) or data.get('v') != PROTOCOL_VERSION:
            return {'ok': False, 'error': f'protocolo não suportado (esperado v{PROTOCOL_VERSION})'}
        previous = hub.sid
        hub.attach(sid, data)
        if previous and previous != sid:
            asyncio.create_task(sio.disconnect(previous, namespace=NAMESPACE))
        logger.info('Agente ligado: %s (%s) serve %s', hub.info['hostname'], hub.info['platform'],
                    hub.info['namespaces'])
        log_event('agent_connected', hostname=hub.info['hostname'], namespaces=hub.info['namespaces'])
        return {'ok': True}

    @sio.on('disconnect', namespace=NAMESPACE)
    async def agent_disconnect(sid, *args):
        if hub.detach(sid):
            logger.info('Agente desconectado (sid=%s)', sid)
            log_event('agent_disconnected')
