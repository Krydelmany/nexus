import asyncio
import os
from types import SimpleNamespace

from fastapi import FastAPI

_missing = object()
_original_gemini_api_key = os.environ.get('GEMINI_API_KEY', _missing)
try:
    os.environ.setdefault('GEMINI_API_KEY', 'test-key')
    import api_routes
finally:
    if _original_gemini_api_key is _missing:
        os.environ.pop('GEMINI_API_KEY', None)
    else:
        os.environ['GEMINI_API_KEY'] = _original_gemini_api_key

import skins_store


def _endpoint(app: FastAPI, path: str):
    return next(route.endpoint for route in app.routes if getattr(route, 'path', None) == path)


def _layout():
    return {
        'columns': 4,
        'rows': 4,
        'widgets': [
            {
                'id': 'timer-1',
                'type': 'timer',
                'label': 'Foco',
                'size': 'small',
                'gridColumn': 0,
                'gridRow': 0,
            },
        ],
    }


def test_direct_action_endpoints_exist():
    """Contrato front↔back: a UI chama estes endpoints diretos (widgetStudioApi)."""
    app = FastAPI()
    ctx = SimpleNamespace(current_layout=_layout(), layout_lock=asyncio.Lock())
    api_routes.register_api_routes(app, object(), ctx)

    paths = {getattr(route, 'path', None) for route in app.routes}
    assert {
        '/api/widget/remove',
        '/api/widget/resize',
        '/api/widget/move',
        '/api/widget/config',
    } <= paths


def test_resize_widget_uses_canonical_layout_operation(monkeypatch):
    applied = []

    async def fake_apply(ctx, sio, layout, summary='', operation='', _skip_history=False):
        applied.append((layout, summary, operation))
        ctx.current_layout = layout

    monkeypatch.setattr(api_routes, '_apply_layout_locked', fake_apply)
    app = FastAPI()
    ctx = SimpleNamespace(current_layout=_layout(), layout_lock=asyncio.Lock())
    api_routes.register_api_routes(app, object(), ctx)

    result = asyncio.run(_endpoint(app, '/api/widget/resize')(
        api_routes.ResizeWidgetRequest(widget_id='timer-1', size='medium')
    ))

    assert result['status'] == 'ok'
    assert result['layout']['widgets'][0]['size'] == 'medium'
    assert ctx.current_layout['widgets'][0]['size'] == 'medium'
    assert applied[0][2] == 'resize_widget'


def test_resize_widget_rejects_invalid_size_without_applying(monkeypatch):
    async def should_not_apply(*args, **kwargs):
        raise AssertionError('layout must not be applied')

    monkeypatch.setattr(api_routes, '_apply_layout_locked', should_not_apply)
    app = FastAPI()
    ctx = SimpleNamespace(current_layout=_layout(), layout_lock=asyncio.Lock())
    api_routes.register_api_routes(app, object(), ctx)

    result = asyncio.run(_endpoint(app, '/api/widget/resize')(
        api_routes.ResizeWidgetRequest(widget_id='timer-1', size='gigantic')
    ))

    assert result == {'status': 'error', 'message': "Tamanho inválido: 'gigantic'."}


def test_resize_widget_rejects_unknown_widget(monkeypatch):
    async def should_not_apply(*args, **kwargs):
        raise AssertionError('layout must not be applied')

    monkeypatch.setattr(api_routes, '_apply_layout_locked', should_not_apply)
    app = FastAPI()
    ctx = SimpleNamespace(current_layout=_layout(), layout_lock=asyncio.Lock())
    api_routes.register_api_routes(app, object(), ctx)

    result = asyncio.run(_endpoint(app, '/api/widget/resize')(
        api_routes.ResizeWidgetRequest(widget_id='missing', size='small')
    ))

    assert result['status'] == 'error'
    assert 'não encontrado' in result['message']


def _crowded_layout():
    """Coluna cheia: `hero` ocupa 3 linhas e sobra 1 linha livre para o `small`."""
    return {
        'columns': 4,
        'rows': 4,
        'widgets': [
            {'id': 'hero-1', 'type': 'timer', 'size': 'hero', 'gridColumn': 0, 'gridRow': 0},
            {'id': 'small-1', 'type': 'timer', 'size': 'small', 'gridColumn': 0, 'gridRow': 3},
        ],
    }


def test_resize_preview_endpoint_exists():
    app = FastAPI()
    ctx = SimpleNamespace(current_layout=_layout(), layout_lock=asyncio.Lock())
    api_routes.register_api_routes(app, object(), ctx)

    assert '/api/widget/resize/preview' in {getattr(route, 'path', None) for route in app.routes}


def test_resize_preview_returns_resulting_layout_without_applying_it(monkeypatch):
    async def should_not_apply(*args, **kwargs):
        raise AssertionError('a preview must never persist or broadcast the layout')

    monkeypatch.setattr(api_routes, '_apply_layout_locked', should_not_apply)
    app = FastAPI()
    ctx = SimpleNamespace(current_layout=_crowded_layout(), layout_lock=asyncio.Lock())
    api_routes.register_api_routes(app, object(), ctx)

    result = asyncio.run(_endpoint(app, '/api/widget/resize/preview')(
        api_routes.ResizeWidgetRequest(widget_id='small-1', size='medium')
    ))

    assert result['status'] == 'ok'
    resized = next(w for w in result['layout']['widgets'] if w['id'] == 'small-1')
    assert resized['size'] == 'medium'
    # O layout vivo continua intacto: a prévia trabalha numa cópia.
    live = next(w for w in ctx.current_layout['widgets'] if w['id'] == 'small-1')
    assert live['size'] == 'small'


def test_resize_preview_reports_sizes_that_do_not_fit():
    app = FastAPI()
    ctx = SimpleNamespace(current_layout=_crowded_layout(), layout_lock=asyncio.Lock())
    api_routes.register_api_routes(app, object(), ctx)

    result = asyncio.run(_endpoint(app, '/api/widget/resize/preview')(
        api_routes.ResizeWidgetRequest(widget_id='small-1', size='banner')
    ))

    assert result['status'] == 'error'
    assert 'cabe' in result['message']


def test_resize_preview_rejects_invalid_size_and_unknown_widget():
    app = FastAPI()
    ctx = SimpleNamespace(current_layout=_crowded_layout(), layout_lock=asyncio.Lock())
    api_routes.register_api_routes(app, object(), ctx)
    endpoint = _endpoint(app, '/api/widget/resize/preview')

    invalid = asyncio.run(endpoint(api_routes.ResizeWidgetRequest(widget_id='small-1', size='gigantic')))
    missing = asyncio.run(endpoint(api_routes.ResizeWidgetRequest(widget_id='nope', size='small')))

    assert invalid == {'status': 'error', 'message': "Tamanho inválido: 'gigantic'."}
    assert missing['status'] == 'error'
    assert 'não encontrado' in missing['message']


def test_apply_saved_skin_rejects_cross_type_skin_before_applying(monkeypatch):
    async def should_not_apply(*args, **kwargs):
        raise AssertionError('layout must not be applied')

    monkeypatch.setattr(api_routes, '_apply_layout_locked', should_not_apply)
    monkeypatch.setattr(skins_store, 'get_skin', lambda skin_id: {
        'id': skin_id,
        'name': 'Player neon',
        'widget_type': 'media_player',
        'html': '<div>skin</div>',
    })
    app = FastAPI()
    ctx = SimpleNamespace(current_layout={
        'columns': 4,
        'rows': 4,
        'widgets': [{
            'id': 'buttons-1',
            'type': 'button_grid',
            'label': 'Atalhos',
            'buttons': [],
            'size': 'large',
            'gridColumn': 0,
            'gridRow': 0,
        }],
    }, layout_lock=asyncio.Lock())
    api_routes.register_api_routes(app, object(), ctx)

    result = asyncio.run(_endpoint(app, '/api/skins/{skin_id}/apply')(
        'skin-media', api_routes.ApplySkinRequest(widget_id='buttons-1')
    ))

    assert result == {
        'status': 'error',
        'message': "Skin de 'media_player' não pode ser aplicada a widget 'button_grid'.",
    }


def _layout_with_gap():
    return {
        'columns': 4,
        'rows': 4,
        'widgets': [
            {
                'id': 'timer-1',
                'type': 'timer',
                'label': 'Foco',
                'size': 'small',
                'gridColumn': 0,
                'gridRow': 0,
            },
            {
                'id': 'clock-1',
                'type': 'clock',
                'label': 'Relógio',
                'size': 'medium',
                'gridColumn': 2,
                'gridRow': 0,
            },
        ],
    }


def test_move_widget_uses_canonical_layout_operation(monkeypatch):
    applied = []

    async def fake_apply(ctx, sio, layout, summary='', operation='', _skip_history=False):
        applied.append((layout, summary, operation))
        ctx.current_layout = layout

    monkeypatch.setattr(api_routes, '_apply_layout_locked', fake_apply)
    app = FastAPI()
    ctx = SimpleNamespace(current_layout=_layout_with_gap(), layout_lock=asyncio.Lock())
    api_routes.register_api_routes(app, object(), ctx)

    result = asyncio.run(_endpoint(app, '/api/widget/move')(
        api_routes.MoveWidgetRequest(widget_id='timer-1', grid_column=1, grid_row=0)
    ))

    assert result['status'] == 'ok'
    assert result['layout']['widgets'][0]['gridColumn'] == 1
    assert ctx.current_layout['widgets'][0]['gridColumn'] == 1
    assert applied[0][2] == 'move_widget'


def test_move_widget_rejects_occupied_position_without_applying(monkeypatch):
    async def should_not_apply(*args, **kwargs):
        raise AssertionError('layout must not be applied')

    monkeypatch.setattr(api_routes, '_apply_layout_locked', should_not_apply)
    app = FastAPI()
    ctx = SimpleNamespace(current_layout=_layout_with_gap(), layout_lock=asyncio.Lock())
    api_routes.register_api_routes(app, object(), ctx)

    result = asyncio.run(_endpoint(app, '/api/widget/move')(
        api_routes.MoveWidgetRequest(widget_id='timer-1', grid_column=2, grid_row=0)
    ))

    assert result['status'] == 'error'
    assert 'ocupada' in result['message']


def test_update_widget_config_patches_instance(monkeypatch):
    applied = []

    async def fake_apply(ctx, sio, layout, summary='', operation='', _skip_history=False):
        applied.append((layout, summary, operation))
        ctx.current_layout = layout

    monkeypatch.setattr(api_routes, '_apply_layout_locked', fake_apply)
    app = FastAPI()
    ctx = SimpleNamespace(current_layout=_layout(), layout_lock=asyncio.Lock())
    api_routes.register_api_routes(app, object(), ctx)

    result = asyncio.run(_endpoint(app, '/api/widget/config')(
        api_routes.UpdateWidgetConfigRequest(widget_id='timer-1', config={'duration': 600})
    ))

    assert result['status'] == 'ok'
    assert result['layout']['widgets'][0]['_config'] == {'duration': 600}
    assert ctx.current_layout['widgets'][0]['_config'] == {'duration': 600}
    assert applied[0][2] == 'update_widget_config'


def test_update_widget_config_rejects_unknown_widget(monkeypatch):
    async def should_not_apply(*args, **kwargs):
        raise AssertionError('layout must not be applied')

    monkeypatch.setattr(api_routes, '_apply_layout_locked', should_not_apply)
    app = FastAPI()
    ctx = SimpleNamespace(current_layout=_layout(), layout_lock=asyncio.Lock())
    api_routes.register_api_routes(app, object(), ctx)

    result = asyncio.run(_endpoint(app, '/api/widget/config')(
        api_routes.UpdateWidgetConfigRequest(widget_id='missing', config={'duration': 600})
    ))

    assert result['status'] == 'error'
    assert 'não encontrado' in result['message']
