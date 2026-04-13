import time
from typing import Literal
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from chat_service import process_chat_request, stream_chat_request
from layout_store import save_layout
from layout_ops import check_duplicate_in, auto_position_widget
from metrics import log_event, read_metrics
from llm import get_current_model, set_current_model, GEMINI_MODELS


async def _apply_layout(ctx, sio, layout: dict):
  """Persiste o layout no disco e transmite para todos os clientes."""
  async with ctx.layout_lock:
    ctx.current_layout = layout
  save_layout(layout)
  await sio.emit('config_update', {'layout': layout})


class QuickActionRequest(BaseModel):
  namespace: str
  action: str
  args: dict = {}


class UpdateConfigRequest(BaseModel):
  version: str = '1.0'
  layout: dict   # estrutura validada em runtime por validate_widget nas camadas inferiores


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
    await _apply_layout(ctx, sio, layout)
    log_event('layout_applied',
              widget_count=len(layout.get('widgets', [])))
    return {'status': 'ok', 'message': 'Broadcast sent'}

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
                operation=result.get('operation'),
                widget_count=len((ctx.current_layout or {}).get('widgets', [])))
      return result
    except Exception as e:
      ctx.logger.error(f'Failed to process chat: {str(e)}')
      log_event('llm_call',
                t_total_ms=int((time.perf_counter() - t_start) * 1000),
                error=str(e))
      return {'error': str(e)}