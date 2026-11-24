import base64
import binascii
import copy
import os
from pathlib import Path
import uuid
from typing import Literal
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from package_lifecycle.catalog import read_catalog
from package_lifecycle.repository import PackageRepository, DEFAULT_ROOT

import activity_log
import app_icons
from app_discovery import has_remote_catalog, list_apps, list_catalog
from chat_service import process_chat_request, stream_chat_request
from layout_store import (
  load_layout,
  save_layout,
  load_history,
  peek_redo_layout,
  peek_rollback_layout,
  redo_count,
  redo_layout,
  rollback_layout,
)
from layout_grid import SIZE_DIMENSIONS, layout_structure_signature
from layout_ops import check_duplicate_in, auto_position_widget, apply_layout_operation, GridFullError
from device_activity import device_activity
from device_settings_store import device_settings_payload, update_device_settings
from metrics import log_event, read_metrics, telemetry_scope
from llm import (
    get_model_catalogue,
    list_selectable_providers,
    set_active_provider,
    set_current_model,
)
from user_profile_store import (
    save_profile_state,
    upsert_profile,
    delete_profile,
    set_active,
    get_active_profile,
    get_profile,
    DEFAULT_PROFILE_ID,
)
from profile_theme import with_profile_theme, derive_theme_tokens
from profile_events import broadcast_profile_state
from html_widget_state import preserve_server_widget_states
from layout_latency import register_layout_trace
from nexus_auth import get_current_operator, normalize_operator
from safe_http import validate_layout_urls_syntax
from widget_decisions import begin_widget_decision, complete_widget_decision


async def _apply_layout_locked_with_trace(
  ctx,
  sio,
  layout: dict,
  summary: str = '',
  operation: str = '',
  _skip_history: bool = False,
  expected_layout_signature: str | None = None,
) -> tuple[bool, dict | None]:
  """Aplica layout sob layout_lock e devolve ``(applied, trace)`` sem estado global mutável."""
  if (
    expected_layout_signature is not None
    and layout_structure_signature(ctx.current_layout) != expected_layout_signature
  ):
    return False, None
  layout = preserve_server_widget_states(ctx.current_layout, layout)
  ctx.current_layout = layout
  # O runtime também persiste checkpoints de ticks. Manter a escrita sob o
  # mesmo lock evita disputa pelo arquivo atômico layout.json.tmp.
  save_layout(layout, summary=summary, operation=operation, _skip_history=_skip_history)
  # O broadcast compartilha a ordem do estado: nenhum tick antigo pode ser
  # emitido depois deste layout e fazer os clientes regredirem visualmente.
  # Tema do perfil ativo é injetado só no payload (nunca persistido).
  themed = with_profile_theme(layout, get_active_profile(ctx.user_profile_state))
  trace = register_layout_trace(ctx, operation=operation, widget_count=len(layout.get('widgets', [])))
  await sio.emit('config_update', {'layout': themed, **trace})
  return True, trace


async def _apply_layout_locked(
  ctx,
  sio,
  layout: dict,
  summary: str = '',
  operation: str = '',
  _skip_history: bool = False,
  expected_layout_signature: str | None = None,
) -> bool:
  """Versão de _apply_layout para chamadas que já detêm layout_lock."""
  applied, _ = await _apply_layout_locked_with_trace(
    ctx,
    sio,
    layout,
    summary=summary,
    operation=operation,
    _skip_history=_skip_history,
    expected_layout_signature=expected_layout_signature,
  )
  return applied


async def _apply_layout_with_trace(
  ctx,
  sio,
  layout: dict,
  summary: str = '',
  operation: str = '',
  _skip_history: bool = False,
  expected_layout_signature: str | None = None,
) -> tuple[bool, dict | None]:
  """Persiste o layout no disco e transmite para todos os clientes devolvendo o trace."""
  async with ctx.layout_lock:
    return await _apply_layout_locked_with_trace(
      ctx,
      sio,
      layout,
      summary=summary,
      operation=operation,
      _skip_history=_skip_history,
      expected_layout_signature=expected_layout_signature,
    )


async def _apply_layout(
  ctx,
  sio,
  layout: dict,
  summary: str = '',
  operation: str = '',
  _skip_history: bool = False,
  expected_layout_signature: str | None = None,
) -> bool:
  """Persiste o layout no disco e transmite para todos os clientes."""
  applied, _ = await _apply_layout_with_trace(
    ctx,
    sio,
    layout,
    summary=summary,
    operation=operation,
    _skip_history=_skip_history,
    expected_layout_signature=expected_layout_signature,
  )
  return applied



# Campos de `PUT /api/device/settings` que são escolha da pessoa (e como aparecem no diário).
_DEVICE_SETTING_LABELS = {
  'appearance': 'modo claro/escuro',
  'aura': 'luz de atividade',
  'background': 'fundo',
  'night_dim': 'escurecer à noite',
}


class DeviceSettingsRequest(BaseModel):
  appearance: Literal['follow', 'light', 'dark'] | None = None
  desktop_mode: Literal['light', 'dark'] | None = None
  aura: bool | None = None
  background: Literal['plain', 'aurora', 'dots'] | None = None
  night_dim: bool | None = None

class QuickActionRequest(BaseModel):
  namespace: str
  action: str
  args: dict = {}
  # Tamanho opcional escolhido na UI (galeria) — sobrescreve o default do plugin.
  size: str | None = None


class RemoveWidgetRequest(BaseModel):
  widget_id: str


class ResizeWidgetRequest(BaseModel):
  widget_id: str
  size: str


class MoveWidgetRequest(BaseModel):
  widget_id: str
  grid_column: int
  grid_row: int


class UpdateWidgetConfigRequest(BaseModel):
  widget_id: str
  config: dict


class UpdateConfigRequest(BaseModel):
  version: str = '1.0'
  layout: dict   # estrutura validada em runtime por validate_widget nas camadas inferiores
  expected_layout_signature: str | None = None
  # Metadados opcionais — passados pelo frontend para contextualizar o histórico
  _operation_summary: str = ''
  _operation: str = ''
  skip_history: bool = False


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
  pending_intent_id: str | None = None


class SetModelRequest(BaseModel):
  model_id: str


class SetProviderRequest(BaseModel):
  provider_id: str


class WidgetDecisionRequest(BaseModel):
  decision: Literal['approved', 'rejected']


class UserProfilePayload(BaseModel):
  id: str
  first_name: str = ''
  last_name: str = ''
  birthdate: str = ''
  name: str = ''
  age_range: Literal['child', 'teen', 'adult', 'elderly'] = 'adult'
  visual_needs: Literal['standard', 'low_vision', 'high_contrast'] = 'standard'
  tech_familiarity: Literal['low', 'medium', 'high'] = 'medium'
  interaction_style: Literal['playful', 'balanced', 'minimal'] = 'balanced'
  context: str = ''
  notes: str = ''


class SetActiveProfileRequest(BaseModel):
  id: str


class ProfileThemePreviewRequest(BaseModel):
  """Campos que influenciam o tema determinístico — id/nome não importam no preview."""
  age_range: Literal['child', 'teen', 'adult', 'elderly'] = 'adult'
  visual_needs: Literal['standard', 'low_vision', 'high_contrast'] = 'standard'
  tech_familiarity: Literal['low', 'medium', 'high'] = 'medium'
  interaction_style: Literal['playful', 'balanced', 'minimal'] = 'balanced'


def register_api_routes(app: FastAPI, sio, ctx):
  @app.get('/health')
  async def health():
    """Liveness barato: responde 200 sem tocar em runtime, plugins ou disco.

    Fica sujeito à dependency global de token (main.py): em dev sem
    NEXUS_API_TOKEN sempre passa; em rede, exige X-Nexus-Token como as demais.
    """
    return {'status': 'ok'}

  @app.get('/api/layout')
  async def get_current_layout():
    """Retorna o layout bruto persistido/em memória (sem tema derivado de perfil)."""
    raw = ctx.current_layout if ctx and ctx.current_layout is not None else load_layout()
    layout = copy.deepcopy(raw) if isinstance(raw, dict) else {'columns': 2, 'rows': 4, 'widgets': []}
    return {'status': 'ok', 'layout': layout}

  @app.get('/api/metrics/e2e')
  async def get_e2e_metrics(trace_id: str | None = None, device_sid: str | None = None):
    """Retorna medições Core -> Device até o paint e os devices conectados."""
    recent = list(getattr(ctx, 'recent_e2e_latencies', []) or [])
    devices = sorted(getattr(ctx, 'connected_device_sids', set()) or set())
    if trace_id:
      matches = [
        item for item in recent
        if item.get('trace_id') == trace_id
        and (device_sid is None or item.get('device_sid') == device_sid)
      ]
      return {
        'status': 'ok',
        'scope': 'core_to_device_render_only_no_llm',
        'trace_id': trace_id,
        'connected_devices': devices,
        'connected_device_count': len(devices),
        'measurement': matches[-1] if matches else None,
      }
    return {
      'status': 'ok',
      'scope': 'core_to_device_render_only_no_llm',
      'connected_devices': devices,
      'connected_device_count': len(devices),
      'measurements': recent,
    }

  @app.get("/api/plugins")
  async def plugins_catalog():
    repository = PackageRepository(Path(os.environ.get("NEXUS_LIFECYCLE_ROOT") or DEFAULT_ROOT))
    result = await run_in_threadpool(read_catalog, repository)
    return JSONResponse(result.model_dump(mode="json"),
                        status_code=200 if result.status == "ok" else 503,
                        headers={"Cache-Control": "no-store"})

  @app.get('/api/model')
  async def get_model():
    return get_model_catalogue()

  @app.post('/api/model')
  async def post_model(req: SetModelRequest):
    ok = set_current_model(req.model_id)
    if not ok:
      return {'status': 'error', 'message': f"Modelo '{req.model_id}' não disponível."}
    catalogue = get_model_catalogue()
    activity_log.record('model_changed', 'Modelo de IA alterado', category='system',
                        detail=catalogue['current_label'])
    return {
      'status': 'ok',
      'current_model': req.model_id,
      'label': catalogue['current_label'],
      'provider': catalogue['provider'],
      'provider_label': catalogue['provider_label'],
    }

  @app.get('/api/provider')
  async def get_provider_settings():
    catalogue = get_model_catalogue()
    return {
      'current': catalogue['provider'],
      'current_label': catalogue['provider_label'],
      'current_model': catalogue['current_model'],
      'current_model_label': catalogue['current_label'],
      'providers': list_selectable_providers(),
    }

  @app.post('/api/provider')
  async def post_provider(req: SetProviderRequest):
    if not set_active_provider(req.provider_id):
      return {
        'status': 'error',
        'message': (
          f"Não foi possível ativar '{req.provider_id}'. "
          "Verifique se a API key do provider está configurada no .env do Core."
        ),
      }
    catalogue = get_model_catalogue()
    activity_log.record('provider_changed', 'Provedor de IA alterado', category='system',
                        detail=catalogue['provider_label'])
    return {
      'status': 'ok',
      'provider': catalogue['provider'],
      'provider_label': catalogue['provider_label'],
      'current_model': catalogue['current_model'],
    }

  # ── User profile (perfis adaptativos) ───────────────────────────────────────

  async def _broadcast_profile_state():
    """Persiste + notifica todos os clientes (lógica compartilhada em profile_events)."""
    await broadcast_profile_state(sio, ctx)

  @app.get('/api/user_profile')
  async def get_user_profile():
    return {
      'state': ctx.user_profile_state,
      'active_profile': get_active_profile(ctx.user_profile_state),
    }

  @app.post('/api/user_profile/preview_theme')
  async def post_user_profile_preview_theme(req: ProfileThemePreviewRequest):
    """
    Tokens de tema que ESTE perfil aplicaria no device — fonte única é o
    profile_theme.derive_theme_tokens (mesma função do config_update real).
    Usado pelo preview ao vivo do modal de perfis; não persiste nada.
    Perfil neutro → tokens {} (device fica no tema padrão).
    """
    return {'status': 'ok', 'tokens': derive_theme_tokens(req.model_dump())}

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
    activity_log.record('profile_switched', 'Perfil alterado', category='system',
                        detail=active.get('name') if active else None)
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
    return read_metrics(tail=tail, current_layout=ctx.current_layout)

  # ── Atividade (diário em linguagem humana) ──────────────────────────────────

  @app.get('/api/activity')
  async def get_activity(
    limit: int = 100,
    before: str | None = None,
    category: str | None = None,
    problems: bool = False,
  ):
    """Eventos do mais novo para o mais antigo; `before` pagina para trás."""
    return activity_log.list_events(limit=limit, before=before, category=category, problems_only=problems)

  @app.delete('/api/activity')
  async def delete_activity():
    """Apaga o diário de atividade."""
    activity_log.clear()
    return {'status': 'ok'}

  @app.post('/api/widget-decisions/{proposal_id}')
  async def post_widget_decision(
    proposal_id: str,
    req: WidgetDecisionRequest,
    operator_id: str = Depends(get_current_operator),
  ):
    """Registra a decisão humana e aplica somente a proposta guardada no servidor."""
    operator = normalize_operator(operator_id)
    try:
      uuid.UUID(proposal_id)
    except ValueError:
      raise HTTPException(status_code=404, detail='Proposta não encontrada.')

    state, record = await begin_widget_decision(ctx, proposal_id, req.decision)
    if state == 'missing':
      raise HTTPException(status_code=410, detail='A proposta expirou ou não existe mais.')
    if state == 'conflict':
      raise HTTPException(status_code=409, detail='A proposta já recebeu uma decisão diferente ou está sendo aplicada.')
    if state == 'replay':
      response = record.get('response') or {'status': 'error', 'message': 'Resultado da proposta indisponível.'}
      status_code = int(record.get('http_status') or 500)
      return JSONResponse(status_code=status_code, content=response)

    decision_event_id = uuid.UUID(record['decision_event_id'])
    decision_event = 'widget_approved' if req.decision == 'approved' else 'widget_rejected'
    log_event(
      decision_event,
      telemetry_event_id=decision_event_id,
      correlation_id=record['correlation_id'],
      proposal_id=uuid.UUID(proposal_id),
      decision=req.decision,
      route=record['route'],
      widget_types=record['widget_types'],
      plugin_namespaces=record['plugin_namespaces'],
      requested_operations=record['requested_operations'],
      risk_level=record['risk_level'],
      candidate_ids=[uuid.UUID(value) for value in record['candidate_ids']],
      capabilities=record['capabilities'],
      package_id=None,
      package_version=None,
      package_sha256=None,
      agent_id=None,
      provider_id=None,
      binding_id=None,
      reason_code=None,
      decision_latency_ms=record['decision_latency_ms'],
      operator_id=operator,
    )

    if req.decision == 'rejected':
      activity_log.record(
        'assistant_rejected',
        'Você recusou a proposta do assistente',
        category='assistant',
        actor='user',
        meta={'operator_id': operator, 'proposal_id': proposal_id},
      )
      response = {'status': 'ok', 'proposal_id': proposal_id, 'decision': 'rejected', 'operator_id': operator}
      await complete_widget_decision(ctx, proposal_id, response=response, http_status=200)
      return response

    activity_log.record(
      'assistant_approved',
      'Você aprovou a proposta do assistente',
      category='assistant',
      actor='user',
      meta={'operator_id': operator, 'proposal_id': proposal_id},
    )
    try:
      # A mudança em si foi ideia do assistente; quem aprovou já ficou registrado acima.
      with activity_log.acting_as('assistant'):
        applied = await _apply_layout(
          ctx,
          sio,
          record['layout'],
          summary='Proposta aprovada pelo usuário',
          operation=record['requested_operations'][-1] if record['requested_operations'] else 'manual_approval',
          expected_layout_signature=record['expected_layout_signature'],
        )
    except Exception as exc:
      ctx.logger.exception('Falha ao aplicar proposta aprovada %s', proposal_id)
      log_event(
        'layout_apply_failed',
        correlation_id=record['correlation_id'],
        causation_id=decision_event_id,
        proposal_id=proposal_id,
        operation=record['requested_operations'],
        reason=type(exc).__name__,
      )
      response = {
        'status': 'error',
        'proposal_id': proposal_id,
        'decision': 'approved',
        'message': 'A aprovação foi registrada, mas não foi possível aplicar a proposta.',
      }
      await complete_widget_decision(ctx, proposal_id, response=response, http_status=500)
      return JSONResponse(status_code=500, content=response)

    if not applied:
      log_event(
        'layout_apply_conflict',
        correlation_id=record['correlation_id'],
        causation_id=decision_event_id,
        proposal_id=proposal_id,
        operation=record['requested_operations'],
        reason='stale_layout_signature',
      )
      response = {
        'status': 'error',
        'proposal_id': proposal_id,
        'decision': 'approved',
        'message': 'O painel mudou desde a proposta. Gere a alteração novamente.',
      }
      await complete_widget_decision(ctx, proposal_id, response=response, http_status=409)
      return JSONResponse(status_code=409, content=response)

    log_event(
      'layout_applied',
      correlation_id=record['correlation_id'],
      causation_id=decision_event_id,
      proposal_id=proposal_id,
      widget_count=len(record['layout'].get('widgets', [])),
      operation=record['requested_operations'],
      decision_mode='human_approved',
    )
    response = {
      'status': 'ok',
      'proposal_id': proposal_id,
      'decision': 'approved',
      'operator_id': operator,
      'layout': record['layout'],
    }
    await complete_widget_decision(ctx, proposal_id, response=response, http_status=200)
    return response

  @app.post('/api/update_config')
  async def update_config(payload: UpdateConfigRequest):
    ctx.logger.info('Broadcasting config_update to devices...')
    layout = payload.layout
    try:
      validate_layout_urls_syntax(layout)
    except ValueError as exc:
      raise HTTPException(status_code=400, detail=str(exc)) from exc
    applied, trace = await _apply_layout_with_trace(
      ctx,
      sio,
      layout,
      summary=payload._operation_summary,
      operation=payload._operation,
      _skip_history=payload.skip_history,
      expected_layout_signature=payload.expected_layout_signature,
    )
    if not applied:
      log_event(
        'layout_apply_conflict',
        operation=payload._operation,
        reason='stale_layout_signature',
      )
      raise HTTPException(
        status_code=409,
        detail='O painel mudou desde a proposta. Gere a alteração novamente.',
      )
    log_event('layout_applied',
              widget_count=len(layout.get('widgets', [])))
    return {
      'status': 'ok',
      'message': 'Broadcast sent',
      'trace_id': (trace or {}).get('trace_id'),
      't_server_emit_ms': (trace or {}).get('t_server_emit_ms'),
    }

  @app.get('/api/layout/history')
  async def get_layout_history():
    """Retorna metadados das últimas N operações de layout (sem o layout completo)."""
    entries = load_history()
    return {'count': len(entries), 'redo_count': redo_count(), 'entries': entries}

  @app.post('/api/layout/rollback')
  async def post_layout_rollback(req: RollbackRequest):
    """Desfaz as últimas N operações de layout."""
    steps = max(1, min(req.steps, 20))
    async with device_activity(sio, 'layout'), ctx.layout_lock:
      # A5: valida o layout alvo ANTES de mutar o histórico em disco.
      candidate = peek_rollback_layout(steps)
      if candidate is not None:
        try:
          validate_layout_urls_syntax(candidate)
        except ValueError as exc:
          raise HTTPException(status_code=400, detail=str(exc)) from exc

      restored = rollback_layout(steps)
      if restored is None:
        return {'status': 'error', 'message': f'Histórico insuficiente para desfazer {steps} passo(s).'}
      try:
        validate_layout_urls_syntax(restored)
      except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

      summary_text = 'Última operação desfeita' if steps == 1 else f'Últimas {steps} operações desfeitas'
      await _apply_layout_locked(ctx, sio, restored, summary=summary_text, operation='rollback', _skip_history=True)
    log_event('layout_applied',
              widget_count=len(restored.get('widgets', [])),
              rollback_steps=steps)
    return {'status': 'ok', 'steps_undone': steps, 'layout': restored}

  @app.post('/api/layout/redo')
  async def post_layout_redo():
    """Refaz a última operação desfeita."""
    async with device_activity(sio, 'layout'), ctx.layout_lock:
      # A5: valida o layout alvo ANTES de mutar a pilha de redo/histórico em disco.
      candidate = peek_redo_layout()
      if candidate is not None:
        try:
          validate_layout_urls_syntax(candidate)
        except ValueError as exc:
          raise HTTPException(status_code=400, detail=str(exc)) from exc

      restored = redo_layout()
      if restored is None:
        return {'status': 'error', 'message': 'Não há operação para refazer.'}
      try:
        validate_layout_urls_syntax(restored)
      except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

      await _apply_layout_locked(ctx, sio, restored, summary='Última operação refeita', operation='redo', _skip_history=True)
    log_event('layout_applied', widget_count=len(restored.get('widgets', [])), redo=True)
    return {'status': 'ok', 'layout': restored}

  # ── Device settings ─────────────────────────────────────────────────────────

  @app.get('/api/device/settings')
  async def get_device_settings():
    """Aparência do device e luz de atividade (com o modo já resolvido)."""
    return device_settings_payload()

  @app.put('/api/device/settings')
  async def put_device_settings(req: DeviceSettingsRequest):
    """Atualiza só os campos enviados e avisa o device na hora."""
    patch = req.model_dump(exclude_none=True)
    try:
      settings = update_device_settings(patch)
    except ValueError as error:
      return {'status': 'error', 'message': str(error)}
    # O desktop reporta o próprio modo a cada abertura (`desktop_mode`): não é uma escolha da pessoa.
    changed = [_DEVICE_SETTING_LABELS[key] for key in patch if key in _DEVICE_SETTING_LABELS]
    if changed:
      activity_log.record('device_settings', 'Aparência do dispositivo alterada', category='device',
                          detail=', '.join(changed))
    payload = device_settings_payload(settings)
    await sio.emit('device_settings', payload)
    return {'status': 'ok', **payload}

  # ── Skin library ────────────────────────────────────────────────────────────

  @app.get('/api/skins')
  async def get_skins(widget_type: str | None = None):
    """Lista todas as skins salvas, opcionalmente filtradas por widget_type."""
    from skins_store import list_skins
    return {'skins': list_skins(widget_type)}

  @app.get('/api/skins/status/{widget_id}')
  async def get_widget_skin_status(widget_id: str):
    """Informa se a skin ativa do widget já existe na biblioteca."""
    from layout_store import load_layout
    from skins_store import find_matching_skin
    layout = load_layout() or ctx.current_layout or {'widgets': []}
    widget = next((w for w in layout.get('widgets', []) if w.get('id') == widget_id), None)
    if not widget:
      return {'status': 'error', 'message': 'Widget não encontrado no layout.'}
    html = widget.get('_skin_html', '')
    if not html:
      return {'status': 'ok', 'saved': False, 'skin': None}
    skin = find_matching_skin(widget['type'], html)
    return {'status': 'ok', 'saved': skin is not None, 'skin': skin}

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
    from skins_store import save_skin_once
    from layout_store import load_layout
    layout = load_layout() or ctx.current_layout or {'widgets': []}
    widget = next((w for w in layout.get('widgets', []) if w.get('id') == req.widget_id), None)
    if not widget:
      return {'status': 'error', 'message': 'Widget não encontrado no layout.'}
    html = widget.get('_skin_html', '')
    if not html:
      return {'status': 'error', 'message': 'Widget não possui skin ativa.'}
    description = widget.get('_skin_source_prompt')
    entry, created = save_skin_once(req.name, widget['type'], html, description=description)
    if not created:
      return {
        'status': 'duplicate',
        'skin': entry,
        'message': f"Esta skin já está salva como '{entry['name']}'.",
      }
    activity_log.record('skin_saved', 'Skin salva na biblioteca', category='panel', detail=entry['name'])
    return {'status': 'ok', 'skin': entry, 'message': f"Skin '{entry['name']}' adicionada à biblioteca."}

  @app.delete('/api/skins/{skin_id}')
  async def remove_skin(skin_id: str):
    """Remove uma skin da biblioteca."""
    from skins_store import delete_skin, get_skin
    name = (get_skin(skin_id) or {}).get('name')
    deleted = delete_skin(skin_id)
    if not deleted:
      return {'status': 'error', 'message': 'Skin não encontrada.'}
    activity_log.record('skin_deleted', 'Skin excluída da biblioteca', category='panel', detail=name)
    return {'status': 'ok'}

  @app.post('/api/skins/{skin_id}/apply')
  async def apply_saved_skin(skin_id: str, req: ApplySkinRequest):
    """Aplica uma skin salva a um widget existente no layout."""
    from skins_store import get_skin
    skin = get_skin(skin_id)
    if not skin:
      return {'status': 'error', 'message': 'Skin não encontrada.'}
    async with device_activity(sio, 'skin', req.widget_id), ctx.layout_lock:
      layout = ctx.current_layout or {'widgets': [], 'columns': 2}
      widget = next((w for w in layout.get('widgets', []) if w.get('id') == req.widget_id), None)
      if not widget:
        return {'status': 'error', 'message': 'Widget não encontrado no layout.'}
      if skin['widget_type'] != widget['type']:
        return {
          'status': 'error',
          'message': f"Skin de '{skin['widget_type']}' não pode ser aplicada a widget '{widget['type']}'.",
        }
      result = apply_layout_operation(
        'apply_skin', {'widget_id': req.widget_id, 'skin_html': skin['html']}, layout
      )
      if result['status'] == 'error':
        return result
      updated_layout = result['resulting_layout']['layout']
      await _apply_layout_locked(ctx, sio, updated_layout,
                                 summary=f"Skin '{skin['name']}' aplicada",
                                 operation='apply_skin')
    return {'status': 'ok', 'layout': updated_layout}

  @app.post('/api/skins/clear')
  async def clear_widget_skin(req: ApplySkinRequest):
    """Remove a skin de um widget, voltando ao tema nativo do componente."""
    async with device_activity(sio, 'skin', req.widget_id), ctx.layout_lock:
      layout = ctx.current_layout or {'widgets': [], 'columns': 2}
      widget = next((w for w in layout.get('widgets', []) if w.get('id') == req.widget_id), None)
      if not widget:
        return {'status': 'error', 'message': 'Widget não encontrado no layout.'}
      result = apply_layout_operation('apply_skin', {'widget_id': req.widget_id, 'skin_html': ''}, layout)
      if result['status'] == 'error':
        return result
      updated_layout = result['resulting_layout']['layout']
      await _apply_layout_locked(ctx, sio, updated_layout,
                                 summary='Tema nativo restaurado',
                                 operation='apply_skin')
    return {'status': 'ok', 'layout': updated_layout}

  # ── Quick action ────────────────────────────────────────────────────────────

  @app.post('/api/quick_action')
  async def quick_action(req: QuickActionRequest):
    """Executa um plugin diretamente, sem passar pelo LLM."""
    if req.namespace not in ctx.plugins:
      return {'status': 'error', 'message': f"Plugin '{req.namespace}' não encontrado."}

    if req.size is not None and req.size not in SIZE_DIMENSIONS:
      return {'status': 'error', 'message': f"Tamanho inválido: '{req.size}'."}

    layout_ref = ctx.current_layout or {'columns': 2, 'widgets': []}

    if check_duplicate_in(req.namespace, layout_ref, ctx):
      return {'status': 'duplicate', 'message': f"Já existe um widget de '{req.namespace}' no layout."}

    # Skeleton no device: plugins com I/O externo (ex: weather = geocoding + API)
    # levam segundos — sem isto o device fica "mudo" até o config_update chegar.
    # Sucesso limpa via o próprio config_update; erro limpa via _clear explícito.
    await sio.emit('widget_pending', {'namespace': req.namespace})

    try:
      result = await ctx.plugins[req.namespace].execute(req.action, req.args)
    except Exception as e:
      ctx.logger.exception('quick_action plugin error')
      await sio.emit('widget_pending_clear', {})
      return {'status': 'error', 'message': str(e)}

    if result.get('status') == 'error':
      await sio.emit('widget_pending_clear', {})
      return result

    new_widgets = result.get('widgets') or ([result['widget']] if result.get('widget') else [])
    if not new_widgets:
      await sio.emit('widget_pending_clear', {})
      return {'status': 'error', 'message': 'Plugin não retornou widgets.'}

    async with ctx.layout_lock:
      if ctx.current_layout is None:
        ctx.current_layout = {'columns': 2, 'rows': 4, 'widgets': []}
      # Auto-posiciona numa cópia: grade cheia (4 linhas fixas) não pode deixar
      # o layout meio-aplicado — ou todos os widgets entram, ou nenhum.
      working = copy.deepcopy(ctx.current_layout)
      try:
        for w in new_widgets:
          if req.size:
            w['size'] = req.size
          auto_position_widget(w, working)
          working['widgets'] = working.get('widgets', []) + [w]
      except GridFullError:
        await sio.emit('widget_pending_clear', {})
        return {
          'status': 'error',
          'message': 'A grade está cheia (4 linhas). Remova ou diminua um widget para abrir espaço.',
        }
      ctx.current_layout = working
      updated_layout = ctx.current_layout

    names = ', '.join(str(w.get('label') or w.get('type') or 'widget') for w in new_widgets)
    await _apply_layout(ctx, sio, updated_layout, summary=f'Widget adicionado: {names}', operation='add_widget')

    return {'status': 'success', 'layout': ctx.current_layout}

  @app.post('/api/widget/remove')
  async def remove_widget(req: RemoveWidgetRequest):
    """
    Remove um widget por ação direta do usuário (galeria/UI), sem passar pelo LLM.
    Reusa apply_layout_operation p/ ganhar gravidade do grid + histórico de graça.
    """
    async with ctx.layout_lock:
      layout = ctx.current_layout or {'columns': 2, 'widgets': []}
      result = apply_layout_operation('remove_widget', {'widget_id': req.widget_id}, layout)
      if result['status'] == 'error':
        return result
      updated_layout = result['resulting_layout']['layout']
      await _apply_layout_locked(ctx, sio, updated_layout,
                                 summary=result.get('summary', ''),
                                 operation='remove_widget')
    return {'status': 'ok', 'layout': updated_layout}

  @app.post('/api/widget/resize')
  async def resize_widget(req: ResizeWidgetRequest):
    """Redimensiona um widget por ação direta, reutilizando a operação canônica."""
    if req.size not in SIZE_DIMENSIONS:
      return {'status': 'error', 'message': f"Tamanho inválido: '{req.size}'."}

    async with ctx.layout_lock:
      layout = ctx.current_layout or {'columns': 2, 'rows': 4, 'widgets': []}
      result = apply_layout_operation(
        'reorder_widget',
        {'widget_id': req.widget_id, 'size': req.size},
        layout,
      )
      if result['status'] == 'error':
        return result

      updated_layout = result['resulting_layout']['layout']
      await _apply_layout_locked(ctx, sio, updated_layout,
                                 summary=result.get('summary', ''),
                                 operation='resize_widget')
    return {'status': 'ok', 'layout': updated_layout}

  @app.post('/api/widget/resize/preview')
  async def preview_widget_resize(req: ResizeWidgetRequest):
    """Simula o redimensionamento sem persistir nem transmitir nada.

    O resize real recompacta a grade e recusa o que não cabe; só rodar a mesma
    operação mostra o resultado verdadeiro. A simulação é síncrona (sem await
    entre ler o layout e copiá-lo), então não precisa de `layout_lock`: um hover
    na UI não disputa a trava com ticks e escritas.
    """
    if req.size not in SIZE_DIMENSIONS:
      return {'status': 'error', 'message': f"Tamanho inválido: '{req.size}'."}

    layout = ctx.current_layout or {'columns': 2, 'rows': 4, 'widgets': []}
    result = apply_layout_operation(
      'reorder_widget',
      {'widget_id': req.widget_id, 'size': req.size},
      layout,
    )
    if result['status'] == 'error':
      return result
    return {'status': 'ok', 'layout': result['resulting_layout']['layout']}

  @app.post('/api/widget/move')
  async def move_widget(req: MoveWidgetRequest):
    """Move um widget sem compactar os demais widgets da grade."""
    async with ctx.layout_lock:
      layout = ctx.current_layout or {'columns': 2, 'rows': 4, 'widgets': []}
      result = apply_layout_operation(
        'reorder_widget',
        {
          'widget_id': req.widget_id,
          'gridColumn': req.grid_column,
          'gridRow': req.grid_row,
        },
        layout,
      )
      if result['status'] == 'error':
        return result

      updated_layout = result['resulting_layout']['layout']
      await _apply_layout_locked(ctx, sio, updated_layout,
                                 summary=result.get('summary', ''),
                                 operation='move_widget')
    return {'status': 'ok', 'layout': updated_layout}

  @app.post('/api/widget/config')
  async def update_widget_config(req: UpdateWidgetConfigRequest):
    """Atualiza a configuração de uma instância sem reenviar um layout possivelmente antigo."""
    async with ctx.layout_lock:
      layout = ctx.current_layout or {'columns': 2, 'rows': 4, 'widgets': []}
      result = apply_layout_operation(
        'update_widget',
        {
          'widget_id': req.widget_id,
          'patch': [{'op': 'replace', 'path': '/_config', 'value': req.config}],
        },
        layout,
      )
      if result['status'] == 'error':
        return result

      updated_layout = result['resulting_layout']['layout']
      await _apply_layout_locked(
        ctx,
        sio,
        updated_layout,
        summary=result.get('summary', ''),
        operation='update_widget_config',
      )
    return {'status': 'ok', 'layout': updated_layout}

  @app.get('/api/apps')
  async def get_apps():
    """
    Catálogo de programas instalados (Tier 2, app_discovery): nome + slug. O slug é
    o que o deck usa para pedir o ícone real em /api/app-icons/{slug}. Vazio em
    plataformas sem catálogo (fora de Windows/Linux).
    """
    return {'apps': [{'name': app['name'], 'slug': slug} for slug, app in list_catalog()]}

  @app.get('/api/app-icons/{slug}')
  async def get_app_icon(slug: str):
    """
    Ícone real do app (PNG/SVG) extraído do sistema e cacheado em disco. O desktop
    embute o resultado como data URL no botão do deck, então o device renderiza sem
    rede/auth extra. Slug fora do catálogo → 404 (nenhum caminho é lido por slug).
    """
    if has_remote_catalog():
      icon = await ctx.agent_hub.icon(slug) if ctx.agent_hub else None
      if icon is None:
        raise HTTPException(status_code=404, detail='Ícone indisponível para este app.')
      try:
        content = base64.b64decode(icon['b64'], validate=True)
      except (binascii.Error, ValueError):
        raise HTTPException(status_code=502, detail='Ícone inválido vindo do PC.')
      media_type = icon.get('media_type') if icon.get('media_type') in ('image/png', 'image/svg+xml') else 'image/png'
      return Response(content, media_type=media_type, headers={'Cache-Control': 'public, max-age=86400'})
    resolved = await run_in_threadpool(app_icons.get_icon, slug)
    if resolved is None:
      raise HTTPException(status_code=404, detail='Ícone indisponível para este app.')
    path, media_type = resolved
    return FileResponse(path, media_type=media_type,
                        headers={'Cache-Control': 'public, max-age=86400'})

  @app.post('/api/chat/stream')
  async def stream_chat(req: ChatRequest):
    history_dicts = [msg.model_dump() for msg in req.history]

    async def generate():
      # O device acende a aura enquanto o assistente trabalha (e apaga ao terminar).
      async with device_activity(sio, 'chat'):
        with telemetry_scope():
          async for chunk in stream_chat_request(
            history_dicts,
            ctx,
            pending_intent_id=req.pending_intent_id,
          ):
            yield chunk

    return StreamingResponse(
      generate(),
      media_type='text/event-stream',
      headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'},
    )

  @app.post('/api/chat')
  async def process_chat(req: ChatRequest):
    ctx.logger.info(f'Received LLM chat history with {len(req.history)} messages')
    try:
      history_dicts = [msg.model_dump() for msg in req.history]
      # Telemetria (evento llm_call + trace) é emitida dentro de process_chat_request,
      # ponto único compartilhado com o caminho /api/chat/stream.
      async with device_activity(sio, 'chat'):
        with telemetry_scope():
          return await process_chat_request(
            history_dicts,
            ctx,
            pending_intent_id=req.pending_intent_id,
          )
    except Exception as e:
      ctx.logger.error(f'Failed to process chat: {str(e)}')
      log_event('llm_call', error=str(e))
      return {'error': str(e)}
