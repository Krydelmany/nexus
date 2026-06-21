import asyncio
import time
from metrics import log_event
from user_profile_store import get_active_profile
from nexus_auth import token_ok, ENFORCED


def register_socket_handlers(sio, ctx):
  @sio.event
  async def connect(sid, environ, auth=None):
    # Quando a auth está ativa, o cliente deve enviar io(url, { auth: { token } }).
    # Sem token válido, recusa o handshake (return False).
    if ENFORCED and not token_ok((auth or {}).get('token')):
      ctx.logger.warning(f'Socket rejeitado — token inválido/ausente. SID: {sid}')
      return False
    ctx.logger.info(f'Client connected. Awaiting registration. SID: {sid}')

  @sio.event
  async def register(sid, data):
    client_type = data.get('type')
    if client_type in ['device', 'desktop']:
      async with sio.session(sid) as session:
        session['role'] = client_type

      ctx.logger.info(f'Client registered as [{client_type}]. SID: {sid}')
      await sio.emit('hello', {'msg': f'Bem vindo ao Nexus, {client_type}!'}, to=sid)

      # Envia o layout atual para o cliente recém-conectado
      if ctx.current_layout:
        ctx.logger.info(f'Enviando layout atual para {client_type} (SID: {sid})')
        await sio.emit('config_update', {'layout': ctx.current_layout}, to=sid)

      # Envia o estado de perfis ativos (badge na sidebar precisa ao conectar)
      if ctx.user_profile_state:
        await sio.emit('user_profile_changed', {
          'state': ctx.user_profile_state,
          'active_profile': get_active_profile(ctx.user_profile_state),
        }, to=sid)
    else:
      ctx.logger.warning(f'Invalid registration type from {sid}: {client_type}')

  @sio.event
  async def button_press(sid, data):
    async with sio.session(sid) as session:
      role = session.get('role')
      if role != 'device':
        ctx.logger.warning(f'Unauthorized button_press from non-device. SID: {sid}')
        return

    ctx.logger.info(f'ActionButton Pressed -> {data}')
    command = data.get('command')
    args = data.get('args', {})
    source = data.get('source', 'touch')

    if not command or '.' not in command:
      ctx.logger.warning(f'Invalid command format: {command}')
      return

    namespace, action = command.split('.', 1)

    if namespace in ctx.plugins:
      t_start = time.perf_counter()
      try:
        result = await asyncio.wait_for(
          ctx.plugins[namespace].execute(action, args),
          timeout=10.0,
        )
        ctx.logger.info(f'Plugin {namespace}.{action} → status={result.get("status", "unknown")}')

        if result and result.get('status') == 'widget_update':
          updated_widget = result.get('widget')
          if ctx.current_layout and updated_widget:
            for i, w in enumerate(ctx.current_layout['widgets']):
              if w['id'] == updated_widget['id']:
                ctx.current_layout['widgets'][i] = updated_widget
                await sio.emit('config_update', {'layout': ctx.current_layout})
                break

        log_event('user_action',
                  command=command,
                  source=source,
                  t_response_ms=int((time.perf_counter() - t_start) * 1000))
      except Exception as e:
        ctx.logger.error(f'Plugin Execution Failed: {str(e)}')
        log_event('user_action',
                  command=command,
                  source=source,
                  t_response_ms=int((time.perf_counter() - t_start) * 1000),
                  error=str(e))
    else:
      ctx.logger.warning(f'No plugin found for namespace: {namespace}')

  @sio.event
  async def disconnect(sid):
    async with sio.session(sid) as session:
      role = session.get('role', 'unknown')
      ctx.logger.info(f'Client disconnected [{role}]. SID: {sid}')