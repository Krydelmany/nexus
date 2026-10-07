"""
Nexus Core — ControlsPlugin

Cria DECKS de botões NATIVOS funcionais (widget `button_grid`, estilo Stream Deck) —
a forma CORRETA de montar painéis de atalhos/controles. Substitui os "decks" que a
IA pintava em HTML: bonitos, porém com botões ligados a `ns.action` (placeholder) ou
a comandos inventados, que o `button_press` descartava em silêncio.

Garantia central: cada botão referencia um `command` que EXISTE no
`command_registry`. Comando inexistente → deck rejeitado com a lista de comandos
válidos (a IA se corrige no próximo turno).
"""
import uuid

from .base import BasePlugin
from command_registry import list_commands, get_command, missing_required_args

# Ícone real do app (data URL PNG/SVG) vindo do AppDeckModal. Cap generoso: um
# ícone 64×64 fica em ~5KB; o limite existe para o layout.json não virar depósito
# de imagem gigante via quick_action.
_MAX_ICON_B64 = 300_000


def _valid_icon_b64(value) -> bool:
    return isinstance(value, str) and value.startswith('data:image/') and len(value) <= _MAX_ICON_B64


class ControlsPlugin(BasePlugin):

    @property
    def namespace(self) -> str:
        return 'controls'

    @property
    def widget_type(self) -> str | None:
        return 'button_grid'

    @property
    def is_singleton(self) -> bool:
        # Vários decks podem coexistir (mídia, sistema, atalhos…).
        return False

    def get_tool_schema(self) -> dict:
        return {
            "name": "controls_deck_create",
            "description": (
                "Cria um DECK de botões NATIVOS funcionais (estilo Stream Deck). Esta é a forma "
                "CORRETA de criar painéis de atalhos/controle. NÃO use ai_dynamic_html_create para "
                "botões de controle — botões em HTML não disparam ações reais. "
                "Cada botão referencia um 'command' que DEVE existir (ver a seção AVAILABLE COMMANDS "
                "no contexto do sistema). Comandos inventados fazem o deck inteiro ser rejeitado."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "label": {"type": "STRING", "description": "Título do deck (ex: 'Controle de Mídia')"},
                    "columns": {"type": "INTEGER", "description": "Colunas internas do deck: 2, 3 ou 4 (opcional — deriva da contagem)"},
                    "size": {
                        "type": "STRING",
                        "description": (
                            "Tamanho do widget no grid. 'large' (padrão, até ~4 botões), "
                            "'screen' (deck grande — use para 6+ botões). Também aceita 'tall'/'full'."
                        ),
                    },
                    "buttons": {
                        "type": "ARRAY",
                        "description": "Lista de botões. Cada um dispara um comando REAL ao ser tocado.",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "label":    {"type": "STRING", "description": "Texto do botão (ex: 'Play / Pausar')"},
                                "command":  {"type": "STRING", "description": "Comando real do registro (ex: 'media.play_pause'). DEVE existir."},
                                "args":     {"type": "OBJECT", "description": "Args do comando quando necessário (ex: {\"value\": 0} para mudo)"},
                                "icon":     {"type": "STRING", "description": "Emoji opcional (1 caractere)"},
                                "sublabel": {"type": "STRING", "description": "Descrição curta opcional (ex: 'SYSTEM MEDIA')"},
                                "accent":   {"type": "STRING", "description": "Cor de acento hex opcional (ex: '#22D3EE')"},
                            },
                            "required": ["label", "command"],
                        },
                    },
                },
                "required": ["label", "buttons"],
            },
        }

    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info(f"ControlsPlugin -> {action} | {len((args or {}).get('buttons') or [])} botões")

        if action not in ('deck_create', 'create'):
            return {'status': 'error', 'message': f"Ação desconhecida: '{action}'"}

        raw_buttons = args.get('buttons') or []
        if not raw_buttons:
            return {'status': 'error', 'message': 'Um deck precisa de pelo menos um botão.'}

        buttons: list[dict] = []
        invalid: list[str] = []
        instance_only: list[str] = []
        missing_args: list[str] = []
        for b in raw_buttons:
            command = (b.get('command') or '').strip()
            spec = get_command(command)
            if spec is None:
                invalid.append(command or '(vazio)')
                continue
            if spec.get('scope') == 'instance':
                # Comando preso a instância (ex: timer.toggle) precisa do widget_state do
                # widget-alvo — um deck genérico não tem alvo. Ele já funciona tocando no
                # próprio widget, então rejeitamos em vez de criar um botão que falha mudo.
                instance_only.append(command)
                continue
            missing = missing_required_args(command, b.get('args'))
            if missing:
                # Comando real (ex: app.open) mas sem o argumento que ele precisa pra
                # funcionar (ex: args.app) — passava batido antes: deck "criado com
                # sucesso" com um botão que não fazia nada ao ser tocado no device.
                label = b.get('label') or command
                missing_args.append(f"{command} (falta {', '.join(missing)} em '{label}')")
                continue
            payload: dict = {'command': command}
            if b.get('args'):
                payload['args'] = b['args']
            item: dict = {'label': b.get('label') or command, 'action': payload}
            if b.get('icon'):
                item['icon'] = b['icon']
            # Ícone real extraído do sistema (o desktop embute; a IA segue no emoji).
            # Inválido/grande demais é descartado em silêncio — o botão mantém o emoji.
            if _valid_icon_b64(b.get('icon_b64')):
                item['icon_b64'] = b['icon_b64']
            if b.get('sublabel'):
                item['sublabel'] = b['sublabel']
            if b.get('accent'):
                item['accent'] = b['accent']
            buttons.append(item)

        if invalid or instance_only or missing_args:
            global_cmds = ', '.join(sorted(c['command'] for c in list_commands('global')))
            parts = []
            if invalid:
                parts.append(f"inexistentes: {', '.join(invalid)}")
            if instance_only:
                parts.append(
                    f"de widget específico (controle pelo próprio widget, não por deck): {', '.join(instance_only)}"
                )
            if missing_args:
                parts.append(f"sem argumento obrigatório: {'; '.join(missing_args)}")
            return {
                'status': 'error',
                'message': (
                    f"Deck não criado — comandos {'; '.join(parts)}. "
                    f"Para um deck use comandos globais: {global_cmds or '(nenhum disponível)'}."
                ),
            }

        size = args.get('size') if args.get('size') in ('large', 'screen', 'tall', 'full') else 'large'
        widget: dict = {
            'type': 'button_grid',
            'id': f"deck_{uuid.uuid4().hex[:8]}",
            'label': args.get('label', 'Deck'),
            'size': size,
            'buttons': buttons,
        }
        if args.get('columns') in (2, 3, 4):
            widget['columns'] = args['columns']

        self.logger.info(
            f"Widget criado id={widget['id']} label={widget['label']!r} "
            f"buttons={len(buttons)} size={size}"
        )
        return {'status': 'success', 'widget': widget}
