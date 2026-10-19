"""HTTP routes for action packages (plugins triggered by widget buttons).

Live updates go out as the Socket.IO event ``action_package_state`` with the
host snapshot; the Device mirrors the LED from ``snapshot.circuit.led_on``.
"""

import copy
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from action_packages.registry import ActionRegistry
from api_routes import _apply_layout_locked
from layout_ops import GridFullError, auto_position_widget


class ActionPressRequest(BaseModel):
  params: dict[str, Any] = Field(default_factory=dict)


def create_action_registry(sio) -> ActionRegistry:
  async def broadcast(snapshot: dict[str, Any]) -> None:
    await sio.emit('action_package_state', snapshot)

  return ActionRegistry.from_reference_packages(broadcast)


def _not_found(plugin_id: str) -> JSONResponse:
  return JSONResponse(
    {'status': 'error', 'code': 'unknown-plugin', 'message': f"Plugin '{plugin_id}' não está instalado."},
    status_code=404,
  )


def register_action_routes(app: FastAPI, registry: ActionRegistry, sio, ctx):
  @app.get('/api/actions')
  async def list_action_packages():
    return {'status': 'ok', 'packages': registry.snapshots()}

  @app.get('/api/actions/{plugin_id}')
  async def get_action_package(plugin_id: str):
    host = registry.get(plugin_id)
    return host.snapshot() if host else _not_found(plugin_id)

  @app.post('/api/actions/{plugin_id}/press/{action_id}')
  async def press_action(plugin_id: str, action_id: str, req: ActionPressRequest):
    result = await registry.dispatch(plugin_id, action_id, req.params)
    return result if result is not None else _not_found(plugin_id)

  @app.post('/api/actions/{plugin_id}/reset')
  async def reset_action_package(plugin_id: str):
    result = await registry.reset(plugin_id)
    return result if result is not None else _not_found(plugin_id)

  @app.post('/api/actions/{plugin_id}/widget')
  async def place_action_widget(plugin_id: str):
    """Põe o painel do plugin (botões + LED espelhado) na grade do device."""
    host = registry.get(plugin_id)
    if host is None:
      return _not_found(plugin_id)
    snapshot = host.snapshot()
    widget = {
      'id': f'action_panel_{plugin_id}',
      'type': 'action_panel',
      'plugin_id': plugin_id,
      'label': host.title,
    }
    async with ctx.layout_lock:
      working = copy.deepcopy(ctx.current_layout or {'columns': 2, 'rows': 4, 'widgets': []})
      if any(w.get('id') == widget['id'] for w in working.get('widgets', [])):
        return {'status': 'duplicate', 'message': 'Esse painel já está na tela.', 'snapshot': snapshot}
      try:
        auto_position_widget(widget, working)
      except GridFullError:
        return {'status': 'error', 'message': 'A grade está cheia. Remova ou diminua um widget.'}
      working['widgets'] = working.get('widgets', []) + [widget]
      await _apply_layout_locked(ctx, sio, working, summary=f"Widget adicionado: {widget['label']}",
                                 operation='add_widget')
    return {'status': 'success', 'widget': widget}
