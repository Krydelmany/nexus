import asyncio
import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from plugins.base import BasePlugin


@dataclass
class NexusContext:
    logger: logging.Logger
    plugins: dict[str, "BasePlugin"]
    current_layout: dict | None = None
    singleton_namespaces: set[str] = field(default_factory=set)
    widget_type_to_plugin: dict[str, str] = field(default_factory=dict)
    # Lock para serializar leituras e escritas de current_layout entre tick_loop,
    # update_config e chat_service. Evita corrupção quando o layout muda durante on_tick.
    layout_lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    # Perfil de usuário ativo — injetado no system prompt do Gemini para gerar widgets
    # adaptados (faixa etária, necessidades visuais, familiaridade técnica).
    # Estado completo (lista de perfis + active_profile_id) carregado via user_profile_store.
    user_profile_state: dict | None = None
    user_profile_lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    # Planos conversacionais que aguardam uma confirmação curta (ex.: liberar a
    # grade para um widget fullscreen). O cliente recebe apenas um id opaco; os
    # detalhes e IDs de widgets permanecem no backend para não confiar em payload
    # editável vindo do navegador.
    pending_chat_intents: dict[str, dict] = field(default_factory=dict)
    pending_chat_intent_lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    # Propostas de alteração que exigem decisão humana. O layout e os metadados
    # permanecem no backend; o desktop recebe somente proposal_id opaco.
    pending_widget_decisions: dict[str, dict] = field(default_factory=dict)
    pending_widget_decision_lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    # Nexus Agent do PC (agent_link.AgentHub); None em testes e scripts.
    agent_hub: object | None = None

    # Rastreamento em relógio único (monotônico do Core) da latência Core -> Device até o paint.
    pending_layout_traces: dict[str, dict] = field(default_factory=dict)
    recent_e2e_latencies: list[dict] = field(default_factory=list)
    connected_device_sids: set[str] = field(default_factory=set)

    def get_widgets(self) -> list[dict]:
        """Retorna a lista de widgets do layout atual. Nunca levanta exceção."""
        if not self.current_layout:
            return []
        return self.current_layout.get('widgets', [])

    def find_widget(self, widget_id: str) -> dict | None:
        """Busca um widget pelo ID no layout atual. Retorna None se não encontrado."""
        for w in self.get_widgets():
            if w.get('id') == widget_id:
                return w
        return None
