"""HTTP routes for action packages (plugins triggered by widget buttons).

Live updates go out as the Socket.IO event ``action_package_state`` with the
host snapshot; the Device mirrors the LED from ``snapshot.circuit.led_on``.

LLM-written versions: ``/generate`` asks the LLM (cost, explicit request only),
the host checks the result, and it waits in ``/candidates`` until a person calls
``/approve`` with the sha256 they reviewed. Progress goes out as
``action_candidate_state``. No chat tool reaches these routes.
"""

import copy
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from action_packages.candidates import DEFAULT_ROOT, ActionCandidateStore, CandidateError
from action_packages.generation import GenerationRunner
from action_packages.registry import ActionRegistry, approval_origin
from api_routes import _apply_layout_locked
from layout_ops import GridFullError, auto_position_widget


class ActionPressRequest(BaseModel):
  params: dict[str, Any] = Field(default_factory=dict)


class GenerateRequest(BaseModel):
  provider: str | None = Field(default=None, max_length=64)
  model: str | None = Field(default=None, max_length=128)


class CandidateApproveRequest(BaseModel):
  sha256: str = Field(pattern=r'^[a-f0-9]{64}$')


_CANDIDATE_STATUS = {
  'unknown-candidate': 404,
  'unreadable-candidate': 500,
  'unknown-contract': 404,
  'not-awaiting-review': 409,
  'hash-mismatch': 409,
  'contract-changed': 409,
  'generation-running': 409,
  'invalid-provider': 400,
  'provider-unavailable': 409,
  'invalid-model': 400,
}


def llm_options() -> dict[str, Any]:
  """Provedores e modelos que dá para escolher, com o padrão do chat pré-selecionado."""
  import llm

  catalogue = llm.get_model_catalogue()
  providers = []
  for entry in llm.list_selectable_providers():
    models = llm.PROVIDER_MODELS.get(entry['id'], {})
    providers.append({**entry, 'models': [{'id': key, 'label': label} for key, label in models.items()]})
  return {
    'providers': providers,
    'default': {'provider': catalogue['provider'], 'model': catalogue['current_model']},
  }


def _check_choice(provider: str | None, model: str | None) -> None:
  """Só aceita o que a tela oferece: provedor com chave e modelo da lista dele."""
  if provider is None and model is None:
    return
  options = {entry['id']: entry for entry in llm_options()['providers']}
  entry = options.get(provider or '')
  if entry is None:
    raise CandidateError('invalid-provider', 'Esse provedor não está na lista.')
  if not entry['available']:
    raise CandidateError('provider-unavailable', f"{entry['label']} não tem chave configurada no Nexus Core.")
  if model is not None and entry['models'] and model not in {item['id'] for item in entry['models']}:
    raise CandidateError('invalid-model', 'Esse modelo não é desse provedor.')


def create_candidate_store() -> ActionCandidateStore:
  root = os.getenv('NEXUS_ACTION_ROOT')
  return ActionCandidateStore(Path(root) if root else DEFAULT_ROOT)


def create_action_registry(sio, store: ActionCandidateStore | None = None) -> ActionRegistry:
  async def broadcast(snapshot: dict[str, Any]) -> None:
    await sio.emit('action_package_state', snapshot)

  return ActionRegistry.from_packages(broadcast, store)


def _candidate_error(error: CandidateError) -> JSONResponse:
  return JSONResponse(
    {'status': 'error', 'code': error.code, 'message': error.message},
    status_code=_CANDIDATE_STATUS.get(error.code, 400),
  )


def _not_found(plugin_id: str) -> JSONResponse:
  return JSONResponse(
    {'status': 'error', 'code': 'unknown-plugin', 'message': f"Plugin '{plugin_id}' não está instalado."},
    status_code=404,
  )


def register_action_routes(app: FastAPI, registry: ActionRegistry, sio, ctx,
                           store: ActionCandidateStore | None = None,
                           runner: GenerationRunner | None = None):
  store = store or create_candidate_store()

  async def broadcast_candidate(summary: dict[str, Any]) -> None:
    await sio.emit('action_candidate_state', summary)

  runner = runner or GenerationRunner(store, broadcast_candidate)

  @app.get('/api/actions')
  async def list_action_packages():
    return {'status': 'ok', 'packages': registry.snapshots()}

  # Declaradas antes de /api/actions/{plugin_id} para "candidates" não virar um plugin_id.
  @app.get('/api/actions/candidates')
  async def list_action_candidates():
    return {'status': 'ok', 'candidates': store.list(), 'running': runner.running_run_id}

  @app.get('/api/actions/candidates/{run_id}')
  async def get_action_candidate(run_id: str):
    try:
      return {'status': 'ok', 'candidate': store.detail(run_id)}
    except CandidateError as error:
      return _candidate_error(error)

  @app.post('/api/actions/candidates/{run_id}/approve')
  async def approve_action_candidate(run_id: str, req: CandidateApproveRequest):
    """Só uma pessoa, pelo Desktop: instala o código revisado e troca o que roda."""
    try:
      spec, source, approval = store.approve(run_id, req.sha256)
    except CandidateError as error:
      return _candidate_error(error)
    snapshot = await registry.install(spec, source, approval['backend_sha256'], approval_origin(approval))
    summary = store.summary(store.provenance(run_id))
    await broadcast_candidate(summary)
    return {'status': 'ok', 'candidate': summary, 'snapshot': snapshot}

  @app.post('/api/actions/candidates/{run_id}/reject')
  async def reject_action_candidate(run_id: str):
    try:
      summary = store.reject(run_id)
    except CandidateError as error:
      return _candidate_error(error)
    await broadcast_candidate(summary)
    return {'status': 'ok', 'candidate': summary}

  @app.get('/api/actions/llm-options')
  async def list_llm_options():
    return {'status': 'ok', **llm_options()}

  @app.post('/api/actions/{plugin_id}/generate')
  async def generate_action_candidate(plugin_id: str, req: GenerateRequest | None = None):
    """Pede à IA uma versão nova (chamada real ao LLM). Só começa por pedido explícito."""
    choice = req or GenerateRequest()
    if choice.provider is None and choice.model is None:
      # Sem escolha na tela: o mesmo provedor/modelo do chat (llm_settings), não o do .env.
      default = llm_options()['default']
      choice = GenerateRequest(provider=default['provider'], model=default['model'])
    try:
      _check_choice(choice.provider, choice.model)
      run_id = runner.start(plugin_id, choice.provider, choice.model)
    except CandidateError as error:
      return _candidate_error(error)
    return {'status': 'ok', 'run_id': run_id}

  @app.post('/api/actions/{plugin_id}/use-reference')
  async def use_reference_package(plugin_id: str):
    """Volta ao código escrito por pessoa (desinstala a versão aprovada da IA)."""
    store.uninstall(plugin_id)
    snapshot = await registry.install_reference(plugin_id)
    if snapshot is None:
      return _not_found(plugin_id)
    for summary in store.list():
      if summary['plugin_id'] == plugin_id:
        await broadcast_candidate(summary)
    return {'status': 'ok', 'snapshot': snapshot}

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
