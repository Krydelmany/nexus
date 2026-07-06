"""
Nexus Core — Command Registry

Fonte ÚNICA de "o que um botão pode disparar". Resolve a causa-raiz dos botões
fake: antes, a IA inventava comandos (`ns.action`, `git.sync`) que o `button_press`
descartava em silêncio. Agora cada plugin DECLARA seus comandos chamáveis via
`get_actions()`, e este módulo os agrega num registro consultável por:

  - o prompt (`build_commands_context`) → a IA só usa comandos que existem;
  - o plugin de deck (`controls`) e a validação de fronteira → rejeita comando inexistente;
  - a validação do HTML do ai_dynamic → sinaliza/corrige comandos mortos.

IMPORTANTE: comandos de CONTROLE (play_pause, toggle, set_volume…) são diferentes
das tools de CRIAÇÃO (timer_create, media_create…). Aqui catalogamos só os de
controle — os que um botão/deck dispara via Socket.IO `button_press`.

`scope`:
  - 'global'   → chamável por qualquer botão sem alvo (ex: media.play_pause controla o SMTC).
  - 'instance' → precisa de um widget-alvo (ex: timer.toggle opera sobre {widget_state});
                 não deck-ável diretamente sem referenciar o widget.
"""
from __future__ import annotations

import re
from typing import Literal, TypedDict

ActionScope = Literal['global', 'instance']

# Captura comandos referenciados em postMessage({command:'namespace.action'}) no HTML.
_HTML_CMD_RE = re.compile(
    r"""command\s*[:=]\s*['"]([a-zA-Z_][\w]*\.[a-zA-Z_][\w]*)['"]"""
)


class ActionSpec(TypedDict, total=False):
    """Formato declarado por cada plugin em get_actions() (action relativa ao namespace)."""
    action: str          # obrigatório — nome da ação (ex: 'play_pause')
    label: str           # obrigatório — rótulo legível (ex: 'Play / Pausar')
    scope: ActionScope   # obrigatório — 'global' | 'instance'
    args_schema: dict    # opcional — descrição informativa dos args esperados


class RegisteredCommand(TypedDict, total=False):
    command: str         # 'media.play_pause' (namespace.action)
    namespace: str
    action: str
    label: str
    scope: ActionScope
    args_schema: dict


_REGISTRY: dict[str, RegisteredCommand] = {}


def build_command_registry(plugins: dict) -> dict[str, RegisteredCommand]:
    """
    (Re)constrói o registro a partir dos plugins carregados. Espelha o padrão de
    layout_ops.register_plugins() — chamado uma vez no startup (main.py).

    Plugins sem get_actions() (ou que retornam []) simplesmente não contribuem.
    """
    _REGISTRY.clear()
    for namespace, plugin in plugins.items():
        get_actions = getattr(plugin, 'get_actions', None)
        if not callable(get_actions):
            continue
        try:
            specs = get_actions() or []
        except Exception:
            specs = []
        for spec in specs:
            action = spec.get('action')
            if not action:
                continue
            command = f"{namespace}.{action}"
            _REGISTRY[command] = {
                'command': command,
                'namespace': namespace,
                'action': action,
                'label': spec.get('label', command),
                'scope': spec.get('scope', 'global'),
                'args_schema': spec.get('args_schema', {}),
            }
    return _REGISTRY


def is_registered(command: str | None) -> bool:
    """True se o comando 'namespace.action' existe no registro."""
    return bool(command) and command in _REGISTRY


def get_command(command: str) -> RegisteredCommand | None:
    return _REGISTRY.get(command)


def list_commands(scope: ActionScope | None = None) -> list[RegisteredCommand]:
    """Lista comandos registrados, opcionalmente filtrando por escopo."""
    cmds = list(_REGISTRY.values())
    if scope is not None:
        cmds = [c for c in cmds if c.get('scope') == scope]
    return cmds


def get_registry() -> dict[str, RegisteredCommand]:
    """Cópia rasa do registro inteiro (consumo read-only)."""
    return dict(_REGISTRY)


def find_invalid_commands(widget: dict) -> list[str]:
    """
    Retorna os comandos referenciados por um widget que NÃO existem no registro —
    OU que não têm `action.command` nenhum. Validação de fronteira (defesa em
    profundidade) usada no chat_service antes de adicionar/atualizar o widget no layout.

    Cobre:
      - button/slider → campo `action.command`
      - button_grid   → cada `buttons[].action.command`
    Ignora media_player (`actions` internas, sempre corretas) e widgets sem ação.

    Um botão SEM `action` (ou com `action` não-dict) conta como inválido — não só
    comando inventado. Bug real que motivou isto: `layout_update_widget` (JSON Patch)
    conseguia inserir botões com `command`/`args` soltos (sem o wrapper `action` que
    `ControlsPlugin.execute()` monta na criação), e como a checagem antiga só olhava
    PARA DENTRO de um `action` já existente, esses botões passavam como "válidos" por
    omissão — o device então tentava apertar um botão sem `action`, `onAction(undefined)`
    mandava um payload vazio pro servidor, e o `button_press` crashava.
    """
    bad: list[str] = []

    def _check(cmd) -> None:
        if isinstance(cmd, str) and cmd and is_registered(cmd):
            return
        bad.append(cmd if isinstance(cmd, str) and cmd else '(sem action.command)')

    if 'action' in widget:
        action = widget.get('action')
        _check(action.get('command') if isinstance(action, dict) else None)

    for b in widget.get('buttons') or []:
        if not isinstance(b, dict):
            bad.append('(botão malformado)')
            continue
        action = b.get('action')
        _check(action.get('command') if isinstance(action, dict) else None)

    return bad


def find_invalid_html_commands(html: str) -> list[str]:
    """
    Extrai os comandos referenciados em postMessage({command:'x.y'}) dentro de um HTML
    gerado pela IA e retorna os que NÃO existem no registro (botões mortos). Inclui o
    placeholder 'ns.action' naturalmente (não está registrado). Dedup preservando ordem.

    Usado pela validação híbrida do ai_dynamic: sinaliza ao usuário que o widget tem
    botões que não fazem nada, em vez de deixar a falha muda.
    """
    if not html:
        return []
    bad: list[str] = []
    for cmd in _HTML_CMD_RE.findall(html):
        if not is_registered(cmd) and cmd not in bad:
            bad.append(cmd)
    return bad
