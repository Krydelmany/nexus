import time
from typing import Literal
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from chat_service import process_chat_request, stream_chat_request
from layout_store import save_layout, load_history, rollback_layout
from layout_ops import check_duplicate_in, auto_position_widget, apply_layout_operation
from metrics import log_event, read_metrics
from llm import get_current_model, set_current_model, GEMINI_MODELS
from user_profile_store import (
    save_profile_state,
    upsert_profile,
    delete_profile,
    set_active,
    get_active_profile,
    get_profile,
    DEFAULT_PROFILE_ID,
)


async def _apply_layout(ctx, sio, layout: dict, summary: str = '', operation: str = '', _skip_history: bool = False):
  """Persiste o layout no disco e transmite para todos os clientes."""
  async with ctx.layout_lock:
    ctx.current_layout = layout
  save_layout(layout, summary=summary, operation=operation, _skip_history=_skip_history)
  await sio.emit('config_update', {'layout': layout})


class QuickActionRequest(BaseModel):
  namespace: str
  action: str
  args: dict = {}


class UpdateConfigRequest(BaseModel):
  version: str = '1.0'
  layout: dict   # estrutura validada em runtime por validate_widget nas camadas inferiores
  # Metadados opcionais — passados pelo frontend para contextualizar o histórico
  _operation_summary: str = ''
  _operation: str = ''


class RollbackRequest(BaseModel):
  steps: int = 1


class SaveSkinRequest(BaseModel):
  widget_id: str
  name: str


class ApplySkinRequest(BaseModel):
  widget_id: str


class ChatMessage(BaseModel):
  role: Literal['user', 'model']
  content: str


class ChatRequest(BaseModel):
  history: list[ChatMessage]


class SetModelRequest(BaseModel):
  model_id: str


class TelemetryRequest(BaseModel):
  type: str
  data: dict = {}


class UserProfilePayload(BaseModel):
  id: str
  name: str
  age_range: Literal['child', 'teen', 'adult', 'elderly'] = 'adult'
  visual_needs: Literal['standard', 'low_vision', 'high_contrast'] = 'standard'
  tech_familiarity: Literal['low', 'medium', 'high'] = 'medium'
  interaction_style: Literal['playful', 'balanced', 'minimal'] = 'balanced'
  context: str = ''
  notes: str = ''


class SetActiveProfileRequest(BaseModel):
  id: str


def register_api_routes(app: FastAPI, sio, ctx):
  @app.get('/api/model')
  async def get_model():
    current = get_current_model()
    return {
      'current_model': current,
      'current_label': GEMINI_MODELS.get(current, current),
      'available': [{'id': k, 'label': v} for k, v in GEMINI_MODELS.items()],
    }

  @app.post('/api/model')
  async def post_model(req: SetModelRequest):
    ok = set_current_model(req.model_id)
    if not ok:
      return {'status': 'error', 'message': f"Modelo '{req.model_id}' não disponível."}
    return {'status': 'ok', 'current_model': req.model_id, 'label': GEMINI_MODELS[req.model_id]}

  # ── User profile (perfis adaptativos) ───────────────────────────────────────

  async def _broadcast_profile_state():
    """Persiste o estado e avisa todos os clientes Socket.IO conectados."""
    save_profile_state(ctx.user_profile_state)
    await sio.emit('user_profile_changed', {
      'state': ctx.user_profile_state,
      'active_profile': get_active_profile(ctx.user_profile_state),
    })

  @app.get('/api/user_profile')
  async def get_user_profile():
    return {
      'state': ctx.user_profile_state,
      'active_profile': get_active_profile(ctx.user_profile_state),
    }

  @app.post('/api/user_profile')
  async def post_user_profile(req: UserProfilePayload):
    """Cria ou atualiza um perfil (upsert por id)."""
    async with ctx.user_profile_lock:
      try:
        ctx.user_profile_state = upsert_profile(
          ctx.user_profile_state,
          req.model_dump(),
        )
      except ValueError as e:
        return {'status': 'error', 'message': str(e)}
      await _broadcast_profile_state()
    return {
      'status': 'ok',
      'state': ctx.user_profile_state,
      'active_profile': get_active_profile(ctx.user_profile_state),
    }

  @app.post('/api/user_profile/active')
  async def post_user_profile_active(req: SetActiveProfileRequest):
    """Troca o perfil ativo. Não regenera widgets existentes — só afeta novos pedidos."""
    async with ctx.user_profile_lock:
      try:
        ctx.user_profile_state = set_active(ctx.user_profile_state, req.id)
      except ValueError as e:
        return {'status': 'error', 'message': str(e)}
      await _broadcast_profile_state()
    active = get_active_profile(ctx.user_profile_state)
    log_event('user_profile_switched', user_profile_id=req.id, name=active.get('name') if active else None)
    return {
      'status': 'ok',
      'state': ctx.user_profile_state,
      'active_profile': active,
    }

  @app.delete('/api/user_profile/{profile_id}')
  async def delete_user_profile(profile_id: str):
    if profile_id == DEFAULT_PROFILE_ID:
      return {'status': 'error', 'message': "O perfil 'default' não pode ser removido."}
    async with ctx.user_profile_lock:
      if not get_profile(ctx.user_profile_state, profile_id):
        return {'status': 'error', 'message': f"Perfil '{profile_id}' não encontrado."}
      try:
        ctx.user_profile_state = delete_profile(ctx.user_profile_state, profile_id)
      except ValueError as e:
        return {'status': 'error', 'message': str(e)}
      await _broadcast_profile_state()
    return {
      'status': 'ok',
      'state': ctx.user_profile_state,
      'active_profile': get_active_profile(ctx.user_profile_state),
    }

  @app.get('/api/metrics')
  async def get_metrics(tail: int = 2000):
    return read_metrics(tail=tail)

  @app.post('/api/telemetry')
  async def post_telemetry(req: TelemetryRequest):
    log_event(req.type, **req.data)
    return {'status': 'ok'}

  @app.post('/api/update_config')
  async def update_config(payload: UpdateConfigRequest):
    ctx.logger.info('Broadcasting config_update to devices...')
    layout = payload.layout
    await _apply_layout(ctx, sio, layout,
                        summary=payload._operation_summary,
                        operation=payload._operation)
    log_event('layout_applied',
              widget_count=len(layout.get('widgets', [])))
    return {'status': 'ok', 'message': 'Broadcast sent'}

  @app.get('/api/layout/history')
  async def get_layout_history():
    """Retorna metadados das últimas N operações de layout (sem o layout completo)."""
    entries = load_history()
    return {'count': len(entries), 'entries': entries}

  @app.post('/api/layout/rollback')
  async def post_layout_rollback(req: RollbackRequest):
    """Desfaz as últimas N operações de layout."""
    steps = max(1, min(req.steps, 20))
    restored = rollback_layout(steps)
    if restored is None:
      return {'status': 'error', 'message': f'Histórico insuficiente para desfazer {steps} passo(s).'}

    summary_text = 'Última operação desfeita' if steps == 1 else f'Últimas {steps} operações desfeitas'
    await _apply_layout(ctx, sio, restored, summary=summary_text, operation='rollback', _skip_history=True)
    log_event('layout_applied',
              widget_count=len(restored.get('widgets', [])),
              rollback_steps=steps)
    return {'status': 'ok', 'steps_undone': steps, 'layout': restored}

  # ── Skin library ────────────────────────────────────────────────────────────

  @app.get('/api/skins')
  async def get_skins(widget_type: str | None = None):
    """Lista todas as skins salvas, opcionalmente filtradas por widget_type."""
    from skins_store import list_skins
    return {'skins': list_skins(widget_type)}

  @app.get('/api/skins/{skin_id}')
  async def get_skin_detail(skin_id: str):
    """Retorna uma skin completa (incluindo o HTML) — usado para preview na galeria."""
    from skins_store import get_skin
    skin = get_skin(skin_id)
    if not skin:
      return {'status': 'error', 'message': 'Skin não encontrada.'}
    return {'status': 'ok', 'skin': skin}

  @app.post('/api/skins')
  async def create_skin(req: SaveSkinRequest):
    """Salva a skin ativa (_skin_html) de um widget como entrada nomeada na biblioteca."""
    from skins_store import save_skin
    from layout_store import load_layout
    layout = load_layout() or ctx.current_layout or {'widgets': []}
    widget = next((w for w in layout.get('widgets', []) if w.get('id') == req.widget_id), None)
    if not widget:
      return {'status': 'error', 'message': 'Widget não encontrado no layout.'}
    html = widget.get('_skin_html', '')
    if not html:
      return {'status': 'error', 'message': 'Widget não possui skin ativa.'}
    entry = save_skin(req.name, widget['type'], html)
    return {'status': 'ok', 'skin': entry}

  @app.delete('/api/skins/{skin_id}')
  async def remove_skin(skin_id: str):
    """Remove uma skin da biblioteca."""
    from skins_store import delete_skin
    deleted = delete_skin(skin_id)
    if not deleted:
      return {'status': 'error', 'message': 'Skin não encontrada.'}
    return {'status': 'ok'}

  @app.post('/api/skins/{skin_id}/apply')
  async def apply_saved_skin(skin_id: str, req: ApplySkinRequest):
    """Aplica uma skin salva a um widget existente no layout."""
    from skins_store import get_skin
    skin = get_skin(skin_id)
    if not skin:
      return {'status': 'error', 'message': 'Skin não encontrada.'}
    layout = ctx.current_layout or {'widgets': [], 'columns': 2}
    widget = next((w for w in layout.get('widgets', []) if w.get('id') == req.widget_id), None)
    if not widget:
      return {'status': 'error', 'message': 'Widget não encontrado no layout.'}
    result = apply_layout_operation(
      'apply_skin', {'widget_id': req.widget_id, 'skin_html': skin['html']}, layout
    )
    if result['status'] == 'error':
      return result
    updated_layout = result['resulting_layout']['layout']
    await _apply_layout(ctx, sio, updated_layout,
                        summary=f"Skin '{skin['name']}' aplicada",
                        operation='apply_skin')
    return {'status': 'ok', 'layout': updated_layout}

  @app.post('/api/skins/clear')
  async def clear_widget_skin(req: ApplySkinRequest):
    """Remove a skin de um widget, voltando ao tema nativo do componente."""
    layout = ctx.current_layout or {'widgets': [], 'columns': 2}
    widget = next((w for w in layout.get('widgets', []) if w.get('id') == req.widget_id), None)
    if not widget:
      return {'status': 'error', 'message': 'Widget não encontrado no layout.'}
    result = apply_layout_operation('apply_skin', {'widget_id': req.widget_id, 'skin_html': ''}, layout)
    if result['status'] == 'error':
      return result
    updated_layout = result['resulting_layout']['layout']
    await _apply_layout(ctx, sio, updated_layout,
                        summary='Tema nativo restaurado',
                        operation='apply_skin')
    return {'status': 'ok', 'layout': updated_layout}

  # ── Quick action ────────────────────────────────────────────────────────────

  @app.post('/api/quick_action')
  async def quick_action(req: QuickActionRequest):
    """Executa um plugin diretamente, sem passar pelo LLM."""
    if req.namespace not in ctx.plugins:
      return {'status': 'error', 'message': f"Plugin '{req.namespace}' não encontrado."}

    layout_ref = ctx.current_layout or {'columns': 2, 'widgets': []}

    if check_duplicate_in(req.namespace, layout_ref, ctx):
      return {'status': 'duplicate', 'message': f"Já existe um widget de '{req.namespace}' no layout."}

    try:
      result = await ctx.plugins[req.namespace].execute(req.action, req.args)
    except Exception as e:
      ctx.logger.error(f'quick_action plugin error: {e}')
      return {'status': 'error', 'message': str(e)}

    if result.get('status') == 'error':
      return result

    new_widgets = result.get('widgets') or ([result['widget']] if result.get('widget') else [])
    if not new_widgets:
      return {'status': 'error', 'message': 'Plugin não retornou widgets.'}

    async with ctx.layout_lock:
      if ctx.current_layout is None:
        ctx.current_layout = {'columns': 2, 'rows': 4, 'widgets': []}
      # Auto-posiciona widgets
      for w in new_widgets:
        auto_position_widget(w, ctx.current_layout)
        ctx.current_layout['widgets'] = ctx.current_layout.get('widgets', []) + [w]
      updated_layout = ctx.current_layout

    await _apply_layout(ctx, sio, updated_layout)

    return {'status': 'success', 'layout': ctx.current_layout}

  @app.post('/api/chat/stream')
  async def stream_chat(req: ChatRequest):
    history_dicts = [msg.model_dump() for msg in req.history]

    async def generate():
      async for chunk in stream_chat_request(history_dicts, ctx):
        yield chunk

    return StreamingResponse(
      generate(),
      media_type='text/event-stream',
      headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'},
    )

  @app.post('/api/chat')
  async def process_chat(req: ChatRequest):
    ctx.logger.info(f'Received LLM chat history with {len(req.history)} messages')
    t_start = time.perf_counter()
    try:
      history_dicts = [msg.model_dump() for msg in req.history]
      result = await process_chat_request(history_dicts, ctx)

      t_total_ms = int((time.perf_counter() - t_start) * 1000)
      m = result.pop('_metrics', {})
      log_event('llm_call',
                t_llm_ms=m.get('t_llm_ms', 0),
                t_plugin_ms=m.get('t_plugin_ms', 0),
                t_total_ms=t_total_ms,
                plugin=result.get('plugin_namespace'),
                action=result.get('action'),
                tokens_in=m.get('tokens_in', 0),
                tokens_out=m.get('tokens_out', 0),
                auto_approve=result.get('auto_approve'),
                risk_level=result.get('risk_level'),
                operation=result.get('operation'),
                user_profile_id=m.get('user_profile_id'),
                widget_count=len((ctx.current_layout or {}).get('widgets', [])))
      return result
    except Exception as e:
      ctx.logger.error(f'Failed to process chat: {str(e)}')
      log_event('llm_call',
                t_total_ms=int((time.perf_counter() - t_start) * 1000),
                error=str(e))
      return {'error': str(e)}