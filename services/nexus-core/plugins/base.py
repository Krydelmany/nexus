import abc
from logger import setup_logger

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
    async def execute(self, action: str, args: dict) -> dict:
        """
        Executes the requested action and returns the widget structure.
        :param action: The specific action within the namespace
        :param args: Dictionary of arguments for the action
        :return: A dictionary containing the UI widget configuration to be added to pending approvals
        """
        pass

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
