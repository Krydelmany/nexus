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
