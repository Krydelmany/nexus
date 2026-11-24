"""HTTP routes for action packages (plugins triggered by widget buttons).

Live updates go out as the Socket.IO event ``action_package_state`` with the
host snapshot; the Device mirrors the LED from ``snapshot.circuit.led_on``.

New plugins: ``/proposals`` sends a person's request (in Portuguese) to the LLM,
which drafts the contract: spec, requirement and test scenarios, no code. The
host checks it and it waits until a person approves it by hash; only then does
the plugin exist (progress: ``action_proposal_state``).

New versions: ``/generate`` asks the LLM (cost, explicit request only) and
``/paste`` takes code a person wrote. Either way the host checks it, and it waits
in ``/candidates`` until a person calls ``/approve`` with the sha256 they
reviewed. Progress goes out as ``action_candidate_state``. No chat tool reaches
these routes: the chat's ``/plugin`` only opens the Plugins screen.

One LED: one plugin drives it at a time. Approving a version gives the LED to
that plugin; ``/activate`` hands it over without new code.

Host signals: a plugin whose spec lists ``media`` in ``listens_to`` is told when
the media widget on screen changes to playing, paused or none (see
``media_status``).
"""

import copy
import json
import os
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import activity_log
from action_packages.candidates import DEFAULT_ROOT, ActionCandidateStore, CandidateError
from nexus_auth import get_current_operator, normalize_operator
from action_packages.generation import GenerationRunner
from action_packages.pasted import MAX_PASTED_BYTES
from action_packages.proposal import MAX_REQUEST_CHARS, MIN_REQUEST_CHARS
from action_packages.registry import ActionRegistry, approval_origin
from action_packages.spec import parse_action_spec
from agent_link import OFFLINE_MEDIA_TITLE
from api_routes import _apply_layout_locked
from layout_ops import GridFullError, auto_position_widget
from plugins.media_control.plugin import IDLE_TITLE


class ActionPressRequest(BaseModel):
  params: dict[str, Any] = Field(default_factory=dict)


class GenerateRequest(BaseModel):
  provider: str | None = Field(default=None, max_length=64)
  model: str | None = Field(default=None, max_length=128)


class CandidateApproveRequest(BaseModel):
  sha256: str = Field(pattern=r'^[a-f0-9]{64}$')


class PasteRequest(BaseModel):
  code: str = Field(min_length=1, max_length=MAX_PASTED_BYTES)


class ProposalRequest(BaseModel):
  request: str = Field(max_length=MAX_REQUEST_CHARS)
  provider: str | None = Field(default=None, max_length=64)
  model: str | None = Field(default=None, max_length=128)


_CANDIDATE_STATUS = {
  'unknown-candidate': 404,
  'unknown-proposal': 404,
  'contract-exists': 409,
  'request-too-short': 400,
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


def _json_file(path: Path) -> dict[str, Any]:
  try:
    value = json.loads(path.read_text(encoding='utf-8'))
  except (OSError, ValueError):
    return {}
  return value if isinstance(value, dict) else {}


def contract_summary(folder: Path) -> dict[str, Any] | None:
  """Um contrato como a tela de Plugins mostra: nome, frase, situações e a ficha."""
  raw = (folder / 'plugin-spec.json').read_bytes()
  parsed = parse_action_spec(raw)
  if parsed.status != 'ok':
    return None
  labels = _json_file(folder / 'labels.json')
  approval = _json_file(folder / 'approval.json')
  titles = labels.get('scenario_titles')
  plugin_id = parsed.spec.identity.plugin_id
  return {
    'plugin_id': plugin_id,
    'title': parsed.spec.identity.title,
    'has_reference': ActionRegistry.has_reference(plugin_id),
    # 'proposal': nasceu de um pedido em português que uma pessoa aprovou.
    'origin': 'proposal' if approval else 'shipped',
    'request': approval.get('request') if isinstance(approval.get('request'), str) else None,
    'description': labels.get('summary_pt') if isinstance(labels.get('summary_pt'), str) else None,
    'scenario_titles': {key: value for key, value in titles.items() if isinstance(value, str)}
    if isinstance(titles, dict) else {},
    'spec': json.loads(raw),
  }


def contract_summaries(store: ActionCandidateStore) -> list[dict[str, Any]]:
  """Os plugins que dá para escrever (colando ou pedindo à IA): um por contrato."""
  return [summary for folder in store.contract_folders() if (summary := contract_summary(folder)) is not None]


def create_candidate_store() -> ActionCandidateStore:
  root = os.getenv('NEXUS_ACTION_ROOT')
  return ActionCandidateStore(Path(root) if root else DEFAULT_ROOT)


_NO_MEDIA_TITLES = frozenset({IDLE_TITLE, OFFLINE_MEDIA_TITLE})


def media_status(layout: dict[str, Any] | None) -> str:
  """O widget de mídia da tela reduzido a playing, paused ou none.

  Só o status sai do Core: o plugin nunca vê título nem artista. "none" cobre
  sem widget na tela, sem mídia tocando e PC desconectado.
  """
  widgets = (layout or {}).get('widgets') or []
  media = next((w for w in widgets if isinstance(w, dict) and w.get('type') == 'media_player'), None)
  if media is None or media.get('title') in _NO_MEDIA_TITLES:
    return 'none'
  return 'playing' if media.get('playing') is True else 'paused'


def create_action_registry(sio, store: ActionCandidateStore | None = None, ctx=None) -> ActionRegistry:
  async def broadcast(snapshot: dict[str, Any]) -> None:
    await sio.emit('action_package_state', snapshot)

  sources = {'media': lambda: media_status(ctx.current_layout)} if ctx is not None else None
  return ActionRegistry.from_packages(broadcast, store, sources)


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

  async def broadcast_proposal(summary: dict[str, Any]) -> None:
    await sio.emit('action_proposal_state', summary)

  runner = runner or GenerationRunner(store, broadcast_candidate, proposal_broadcast=broadcast_proposal)

  def resolve_choice(provider: str | None, model: str | None) -> tuple[str | None, str | None]:
    if provider is None and model is None:
      # Sem escolha na tela: o mesmo provedor/modelo do chat (llm_settings), não o do .env.
      default = llm_options()['default']
      provider, model = default['provider'], default['model']
    _check_choice(provider, model)
    return provider, model

  @app.get('/api/actions')
  async def list_action_packages():
    return {'status': 'ok', 'packages': registry.snapshots(), 'contracts': contract_summaries(store)}

  @app.get('/api/actions/proposals')
  async def list_action_proposals():
    return {'status': 'ok', 'proposals': store.list_proposals(), 'running': runner.running_run_id}

  @app.get('/api/actions/proposals/{proposal_id}')
  async def get_action_proposal(proposal_id: str):
    try:
      return {'status': 'ok', 'proposal': store.proposal_detail(proposal_id)}
    except CandidateError as error:
      return _candidate_error(error)

  @app.post('/api/actions/proposals')
  async def create_action_proposal(req: ProposalRequest):
    """Pede à IA a proposta de um plugin novo (chamada real ao LLM). Nada roda: a pessoa aprova antes."""
    try:
      if len(req.request.strip()) < MIN_REQUEST_CHARS:
        raise CandidateError('request-too-short', 'Descreva um pouco mais o que o LED deve fazer.')
      provider, model = resolve_choice(req.provider, req.model)
      proposal_id = runner.start_proposal(req.request, provider, model)
    except CandidateError as error:
      return _candidate_error(error)
    return {'status': 'ok', 'proposal_id': proposal_id}

  @app.post('/api/actions/proposals/{proposal_id}/approve')
  async def approve_action_proposal(
    proposal_id: str,
    req: CandidateApproveRequest,
    operator_id: str = Depends(get_current_operator),
  ):
    """Só uma pessoa, pelo Desktop: a proposta revisada vira um plugin (ainda sem código)."""
    operator = normalize_operator(operator_id)
    try:
      folder = store.approve_proposal(proposal_id, req.sha256, operator_id=operator)
    except CandidateError as error:
      return _candidate_error(error)
    summary = store.proposal_summary(store.proposal(proposal_id))
    activity_log.record(
      'action_proposal_approved',
      'Proposta de plugin aprovada',
      category='system',
      actor='user',
      meta={'operator_id': operator, 'proposal_id': proposal_id},
    )
    await broadcast_proposal(summary)
    return {'status': 'ok', 'proposal': summary, 'contract': contract_summary(folder), 'operator_id': operator}

  @app.post('/api/actions/proposals/{proposal_id}/reject')
  async def reject_action_proposal(
    proposal_id: str,
    operator_id: str = Depends(get_current_operator),
  ):
    operator = normalize_operator(operator_id)
    try:
      summary = store.reject_proposal(proposal_id, operator_id=operator)
    except CandidateError as error:
      return _candidate_error(error)
    activity_log.record(
      'action_proposal_rejected',
      'Proposta de plugin recusada',
      category='system',
      actor='user',
      meta={'operator_id': operator, 'proposal_id': proposal_id},
    )
    await broadcast_proposal(summary)
    return {'status': 'ok', 'proposal': summary, 'operator_id': operator}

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
  async def approve_action_candidate(
    run_id: str,
    req: CandidateApproveRequest,
    operator_id: str = Depends(get_current_operator),
  ):
    """Só uma pessoa, pelo Desktop: instala o código revisado, troca o que roda e dá o LED a ele."""
    operator = normalize_operator(operator_id)
    try:
      spec, source, approval = store.approve(run_id, req.sha256, operator_id=operator)
    except CandidateError as error:
      return _candidate_error(error)
    await registry.install(spec, source, approval['backend_sha256'], approval_origin(approval))
    snapshot = await registry.activate(spec.identity.plugin_id)
    summary = store.summary(store.provenance(run_id))
    activity_log.record(
      'action_candidate_approved',
      'Código de plugin aprovado',
      category='system',
      actor='user',
      meta={'operator_id': operator, 'run_id': run_id, 'plugin_id': spec.identity.plugin_id},
    )
    await broadcast_candidate(summary)
    return {'status': 'ok', 'candidate': summary, 'snapshot': snapshot, 'operator_id': operator}

  @app.post('/api/actions/candidates/{run_id}/reject')
  async def reject_action_candidate(
    run_id: str,
    operator_id: str = Depends(get_current_operator),
  ):
    operator = normalize_operator(operator_id)
    try:
      summary = store.reject(run_id, operator_id=operator)
    except CandidateError as error:
      return _candidate_error(error)
    activity_log.record(
      'action_candidate_rejected',
      'Código de plugin recusado',
      category='system',
      actor='user',
      meta={'operator_id': operator, 'run_id': run_id},
    )
    await broadcast_candidate(summary)
    return {'status': 'ok', 'candidate': summary, 'operator_id': operator}

  @app.get('/api/actions/llm-options')
  async def list_llm_options():
    return {'status': 'ok', **llm_options()}

  @app.post('/api/actions/{plugin_id}/generate')
  async def generate_action_candidate(plugin_id: str, req: GenerateRequest | None = None):
    """Pede à IA uma versão nova (chamada real ao LLM). Só começa por pedido explícito."""
    choice = req or GenerateRequest()
    try:
      provider, model = resolve_choice(choice.provider, choice.model)
      run_id = runner.start(plugin_id, provider, model)
    except CandidateError as error:
      return _candidate_error(error)
    return {'status': 'ok', 'run_id': run_id}

  @app.post('/api/actions/{plugin_id}/paste')
  async def paste_action_code(plugin_id: str, req: PasteRequest):
    """Código que a pessoa escreveu: as mesmas conferências da IA, sem chamar IA nenhuma."""
    try:
      run_id = runner.start_pasted(plugin_id, req.code)
    except CandidateError as error:
      return _candidate_error(error)
    return {'status': 'ok', 'run_id': run_id}

  @app.post('/api/actions/{plugin_id}/activate')
  async def activate_action_package(plugin_id: str):
    """Passa o LED para este plugin; o que estava com ele apaga antes."""
    snapshot = await registry.activate(plugin_id)
    return {'status': 'ok', 'snapshot': snapshot} if snapshot is not None else _not_found(plugin_id)

  @app.post('/api/actions/{plugin_id}/use-reference')
  async def use_reference_package(plugin_id: str):
    """Volta ao código original do Nexus (desinstala a versão aprovada)."""
    if not registry.has_reference(plugin_id):
      return JSONResponse(
        {'status': 'error', 'code': 'no-reference', 'message': 'Esse plugin não tem código original para voltar.'},
        status_code=404,
      )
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
