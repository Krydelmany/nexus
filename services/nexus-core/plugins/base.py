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
    async def execute(self, action: str, args: dict) -> dict:
        """
        Executes the requested action.
        :param action: The specific action within the namespace (e.g., 'echo' in 'system.echo')
        :param args: Dictionary of arguments for the action
        :return: A dictionary containing the result of the execution containing at least a 'status' key
        """
        pass
