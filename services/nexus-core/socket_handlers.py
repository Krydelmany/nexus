import asyncio
import time
import activity_log
from metrics import log_event
from user_profile_store import get_active_profile
from profile_theme import with_profile_theme
from nexus_auth import extract_auth_token, is_auth_enforced, resolve_operator
from layout_latency import consume_layout_ack, register_layout_trace
from layout_store import save_layout
from html_widget_state import validate_html_widget_state

# Namespaces cujas ações de sucesso não mudam nenhum widget e por isso merecem
# toast no device (o resto já tem feedback visual no próprio widget).
_FEEDBACK_SUCCESS_NAMESPACES = {'app', 'system'}


def register_socket_handlers(sio, ctx):
  device_sids: set[str] = set()
  ctx.connected_device_sids = device_sids

  async def emit_device_presence(to: str | None = None):
    await sio.emit('device_presence', {'connected': bool(device_sids)}, to=to)

  @sio.event
  async def connect(sid, environ, auth=None):
    # Quando a auth está ativa, o cliente deve enviar io(url, { auth: { token } }).
    # Fail-closed: payload inválido ou qualquer exceção recusa o handshake (return False).
    try:
      token = extract_auth_token(auth)
      operator_id = resolve_operator(token)
      if is_auth_enforced() and operator_id is None:
        ctx.logger.warning('Socket rejeitado — token inválido/ausente. SID: %s', sid)
        return False
    except Exception as exc:
      ctx.logger.warning('Socket rejeitado por erro na validação de auth (SID: %s): %s', sid, type(exc).__name__)
      return False
    async with sio.session(sid) as session:
      session['operator_id'] = operator_id or 'local-dev'
    ctx.logger.info('Client connected. Awaiting registration. SID: %s', sid)

  @sio.event
  async def register(sid, data):
    client_type = data.get('type')
    if client_type in ['device', 'desktop']:
      async with sio.session(sid) as session:
        session['role'] = client_type

      ctx.logger.info('Client registered as [%s]. SID: %s', client_type, sid)
      if client_type == 'device':
        device_sids.add(sid)
        activity_log.record('device_connected', 'Dispositivo conectado', category='device', actor='device')
        await emit_device_presence()
      await sio.emit('hello', {'msg': f'Bem vindo ao Nexus, {client_type}!'}, to=sid)

      # Envia o layout atual para o cliente recém-conectado
      if ctx.current_layout:
        ctx.logger.info('Enviando layout atual para %s (SID: %s)', client_type, sid)
        themed = with_profile_theme(ctx.current_layout, get_active_profile(ctx.user_profile_state))
        trace = register_layout_trace(
          ctx,
          operation='register_sync',
          widget_count=len(ctx.current_layout.get('widgets', [])),
        )
        await sio.emit('config_update', {'layout': themed, **trace}, to=sid)

      # Envia o estado de perfis ativos (badge na sidebar precisa ao conectar)
      if ctx.user_profile_state:
        await sio.emit('user_profile_changed', {
          'state': ctx.user_profile_state,
          'active_profile': get_active_profile(ctx.user_profile_state),
        }, to=sid)
      # Aparência do device (modo claro/escuro e luz de atividade) — o device aplica
      # na hora e o desktop mostra a escolha atual nas Configurações.
      from device_settings_store import device_settings_payload
      await sio.emit('device_settings', device_settings_payload(), to=sid)
      await emit_device_presence(to=sid)
      return {'status': 'ok'}
    else:
      ctx.logger.warning('Invalid registration type from %s: %s', sid, client_type)
      return {'status': 'error', 'message': 'Tipo de cliente inválido.'}

  @sio.event
  async def html_widget_state_save(sid, data):
    """Persist bounded JSON state sent by one sandboxed HTML widget."""
    async with sio.session(sid) as session:
      role = session.get('role')
      if role != 'device':
        ctx.logger.warning('Unauthorized html_widget_state_save from non-device. SID: %s', sid)
        return {'status': 'error', 'message': 'Somente o device pode salvar estado de widget.'}

    if not isinstance(data, dict):
      return {'status': 'error', 'message': 'Payload de estado inválido.'}

    widget_id = data.get('widget_id')
    if not isinstance(widget_id, str) or not widget_id or len(widget_id) > 128:
      return {'status': 'error', 'message': 'widget_id inválido.'}

    try:
      state, size_bytes = validate_html_widget_state(data.get('state'))
    except ValueError as exc:
      ctx.logger.warning('Estado HTML rejeitado para %s: %s', widget_id, exc)
      return {'status': 'error', 'message': str(exc)}

    async with ctx.layout_lock:
      if not ctx.current_layout:
        return {'status': 'error', 'message': 'Layout não está disponível.'}

      widget = next(
        (item for item in ctx.current_layout.get('widgets', []) if item.get('id') == widget_id),
        None,
      )
      if widget is None:
        return {'status': 'error', 'message': f"Widget '{widget_id}' não encontrado."}
      if widget.get('type') != 'html':
        return {'status': 'error', 'message': 'Estado interativo só é aceito para widgets HTML.'}

      if widget.get('_state') == state:
        return {'status': 'ok', 'widget_id': widget_id, 'bytes': size_bytes, 'unchanged': True}

      had_previous_state = '_state' in widget
      previous_state = widget.get('_state')
      widget['_state'] = state
      saved = save_layout(
        ctx.current_layout,
        summary=f"Estado interativo de {widget_id}",
        operation='html_widget_state',
        _skip_history=True,
      )
      if not saved:
        if had_previous_state:
          widget['_state'] = previous_state
        else:
          widget.pop('_state', None)
        return {'status': 'error', 'message': 'Não foi possível persistir o estado do widget.'}

      # Mantém device e desktop com o mesmo snapshot. É um evento separado para não
      # limpar o skeleton de uma criação assíncrona que esteja acontecendo em paralelo.
      # O originador já atualizou seu snapshot de forma otimista; não ecoar evita que
      # uma confirmação antiga sobrescreva uma interação mais nova ainda em debounce.
      themed = with_profile_theme(ctx.current_layout, get_active_profile(ctx.user_profile_state))
      await sio.emit('html_widget_state_update', {'layout': themed}, skip_sid=sid)

    return {'status': 'ok', 'widget_id': widget_id, 'bytes': size_bytes}

  @sio.event
  async def button_press(sid, data):
    async with sio.session(sid) as session:
      role = session.get('role')
      if role != 'device':
        ctx.logger.warning('Unauthorized button_press from non-device. SID: %s', sid)
        return

    ctx.logger.info('ActionButton Pressed -> %s', data)

    # Blindagem: um botão malformado no layout (ex: sem o wrapper `action`, bug já
    # corrigido na validação de fronteira — mas widgets antigos podem ter ficado
    # assim) faz o device chamar onAction(undefined) → chega aqui como None. Sem
    # isto o handler crashava (data.get em None), sem log claro nem feedback algum.
    if not isinstance(data, dict):
      ctx.logger.warning('button_press com payload inválido (esperava dict): %r', data)
      await sio.emit('action_feedback', {
        'command': '',
        'status': 'error',
        'message': 'Botão sem ação configurada — recrie o widget.',
      }, to=sid)
      return

    command = data.get('command')
    args = data.get('args') or {}
    if not isinstance(args, dict):
      ctx.logger.warning('button_press com args inválido (esperava dict): %r', args)
      args = {}
    source = data.get('source', 'touch')

    if not command or '.' not in command:
      ctx.logger.warning('Invalid command format: %s', command)
      await sio.emit('action_feedback', {
        'command': str(command or ''),
        'status': 'error',
        'message': 'Comando do botão inválido — recrie o widget.',
      }, to=sid)
      return

    namespace, action = command.split('.', 1)

    if namespace in ctx.plugins:
      t_start = time.perf_counter()
      try:
        result = await asyncio.wait_for(
          ctx.plugins[namespace].execute(action, args),
          timeout=10.0,
        )
        ctx.logger.info(f'Plugin {namespace}.{action} -> status={result.get("status", "unknown")}')

        # Diário: ações de sistema (abrir app, webhook, macro, perfil) são o que a pessoa
        # quer poder conferir depois; mídia/timer já mostram o resultado no próprio widget.
        if result and result.get('status') == 'error':
          activity_log.record('device_action_failed', 'Ação do dispositivo falhou', category='device',
                              actor='device', severity='warning',
                              detail=f"{command}: {result.get('message') or 'sem detalhe'}")
        elif namespace in _FEEDBACK_SUCCESS_NAMESPACES:
          activity_log.record('device_action', 'Ação executada pelo dispositivo', category='device',
                              actor='device', detail=result.get('message') or command)

        if result and result.get('status') == 'widget_update':
          updated_widget = result.get('widget')
          if updated_widget:
            async with ctx.layout_lock:
              if ctx.current_layout:
                for i, w in enumerate(ctx.current_layout['widgets']):
                  if w['id'] == updated_widget['id']:
                    ctx.current_layout['widgets'][i] = updated_widget
                    with activity_log.acting_as('device'):
                      save_layout(ctx.current_layout, summary=f"Botão atualizou widget {updated_widget['id']}", operation="button_press")
                    themed = with_profile_theme(ctx.current_layout, get_active_profile(ctx.user_profile_state))
                    trace = register_layout_trace(
                      ctx,
                      operation='button_press',
                      widget_count=len(ctx.current_layout.get('widgets', [])),
                    )
                    await sio.emit('config_update', {'layout': themed, **trace})
                    break
        elif result and result.get('message'):
          # Toast só quando o toque NÃO tem feedback visual próprio:
          #   - erro: sempre (qualquer namespace);
          #   - sucesso: só em ações globais (abrir app, webhook, macro, perfil) —
          #     mídia/timer/cronômetro já mostram o resultado no próprio widget, e
          #     um toast "play_pause ok" ali era ruído puro.
          is_error = result.get('status') == 'error'
          if is_error or namespace in _FEEDBACK_SUCCESS_NAMESPACES:
            await sio.emit('action_feedback', {
              'command': command,
              'status': 'error' if is_error else 'success',
              'message': result['message'],
            }, to=sid)

        log_event('user_action',
                  command=command,
                  source=source,
                  t_response_ms=int((time.perf_counter() - t_start) * 1000))
      except Exception as e:
        ctx.logger.error(f'Plugin Execution Failed: {str(e)}')
        activity_log.record('device_action_failed', 'Ação do dispositivo falhou', category='device',
                            actor='device', severity='warning', detail=f'{command}: {e}')
        await sio.emit('action_feedback', {
          'command': command,
          'status': 'error',
          'message': 'Falha ao executar a ação.',
        }, to=sid)
        log_event('user_action',
                  command=command,
                  source=source,
                  t_response_ms=int((time.perf_counter() - t_start) * 1000),
                  error=str(e))
    else:
      ctx.logger.warning('No plugin found for namespace: %s', namespace)

  @sio.event
  async def layout_render_ack(sid, data):
    """Confirmação pós-paint emitida pelo Device para medir latência ponta a ponta."""
    async with sio.session(sid) as session:
      role = session.get('role')
    if role != 'device':
      return {'status': 'ignored', 'reason': 'non-device'}
    record = consume_layout_ack(ctx, data, device_sid=sid)
    if record is None:
      return {'status': 'ignored'}
    log_event('layout_render_e2e', **record)
    return {'status': 'ok', 'e2e_render_ms': record['e2e_render_ms']}

  @sio.event
  async def disconnect(sid):
    async with sio.session(sid) as session:
      role = session.get('role', 'unknown')
      ctx.logger.info('Client disconnected [%s]. SID: %s', role, sid)
    if sid in device_sids:
      device_sids.discard(sid)
      activity_log.record('device_disconnected', 'Dispositivo desconectado', category='device',
                          actor='device', severity='warning')
      await emit_device_presence()
