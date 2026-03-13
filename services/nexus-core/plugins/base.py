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
