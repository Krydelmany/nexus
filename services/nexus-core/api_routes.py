import time
from typing import Literal
from fastapi import FastAPI
from pydantic import BaseModel

from chat_service import process_chat_request
from layout_store import save_layout
from layout_ops import check_duplicate_in, auto_position_widget
from metrics import log_event, read_metrics


async def _apply_layout(ctx, sio, layout: dict):
  """Persiste o layout no disco e transmite para todos os clientes."""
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


class LayoutFullDecisionRequest(BaseModel):
  decision_id: str
  accepted: bool
  option_id: str | None = None
  strategy: str | None = None
  target_columns: int | None = None
  remove_widget_id: str | None = None
  remove_widget_label: str | None = None
  layout_update: dict | None = None


def register_api_routes(app: FastAPI, sio, ctx):
  @app.get('/api/metrics')
  async def get_metrics(tail: int = 2000):
    return read_metrics(tail=tail)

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

    if check_duplicate_in(req.namespace, layout_ref):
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

    if ctx.current_layout is None:
      ctx.current_layout = {'columns': 2, 'rows': 4, 'widgets': []}

    # Auto-posiciona widgets
    for w in new_widgets:
      auto_position_widget(w, ctx.current_layout)
      ctx.current_layout['widgets'] = ctx.current_layout.get('widgets', []) + [w]

    await _apply_layout(ctx, sio, ctx.current_layout)

    return {'status': 'success', 'layout': ctx.current_layout}

  @app.post('/api/layout_full_decision')
  async def resolve_layout_full_decision(req: LayoutFullDecisionRequest):
    """Registra a decisão do usuário quando a tela está cheia e aplica o layout escolhido."""
    applied_layout = None

    if req.accepted:
      if not req.layout_update or not isinstance(req.layout_update, dict):
        return {'status': 'error', 'message': 'layout_update é obrigatório quando accepted=true.'}

      candidate_layout = req.layout_update.get('layout')
      if not candidate_layout:
        return {'status': 'error', 'message': 'layout_update.layout ausente.'}

      await _apply_layout(ctx, sio, candidate_layout)
      applied_layout = candidate_layout
      log_event('layout_applied', widget_count=len(candidate_layout.get('widgets', [])))

    current_layout = applied_layout or ctx.current_layout or {'columns': 2, 'widgets': []}

    log_event(
      'layout_full_decision',
      phase='resolved',
      decision_id=req.decision_id,
      accepted=req.accepted,
      option_id=req.option_id,
      strategy=req.strategy,
      target_columns=req.target_columns,
      remove_widget_id=req.remove_widget_id,
      remove_widget_label=req.remove_widget_label,
      columns=current_layout.get('columns', 2),
      widget_count=len(current_layout.get('widgets', [])),
    )

    return {
      'status': 'success',
      'accepted': req.accepted,
      'layout': current_layout,
    }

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