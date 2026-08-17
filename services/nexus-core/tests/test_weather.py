"""Testes do WeatherPlugin — mapeamento de condição WMO, previsão e widget dedicado."""
import asyncio
from unittest.mock import patch, MagicMock

from plugins.weather import (
    WeatherPlugin,
    _condition_from_code,
    _build_forecast,
    _yesterday_today_max,
    _compute_trend,
)


async def _inline_to_thread(func, /, *args, **kwargs):
    # O sandbox de testes desta versão do Python não encerra o executor padrão
    # após asyncio.to_thread. A unidade aqui valida o plugin, não ThreadPoolExecutor.
    return func(*args, **kwargs)


def _run(coro):
    with patch('plugins.weather.asyncio.to_thread', new=_inline_to_thread):
        return asyncio.run(coro)


def _fake_response(json_data, status_code=200):
    r = MagicMock(status_code=status_code)
    r.raise_for_status = MagicMock()
    r.json = MagicMock(return_value=json_data)
    return r


# ---------------------------------------------------------------------------
# _condition_from_code
# ---------------------------------------------------------------------------

def test_condition_from_code_clear():
    assert _condition_from_code(0) == 'clear'
    assert _condition_from_code(1) == 'clear'


def test_condition_from_code_clouds():
    assert _condition_from_code(2) == 'clouds'
    assert _condition_from_code(3) == 'clouds'


def test_condition_from_code_fog():
    assert _condition_from_code(45) == 'fog'
    assert _condition_from_code(48) == 'fog'


def test_condition_from_code_rain():
    assert _condition_from_code(51) == 'rain'
    assert _condition_from_code(63) == 'rain'
    assert _condition_from_code(80) == 'rain'
    assert _condition_from_code(82) == 'rain'


def test_condition_from_code_snow():
    assert _condition_from_code(71) == 'snow'
    assert _condition_from_code(77) == 'snow'
    assert _condition_from_code(85) == 'snow'


def test_condition_from_code_storm():
    assert _condition_from_code(95) == 'storm'
    assert _condition_from_code(99) == 'storm'


def test_condition_from_code_unknown_or_none_falls_back_to_clouds():
    assert _condition_from_code(None) == 'clouds'
    assert _condition_from_code(9999) == 'clouds'


# ---------------------------------------------------------------------------
# _build_forecast / _yesterday_today_max / _compute_trend
#
# Com past_days=1 na URL, o array daily vem [ontem, hoje, +1, +2, +3] — usado
# em todos os testes abaixo. 2024-01-02 é terça, então:
#   índice 0 = 2024-01-02 (ontem, TER)      índice 3 = 2024-01-05 (SEX)
#   índice 1 = 2024-01-03 (hoje, QUA)       índice 4 = 2024-01-06 (SAB)
#   índice 2 = 2024-01-04 (QUI)
# ---------------------------------------------------------------------------

_SAMPLE_DAILY = {
    'time': ['2024-01-02', '2024-01-03', '2024-01-04', '2024-01-05', '2024-01-06'],
    'temperature_2m_max': [24.0, 25.0, 26.4, 24.2, 27.9],
}


def test_build_forecast_skips_yesterday_and_today_takes_next_three():
    forecast = _build_forecast(_SAMPLE_DAILY)
    assert forecast == [
        {'label': 'QUI', 'temp': 26},
        {'label': 'SEX', 'temp': 24},
        {'label': 'SAB', 'temp': 28},
    ]


def test_build_forecast_handles_missing_or_short_data():
    assert _build_forecast(None) == []
    assert _build_forecast({}) == []
    assert _build_forecast({'time': ['2024-01-02'], 'temperature_2m_max': [20.0]}) == []


def test_yesterday_today_max_reads_first_two_entries():
    assert _yesterday_today_max(_SAMPLE_DAILY) == (24.0, 25.0)


def test_yesterday_today_max_handles_missing_or_short_data():
    assert _yesterday_today_max(None) == (None, None)
    assert _yesterday_today_max({}) == (None, None)
    assert _yesterday_today_max({'temperature_2m_max': [20.0]}) == (20.0, None)


def test_compute_trend_up_down_same():
    assert _compute_trend(20.0, 25.0) == 'up'
    assert _compute_trend(25.0, 20.0) == 'down'
    assert _compute_trend(20.0, 20.2) == 'same'  # dentro do threshold de 0.5°C


def test_compute_trend_missing_data_is_same():
    assert _compute_trend(None, 20.0) == 'same'
    assert _compute_trend(20.0, None) == 'same'


# ---------------------------------------------------------------------------
# execute('get', ...) — widget tem tipo dedicado, condição e previsão
# ---------------------------------------------------------------------------

_GEO_RESPONSE = {
    'results': [{
        'name': 'São Paulo', 'country': 'Brazil', 'population': 12000000,
        'feature_code': 'PPLC', 'latitude': -23.5, 'longitude': -46.6,
    }],
}

_WEATHER_RESPONSE = {
    'current_weather': {'temperature': 24.5, 'weathercode': 0, 'is_day': 1},
    'daily': _SAMPLE_DAILY,
}


def test_execute_get_creates_weather_typed_widget_with_condition_and_forecast():
    plugin = WeatherPlugin()
    with patch('plugins.weather.requests.get', side_effect=[
        _fake_response(_GEO_RESPONSE), _fake_response(_WEATHER_RESPONSE),
    ]):
        result = _run(plugin.execute('get', {'city': 'São Paulo'}))

    assert result['status'] == 'success'
    w = result['widget']
    assert w['type'] == 'weather'
    assert '_source_plugin' not in w
    assert w['city'] == 'São Paulo'
    assert w['value'] == '24.5'
    assert w['unit'] == '°C'
    assert w['condition'] == 'clear'
    assert w['is_day'] is True
    assert w['temp_trend'] == 'up'  # 25.0 (hoje) vs 24.0 (ontem)
    assert w['forecast'] == [
        {'label': 'QUI', 'temp': 26}, {'label': 'SEX', 'temp': 24}, {'label': 'SAB', 'temp': 28},
    ]


def test_execute_get_night_sets_is_day_false():
    plugin = WeatherPlugin()
    night_response = {
        'current_weather': {'temperature': 18.0, 'weathercode': 1, 'is_day': 0},
        'daily': _SAMPLE_DAILY,
    }
    with patch('plugins.weather.requests.get', side_effect=[
        _fake_response(_GEO_RESPONSE), _fake_response(night_response),
    ]):
        result = _run(plugin.execute('get', {'city': 'São Paulo'}))
    assert result['widget']['is_day'] is False


def test_execute_get_city_not_found():
    plugin = WeatherPlugin()
    with patch('plugins.weather.requests.get', return_value=_fake_response({'results': []})):
        result = _run(plugin.execute('get', {'city': 'Cidade Inexistente'}))
    assert result['status'] == 'error'


def test_widget_type_is_weather_dedicated():
    # Antes o plugin retornava None (não era dono de tipo, dependia de
    # _source_plugin) — agora é dono direto do tipo 'weather'.
    assert WeatherPlugin().widget_type == 'weather'


# ---------------------------------------------------------------------------
# on_tick
# ---------------------------------------------------------------------------

def _widget(interval=300, counter=0):
    return {
        'id': 'weather_abc', 'type': 'weather', 'label': 'Temp São Paulo',
        'city': 'São Paulo', 'value': '20.0', 'unit': '°C', 'condition': 'clouds',
        'is_day': True, 'temp_trend': 'same',
        'forecast': [], 'interval': interval, '_tick_counter': counter,
        '_url': 'https://api.open-meteo.com/v1/forecast?...',
    }


def test_on_tick_below_interval_does_not_fetch():
    plugin = WeatherPlugin()
    w = _widget(interval=300, counter=5)
    original = dict(w)
    with patch('plugins.weather.requests.get') as mock_get:
        result = _run(plugin.on_tick(w))
    mock_get.assert_not_called()
    assert w == original  # contrato do runtime: plugin não muta o snapshot recebido
    assert result is not w
    assert result['_tick_counter'] == 6


def test_on_tick_at_interval_updates_condition_and_forecast():
    plugin = WeatherPlugin()
    w = _widget(interval=1, counter=1)  # próximo tick já bate o intervalo
    with patch('plugins.weather.requests.get', return_value=_fake_response(_WEATHER_RESPONSE)):
        result = _run(plugin.on_tick(w))

    assert result['value'] == '24.5'
    assert result['condition'] == 'clear'
    assert result['is_day'] is True
    assert result['temp_trend'] == 'up'
    assert result['forecast'] == [
        {'label': 'QUI', 'temp': 26}, {'label': 'SEX', 'temp': 24}, {'label': 'SAB', 'temp': 28},
    ]
    assert result['_tick_counter'] == 0


def test_on_tick_no_change_still_resets_counter_without_crash():
    plugin = WeatherPlugin()
    unchanged_response = {
        'current_weather': {'temperature': 20.0, 'weathercode': 3, 'is_day': 1},
        'daily': {'time': ['2024-01-01', '2024-01-02'], 'temperature_2m_max': [20.0, 20.0]},
    }
    w = _widget(interval=1, counter=1)
    w['condition'] = 'clouds'
    with patch('plugins.weather.requests.get', return_value=_fake_response(unchanged_response)):
        result = _run(plugin.on_tick(w))
    assert result['value'] == '20.0'
    assert result['condition'] == 'clouds'
    assert result['temp_trend'] == 'same'


def test_on_tick_http_failure_does_not_crash():
    plugin = WeatherPlugin()
    w = _widget(interval=1, counter=1)
    with patch('plugins.weather.requests.get', side_effect=Exception('network down')):
        result = _run(plugin.on_tick(w))
    assert result['value'] == '20.0'  # widget preservado, sem exceção propagada
