import abc
from logger import setup_logger
from widget_models import PluginResult

class BasePlugin(abc.ABC):
    """
    Abstract Base Class for all Nexus Core Plugins.
    """
    def __init__(self):
        # Cada plugin loga sob "nexus.plugins.<módulo>", preservando a origem
        # mesmo com dezenas de plugins carregados no mesmo processo.
        plugin_name = (type(self).__module__ or "unknown").rsplit(".", 1)[-1]
        self.logger = setup_logger(f"plugins.{plugin_name}")

    @property
    @abc.abstractmethod
    def namespace(self) -> str:
        """
        The namespace this plugin handles (e.g., 'system', 'spotify', 'lights')
        """
        pass

    @abc.abstractmethod
    def get_tool_schema(self) -> dict:
        """
        Returns the JSON Schema of this tool in the format expected by the LLM (Function Calling).
        """
        pass

    @abc.abstractmethod
    async def execute(self, action: str, args: dict) -> PluginResult:
        """
        Executes the requested action and returns a PluginResult.

        Expected return formats:
          - New widget:     { 'widget': {...} }
          - Multiple:       { 'widgets': [...] }
          - Widget update:  { 'status': 'widget_update', 'widget': {...} }
          - Error:          { 'status': 'error', 'message': '...' }

        Every widget dict MUST contain at minimum 'id' and 'type'.
        """
        pass

    @property
    def widget_type(self) -> str | None:
        """
        Tipo de widget que este plugin gera como handler primário.
        Usado por register_plugins() para construir WIDGET_TYPE_TO_PLUGIN.

        Retorne None se o plugin usa _source_plugin para identificação
        (ex: WeatherPlugin) ou se não gera widgets com on_tick.
        """
        return None

    @property
    def is_singleton(self) -> bool:
        """
        True se apenas uma instância deste plugin pode existir no layout.
        Usado por register_plugins() para construir SINGLETON_NAMESPACES.
        """
        return False

    def get_widget_sizes(self) -> dict[str, str]:
        """
        Opcional. Declara os tamanhos suportados por este plugin e o que cada um exibe.
        Usado pelo LLM para escolher o tamanho certo no contexto.
        Formato: { 'small': 'descrição', 'medium': 'descrição', ... }

        Exemplo (media plugin):
            return {
                'small':  'Botão play/pause apenas',
                'medium': 'Player completo com barra de progresso (padrão)',
                'large':  'Player com capa do álbum e controles detalhados',
            }
        """
        return {}

    def get_actions(self) -> list[dict]:
        """
        Opcional. Declara os comandos CHAMÁVEIS por botões/decks (ações de controle,
        NÃO as tools de criação). Agregados em command_registry.build_command_registry()
        no startup e usados pela IA + validação para nunca inventar comandos.

        Cada item: { 'action': str, 'label': str, 'scope': 'global'|'instance', 'args_schema'?: dict }
          - scope='global'   → chamável por qualquer botão (ex: 'play_pause' controla o SMTC).
          - scope='instance' → opera sobre um widget-alvo (ex: 'toggle' usa {widget_state});
                               não deck-ável sem referenciar o widget.

        Exemplo (media plugin):
            return [
                {'action': 'play_pause', 'label': 'Play / Pausar', 'scope': 'global'},
                {'action': 'next',       'label': 'Próxima faixa', 'scope': 'global'},
            ]
        """
        return []

    def should_tick(self, widget: dict) -> bool:
        """
        Indica se ``on_tick`` precisa rodar para esta instância.

        O default preserva plugins legados que implementam ``on_tick``. Plugins
        cujo tipo pode ser estático (como HTML gerado) devem sobrescrever este
        método para não acordar o runtime sem necessidade.
        """
        return True

    def should_persist_tick(self, widget: dict) -> bool:
        """
        Indica se mudanças visíveis produzidas por ``on_tick`` são duráveis.

        Telemetria ao vivo (CPU, mídia) deve sobrescrever com ``False``: ela ainda
        é transmitida imediatamente, mas não precisa desgastar o disco do device.
        """
        return True
