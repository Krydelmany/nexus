"""Validation boundary for state produced by sandboxed HTML widgets."""

import copy
import json
import math
from typing import Any


MAX_HTML_WIDGET_STATE_BYTES = 128 * 1024
MAX_HTML_WIDGET_STATE_DEPTH = 12
MAX_HTML_WIDGET_STATE_NODES = 10_000


def validate_html_widget_state(state: object) -> tuple[dict[str, Any], int]:
    """Return a JSON-normalized state object and its encoded size.

    HTML runs in an untrusted iframe. Its state may contain only regular JSON data,
    must use an object at the root, and is deliberately bounded for Raspberry Pi
    memory/disk usage. ``ValueError`` messages are safe to return to the client.
    """
    if not isinstance(state, dict):
        raise ValueError("state deve ser um objeto JSON")

    node_count = 0

    def visit(value: object, depth: int) -> None:
        nonlocal node_count
        node_count += 1
        if node_count > MAX_HTML_WIDGET_STATE_NODES:
            raise ValueError("state contém itens demais")
        if depth > MAX_HTML_WIDGET_STATE_DEPTH:
            raise ValueError("state excede a profundidade máxima")

        if value is None or isinstance(value, (str, bool, int)):
            return
        if isinstance(value, float):
            if not math.isfinite(value):
                raise ValueError("state contém número não finito")
            return
        if isinstance(value, list):
            for item in value:
                visit(item, depth + 1)
            return
        if isinstance(value, dict):
            for key, item in value.items():
                if not isinstance(key, str):
                    raise ValueError("state contém chave que não é texto")
                visit(item, depth + 1)
            return
        raise ValueError(f"state contém tipo não permitido: {type(value).__name__}")

    visit(state, 0)
    try:
        encoded = json.dumps(
            state,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError("state não é JSON válido") from exc

    size_bytes = len(encoded.encode("utf-8"))
    if size_bytes > MAX_HTML_WIDGET_STATE_BYTES:
        raise ValueError(
            f"state excede o limite de {MAX_HTML_WIDGET_STATE_BYTES // 1024} KiB"
        )

    # JSON round-trip strips custom mapping/list subclasses and gives the caller an
    # isolated copy that the original payload cannot mutate after validation.
    normalized = json.loads(encoded)
    return normalized, size_bytes


def preserve_html_widget_states(current_layout: dict | None, incoming_layout: dict) -> dict:
    """Keep server-owned HTML state across structural/config layout updates.

    ``/api/update_config`` receives a whole client snapshot that may be stale. Only the
    dedicated Socket.IO event is allowed to change ``_state``; this merge prevents a
    resize, approval, config edit, rollback, or old desktop snapshot from erasing newer
    interaction data. New widget ids start without persisted state.
    """
    current_states: dict[str, dict[str, Any]] = {}
    for widget in (current_layout or {}).get('widgets', []):
        if widget.get('type') != 'html' or '_state' not in widget:
            continue
        try:
            state, _size = validate_html_widget_state(widget['_state'])
        except ValueError:
            continue
        widget_id = widget.get('id')
        if isinstance(widget_id, str) and widget_id:
            current_states[widget_id] = state

    for widget in incoming_layout.get('widgets', []):
        # _state is server-owned even if a client submits it in a full layout payload.
        widget.pop('_state', None)
        if widget.get('type') != 'html':
            continue
        state = current_states.get(widget.get('id'))
        if state is not None:
            widget['_state'] = copy.deepcopy(state)

    return incoming_layout


_RUNTIME_FIELDS_BY_TYPE: dict[str, frozenset[str]] = {
    'timer': frozenset({'remaining', 'running'}),
    'pomodoro': frozenset({'phase', 'remaining', 'running', 'sessions_completed'}),
    'system_monitor': frozenset({
        'cpu_percent', 'ram_used_mb', 'ram_total_mb', 'net_sent_mb',
        'net_recv_mb', 'disk_used_gb', 'disk_total_gb',
    }),
    'media_player': frozenset({
        'title', 'artist', 'album', 'playing', 'position_s', 'duration_s',
        'volume', 'thumbnail_b64',
    }),
    'weather': frozenset({
        'value', 'condition', 'is_day', 'temp_trend', 'forecast',
        'last_updated', '_tick_counter',
    }),
    'reminder': frozenset({'done', 'due', '_last_reset'}),
    'stopwatch': frozenset({'running', 'elapsed_cs', 'laps'}),
    'battery': frozenset({'present', 'percent', 'plugged', 'time_left_min'}),
}

_RUNTIME_CONFIG_FIELDS_BY_TYPE: dict[str, frozenset[str]] = {
    'timer': frozenset({'mode', 'duration'}),
    'pomodoro': frozenset({
        'work_duration', 'short_break_duration', 'long_break_duration',
        'total_sessions', 'auto_advance',
    }),
    'weather': frozenset({'city', '_url', 'interval'}),
    'reminder': frozenset({'title', 'time'}),
}


def server_runtime_contract(widget: dict) -> tuple[frozenset[str], frozenset[str]]:
    """Campos voláteis do servidor e configuração que reinicia esse estado."""
    widget_type = str(widget.get('type') or '')
    runtime_fields = _RUNTIME_FIELDS_BY_TYPE.get(widget_type, frozenset())
    config_fields = _RUNTIME_CONFIG_FIELDS_BY_TYPE.get(widget_type, frozenset())

    if widget_type == 'stat':
        if widget.get('_source_plugin') == 'ai_dynamic':
            return (
                frozenset({'value', 'unit', '_tick_counter', '_dynamic_error'}),
                frozenset({'_dynamic_code', '_refresh_interval'}),
            )
        return (
            frozenset({'value', 'last_updated', '_tick_counter'}),
            frozenset({'_url', '_json_path', 'interval', 'unit'}),
        )
    if widget_type == 'text' and widget.get('_source_plugin') == 'ai_dynamic':
        return (
            frozenset({'content', '_tick_counter', '_dynamic_error'}),
            frozenset({'_dynamic_code', '_refresh_interval'}),
        )
    return runtime_fields, config_fields


def preserve_server_widget_states(
    current_layout: dict | None,
    incoming_layout: dict,
) -> dict:
    """Mescla estado volátil atual em snapshots estruturais vindos do cliente.

    O chat e o desktop enviam o layout completo depois de uma espera/aprovação.
    Para widgets já existentes e com a mesma configuração operacional, campos
    atualizados pelo tick loop são propriedade do servidor e não podem regredir.
    Uma mudança real de configuração (por exemplo, nova duração do timer) mantém
    os valores calculados pela proposta. Widgets novos também permanecem intactos.
    """
    incoming_layout = preserve_html_widget_states(current_layout, incoming_layout)
    current_by_id = {
        widget.get('id'): widget
        for widget in (current_layout or {}).get('widgets', [])
        if isinstance(widget, dict) and widget.get('id')
    }

    for incoming in incoming_layout.get('widgets', []):
        if not isinstance(incoming, dict):
            continue
        current = current_by_id.get(incoming.get('id'))
        if not current or current.get('type') != incoming.get('type'):
            continue
        runtime_fields, config_fields = server_runtime_contract(current)
        if not runtime_fields:
            continue
        config_changed = any(
            current.get(field) != incoming.get(field)
            for field in config_fields
        )
        if config_changed:
            continue
        for field in runtime_fields:
            if field in current:
                incoming[field] = copy.deepcopy(current[field])
            else:
                incoming.pop(field, None)

    return incoming_layout
