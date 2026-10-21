"""
Liga o Nexus Agent no PC e conecta no Core do Raspberry Pi.

Uso (na pasta services/nexus-core, com a venv do Windows):
    python -m nexus_agent                      # usa ~/.nexus/agent.env
    python -m nexus_agent --core http://192.168.1.31:8000

~/.nexus/agent.env:
    NEXUS_AGENT_CORE_URL=http://192.168.1.31:8000
    NEXUS_AGENT_TOKEN=<o mesmo NEXUS_AGENT_TOKEN (ou NEXUS_API_TOKEN) do Core>
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

CORE_DIR = Path(__file__).resolve().parent.parent
if str(CORE_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_DIR))

DEFAULT_ENV_FILE = Path.home() / '.nexus' / 'agent.env'


def _say(message: str) -> None:
    print(f'[Nexus Agent] {message}', flush=True)


def load_plugins() -> dict:
    from plugins.system_stats import SystemStatsPlugin

    plugins = {'system_stats': SystemStatsPlugin()}
    try:
        from plugins.media_control import MediaControlPlugin
        plugins['media'] = MediaControlPlugin()
    except Exception as exc:
        _say(f'mídia indisponível neste PC: {exc}')
    try:
        from plugins.system_actions import AppControlPlugin
        plugins['app'] = AppControlPlugin()
    except Exception as exc:
        _say(f'abrir programas indisponível neste PC: {exc}')
    return plugins


async def run(core_url: str, token: str) -> None:
    import socketio
    import app_discovery
    import app_icons
    from agent_link import NAMESPACE
    from nexus_agent.dispatch import Dispatcher

    dispatcher = Dispatcher(load_plugins(), catalog=app_discovery.list_catalog, icon_lookup=app_icons.get_icon)
    client = socketio.AsyncClient(reconnection=True, reconnection_delay=1, reconnection_delay_max=10)

    async def send_hello():
        dispatcher.reset()
        try:
            reply = await client.call('hello', dispatcher.hello(), namespace=NAMESPACE, timeout=15)
        except Exception as exc:
            _say(f'o Core não respondeu ao hello: {exc}')
            return
        if isinstance(reply, dict) and reply.get('ok'):
            _say(f'conectado ao Core em {core_url} — servindo {", ".join(sorted(dispatcher.plugins))}')
        else:
            _say(f'o Core recusou o agente: {reply}')

    @client.on('connect', namespace=NAMESPACE)
    async def on_connect():
        client.start_background_task(send_hello)

    @client.on('disconnect', namespace=NAMESPACE)
    async def on_disconnect(*args):
        _say('conexão perdida; tentando de novo...')

    @client.on('connect_error', namespace=NAMESPACE)
    async def on_connect_error(data):
        _say(f'o Core recusou a conexão: {data}')

    @client.on('command', namespace=NAMESPACE)
    async def on_command(data):
        return await dispatcher.command(data)

    @client.on('tick', namespace=NAMESPACE)
    async def on_tick(data):
        return await dispatcher.tick(data)

    @client.on('icon', namespace=NAMESPACE)
    async def on_icon(data):
        return await dispatcher.icon(data)

    while True:
        try:
            await client.connect(core_url, auth={'token': token}, namespaces=[NAMESPACE],
                                 transports=['websocket'], wait_timeout=10)
            break
        except Exception as exc:
            _say(f'não achei o Core em {core_url} ({exc}); tentando de novo em 5 s...')
            await asyncio.sleep(5)
    await client.wait()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog='nexus_agent', description='Nexus Agent (PC → Core no Pi)')
    parser.add_argument('--core', help='URL do Core, ex.: http://192.168.1.31:8000')
    parser.add_argument('--env-file', default=str(DEFAULT_ENV_FILE), help='arquivo com URL e token')
    args = parser.parse_args(argv)

    from dotenv import load_dotenv
    load_dotenv(args.env_file, override=False)
    core_url = (args.core or os.getenv('NEXUS_AGENT_CORE_URL') or '').strip().rstrip('/')
    token = (os.getenv('NEXUS_AGENT_TOKEN') or '').strip()
    if not core_url:
        _say(f'informe --core ou NEXUS_AGENT_CORE_URL em {args.env_file}')
        return 2
    try:
        asyncio.run(run(core_url, token))
    except KeyboardInterrupt:
        _say('desligado.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
