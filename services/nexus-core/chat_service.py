"""Fachada do chat (rotas /api/chat e /api/chat/stream).

O turno vive em ``conversation/``:

- ``pipeline`` — o fluxo único (normal e streaming) do pedido ao payload;
- ``agent`` — o laço curto: o modelo age, vê o resultado e corrige;
- ``executor`` — a execução das chamadas num layout de rascunho;
- ``tools`` — as três tools de layout e a tradução para as operações internas;
- ``telemetry`` — trace, evento ``llm_call`` e diário de atividade.

Este módulo mantém os nomes que as rotas importam.
"""

from conversation.pipeline import process_chat_request, stream_chat_request

__all__ = ['process_chat_request', 'stream_chat_request']
