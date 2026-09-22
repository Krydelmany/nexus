"""
Nexus Core — Ações de sistema (Tier 2: capacidades reais curadas)

Dois plugins, mesmo modelo de segurança (whitelist local, o LLM/botão referencia
por NOME — nunca caminhos, URLs ou comandos crus):

AppControlPlugin (namespace 'app', Windows e Linux):
  Abre apps do desktop a partir de um CATÁLOGO descoberto (app_discovery): App Paths +
  atalhos do Menu Iniciar no Windows; arquivos .desktop no Linux. É o modelo Elgato —
  lista curada, não exec arbitrário:
    - O LLM só referencia apps que EXISTEM no catálogo (injetado como AVAILABLE APPS).
    - O launch usa SÓ entradas do catálogo, nunca string vinda do LLM.
    - Windows: os.startfile() abre .exe/.lnk via o shell (sem linha de comando).
    - Linux: subprocess.Popen com argv em lista, sem shell (Exec= do .desktop).
    - Toda execução vira evento de auditoria (app_open).

SystemActionsPlugin (namespace 'system', cross-platform):
  - webhook {name}      → dispara um webhook whitelisted de system_actions.json.
  - set_profile {profile} → troca o perfil ativo (resolve por id OU nome).
  - macro {name}        → executa uma sequência de comandos JÁ REGISTRADOS
                          (multi-action de Stream Deck), definida em system_actions.json.
  Precisa de ctx (perfis, plugins) e sio (broadcast) → attach_runtime(ctx, sio) é
  chamado pelo main.py no startup (convenção via hasattr, como on_tick).

Nenhum dos dois cria widget próprio: os botões são montados pelo deck nativo
(controls_deck_create). get_tool_schema() vazio; só get_actions() entra no registro.
"""
import asyncio

import requests

from metrics import log_event
from system_actions_store import get_webhooks, get_macros
from profile_events import broadcast_profile_state
from user_profile_store import set_active

from .base import BasePlugin
import app_discovery


class AppControlPlugin(BasePlugin):

    @property
    def namespace(self) -> str:
        return 'app'

    @property
    def widget_type(self) -> str | None:
        return None

    @property
    def is_singleton(self) -> bool:
        return False

    def get_tool_schema(self) -> dict:
        # Sem tool de criação — o botão é montado pelo deck (controls_deck_create).
        return {}

    def get_actions(self) -> list[dict]:
        return [{
            'action': 'open',
            'label': 'Abrir aplicativo',
            'scope': 'global',
            'args_schema': {'app': 'nome/alias do app (ver AVAILABLE APPS)'},
        }]

    async def execute(self, action: str, args: dict) -> dict:
        if action != 'open':
            return {'status': 'error', 'message': f"Ação desconhecida: '{action}'"}

        query = ((args or {}).get('app') or '').strip()
        app = app_discovery.resolve(query)

        if not app:
            log_event('app_open', app=query, success=False, reason='not_found')
            self.logger.warning(f"[APP] não encontrado no catálogo: {query!r}")
            return {'status': 'error', 'message': f"App '{query}' não encontrado no catálogo."}

        try:
            app_discovery.launch(app)
        except Exception as exc:
            log_event('app_open', app=app['name'], success=False, reason=str(exc)[:80])
            self.logger.warning(f"[APP] falha ao abrir {app['name']}: {exc}")
            return {'status': 'error', 'message': f"Falha ao abrir {app['name']}: {exc}"}

        log_event('app_open', app=app['name'], success=True)
        self.logger.info(f"[APP] abriu {app['name']} -> {app['target']}")
        return {'status': 'success', 'message': f"Abrindo {app['name']}"}


_WEBHOOK_TIMEOUT_S = 8
# Comandos proibidos dentro de macros: recursão (macro→macro) e nada de ai_dynamic.
_MACRO_BLOCKED = {'system.macro'}


class SystemActionsPlugin(BasePlugin):
    """Ações globais whitelisted: webhook, troca de perfil e macros (multi-action)."""

    def __init__(self):
        super().__init__()
        self._ctx = None
        self._sio = None

    def attach_runtime(self, ctx, sio) -> None:
        """Injetado pelo main.py no startup — dá acesso a perfis/plugins e broadcast."""
        self._ctx = ctx
        self._sio = sio

    @property
    def namespace(self) -> str:
        return 'system'

    def get_tool_schema(self) -> dict:
        # Sem tool de criação — os botões são montados pelo deck (controls_deck_create).
        return {}

    def get_actions(self) -> list[dict]:
        return [
            {
                'action': 'webhook',
                'label': 'Disparar webhook',
                'scope': 'global',
                'args_schema': {'name': 'nome do webhook (ver SYSTEM ACTIONS)'},
            },
            {
                'action': 'set_profile',
                'label': 'Trocar perfil ativo',
                'scope': 'global',
                'args_schema': {'profile': 'id ou nome do perfil (ex: maria-75, Ana)'},
            },
            {
                'action': 'macro',
                'label': 'Executar macro',
                'scope': 'global',
                'args_schema': {'name': 'nome da macro (ver SYSTEM ACTIONS)'},
            },
        ]

    async def execute(self, action: str, args: dict) -> dict:
        args = args or {}
        if action == 'webhook':
            return await self._run_webhook(args)
        if action == 'set_profile':
            return await self._set_profile(args)
        if action == 'macro':
            return await self._run_macro(args)
        return {'status': 'error', 'message': f"Ação desconhecida: '{action}'"}

    # ── webhook ────────────────────────────────────────────────

    async def _run_webhook(self, args: dict) -> dict:
        name = (args.get('name') or '').strip()
        hooks = get_webhooks()
        hook = hooks.get(name)
        if not hook:
            available = ', '.join(sorted(hooks)) or 'nenhum configurado'
            log_event('webhook_call', name=name, success=False, reason='not_found')
            return {'status': 'error', 'message': f"Webhook '{name}' não existe. Disponíveis: {available}."}

        method = str(hook.get('method', 'POST')).upper()
        try:
            response = await asyncio.to_thread(
                requests.request, method, hook['url'],
                json=hook.get('payload'), timeout=_WEBHOOK_TIMEOUT_S,
            )
            response.raise_for_status()
        except requests.exceptions.RequestException as exc:
            log_event('webhook_call', name=name, success=False, reason=str(exc)[:80])
            self.logger.warning(f"[SYSTEM] webhook {name} falhou: {exc}")
            return {'status': 'error', 'message': f"Webhook '{hook['label']}' falhou: {exc}"}

        log_event('webhook_call', name=name, success=True, status_code=response.status_code)
        self.logger.info(f"[SYSTEM] webhook {name} → HTTP {response.status_code}")
        return {'status': 'success', 'message': f"{hook['label']} ✓"}

    # ── set_profile ────────────────────────────────────────────

    def _resolve_profile(self, query: str) -> dict | None:
        """Resolve por id exato, nome exato, e por fim substring em id/nome."""
        profiles = (self._ctx.user_profile_state or {}).get('profiles', [])
        q = query.casefold().strip()
        if not q:
            return None
        for p in profiles:
            if p.get('id', '').casefold() == q:
                return p
        for p in profiles:
            if p.get('name', '').casefold() == q:
                return p
        for p in profiles:
            if q in p.get('id', '').casefold() or q in p.get('name', '').casefold():
                return p
        return None

    async def _set_profile(self, args: dict) -> dict:
        if not self._ctx or not self._sio:
            return {'status': 'error', 'message': 'Plugin system sem runtime anexado.'}

        query = (args.get('profile') or '').strip()
        profile = self._resolve_profile(query)
        if not profile:
            names = ', '.join(p.get('name', p.get('id', '?')) for p in
                              (self._ctx.user_profile_state or {}).get('profiles', []))
            return {'status': 'error', 'message': f"Perfil '{query}' não encontrado. Disponíveis: {names}."}

        async with self._ctx.user_profile_lock:
            if self._ctx.user_profile_state.get('active_profile_id') == profile['id']:
                return {'status': 'success', 'message': f"Perfil {profile['name']} já está ativo"}
            self._ctx.user_profile_state = set_active(self._ctx.user_profile_state, profile['id'])

        await broadcast_profile_state(self._sio, self._ctx)
        log_event('user_profile_switched', user_profile_id=profile['id'], name=profile['name'], source='deck')
        self.logger.info(f"[SYSTEM] perfil ativo → {profile['id']} (via botão)")
        return {'status': 'success', 'message': f"Perfil: {profile['name']} ✓"}

    # ── macro ──────────────────────────────────────────────────

    async def _run_macro(self, args: dict) -> dict:
        if not self._ctx:
            return {'status': 'error', 'message': 'Plugin system sem runtime anexado.'}

        name = (args.get('name') or '').strip()
        macros = get_macros()
        macro = macros.get(name)
        if not macro:
            available = ', '.join(sorted(macros)) or 'nenhuma configurada'
            log_event('macro_run', name=name, success=False, reason='not_found')
            return {'status': 'error', 'message': f"Macro '{name}' não existe. Disponíveis: {available}."}

        failures: list[str] = []
        for step in macro['steps']:
            command = step['command']
            if command in _MACRO_BLOCKED or '.' not in command:
                failures.append(f'{command} (bloqueado)')
                continue
            ns, act = command.split('.', 1)
            plugin = self._ctx.plugins.get(ns)
            if not plugin:
                failures.append(f'{command} (plugin ausente)')
                continue
            try:
                result = await plugin.execute(act, step.get('args') or {})
                if result and result.get('status') == 'error':
                    failures.append(f"{command} ({result.get('message', 'erro')})")
            except Exception as exc:  # passo não pode derrubar a macro inteira
                failures.append(f'{command} ({exc})')

        ok = not failures
        log_event('macro_run', name=name, success=ok,
                  steps=len(macro['steps']), failures=len(failures))
        if ok:
            self.logger.info(f"[SYSTEM] macro {name} ✓ ({len(macro['steps'])} passos)")
            return {'status': 'success', 'message': f"{macro['label']} ✓"}
        self.logger.warning(f"[SYSTEM] macro {name} com falhas: {failures}")
        return {'status': 'error', 'message': f"{macro['label']}: falhou em {', '.join(failures)}"}
