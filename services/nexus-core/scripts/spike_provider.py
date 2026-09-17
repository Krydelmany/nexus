"""Smoke real da spike provider-agnostic (opt-in, faz chamada de rede).

Uso:
    cd services/nexus-core
    # Gemini (já configurado no .env atual)
    .venv\\Scripts\\python.exe scripts\\spike_provider.py --provider gemini

    # OpenCode Go / Zen (requer key)
    $env:OPENCODE_GO_API_KEY="sua_key"
    .venv\\Scripts\\python.exe scripts\\spike_provider.py --provider opencode_go --model deepseek-v4.1-flash

Flags:
    --stream   exercita o caminho de streaming (tool call fragmentada)
    --text     pergunta simples sem tools (prova o caminho de geração de texto)

Não altera nada no runtime do Nexus: é só um exercício do contrato.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv  # noqa: E402

# Mesmo arquivo que o llm.py usa; sem isso o smoke não veria a key no .env.
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

from llm_providers import ToolSpec, get_provider  # noqa: E402

SAMPLE_TOOLS = [
    {
        "name": "timer_create",
        "description": "Cria um timer no dispositivo do usuário.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "duration": {"type": "INTEGER", "description": "Duração em segundos"},
                "label": {"type": "STRING", "description": "Rótulo opcional"},
            },
            "required": ["duration"],
        },
    },
    {
        "name": "layout_change_columns",
        "description": "Muda o número de colunas do grid do dispositivo.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"columns": {"type": "INTEGER"}},
            "required": ["columns"],
        },
    },
]

SYSTEM = (
    "Você é o orquestrador do Nexus. Escolha a tool adequada ao pedido do usuário. "
    "Responda em português."
)
USER = "cria um timer de 5 minutos para mim"


async def _run_generate(provider, tools) -> None:
    print("\n=== generate (com tools) ===")
    response = await provider.generate(
        system=SYSTEM,
        messages=[{"role": "user", "content": USER}],
        tools=tools,
        temperature=0.0,
    )
    print(f"provider={response.provider} model={response.model}")
    print(f"tokens_in={response.tokens_in} tokens_out={response.tokens_out}")
    print(f"text={response.text!r}")
    for call in response.tool_calls:
        print(f"tool_call: {call.name} args={call.args}")
    if not response.tool_calls:
        print("AVISO: o modelo não retornou tool call estruturada para um pedido claramente acionável.")


async def _run_stream(provider, tools) -> None:
    print("\n=== stream (com tools) ===")
    text = ""
    final = None
    async for event in provider.stream(
        system=SYSTEM,
        messages=[{"role": "user", "content": USER}],
        tools=tools,
        temperature=0.0,
    ):
        if event["type"] == "text":
            text += event["content"]
            print(event["content"], end="", flush=True)
        elif event["type"] == "complete":
            final = event["response"]
    print()
    if final:
        print(f"tokens_in={final.tokens_in} tokens_out={final.tokens_out}")
        for call in final.tool_calls:
            print(f"tool_call: {call.name} args={call.args}")


async def _run_text(provider) -> None:
    print("\n=== generate (sem tools) ===")
    response = await provider.generate(
        system="Responda em uma frase curta.",
        messages=[{"role": "user", "content": "O que é um widget no contexto de IoT?"}],
        temperature=0.2,
    )
    print(f"text={response.text!r}")


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", default=None)
    parser.add_argument("--model", default=None)
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--stream", action="store_true")
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args()

    try:
        provider = get_provider(args.provider, model=args.model, base_url=args.base_url)
    except RuntimeError as exc:
        print(f"[skip] {exc}")
        print("Defina a key do provider para rodar este smoke (ex: OPENCODE_GO_API_KEY).")
        return 0

    tools = [ToolSpec.from_schema_dict(schema) for schema in SAMPLE_TOOLS]
    print(f"provider={provider.name} model={provider.model_label()}")

    try:
        await _run_generate(provider, tools)
        if args.stream:
            await _run_stream(provider, tools)
        if args.text:
            await _run_text(provider)
    finally:
        close = getattr(provider, "aclose", None)
        if close:
            await close()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
