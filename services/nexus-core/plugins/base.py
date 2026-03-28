import abc
from logger import setup_logger
from widget_models import PluginResult

class BasePlugin(abc.ABC):
    """
    Abstract Base Class for all Nexus Core Plugins.
    """
    def __init__(self):
        self.logger = setup_logger()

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
