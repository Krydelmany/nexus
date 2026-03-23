from dataclasses import dataclass
from typing import Any


@dataclass
class NexusContext:
  logger: Any
  plugins: dict
  current_layout: dict | None = None