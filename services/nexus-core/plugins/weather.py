from .base import BasePlugin
import uuid
import time
import requests
import asyncio
import urllib.parse
from datetime import datetime
from metrics import log_event
from safe_http import RedirectBlockedError, UnsafeUrlError, safe_get_sync

# WMO weather code (retornado por current_weather.weathercode e daily.weathercode
# do Open-Meteo) → categoria visual. Cobre as faixas documentadas em
# https://open-meteo.com/en/docs — grupos por família de fenômeno.
_CONDITION_RANGES: list[tuple[range, str]] = [
    (range(0, 2), 'clear'),        # 0 céu limpo, 1 principalmente limpo
    (range(2, 4), 'clouds'),       # 2 parcialmente nublado, 3 encoberto
    (range(45, 49), 'fog'),        # 45, 48 neblina
    (range(51, 68), 'rain'),       # 51-57 garoa, 61-67 chuva
    (range(71, 78), 'snow'),       # 71-77 neve
    (range(80, 83), 'rain'),       # 80-82 pancadas de chuva
    (range(85, 87), 'snow'),       # 85-86 pancadas de neve
    (range(95, 100), 'storm'),     # 95-99 trovoada
]

_WEEKDAY_PT = ['SEG', 'TER', 'QUA', 'QUI', 'SEX', 'SAB', 'DOM']


def _condition_from_code(code: int | None) -> str:
    """Mapeia um WMO weathercode para uma categoria visual (clear/clouds/fog/rain/snow/storm).

    Código desconhecido/ausente → 'clouds' (fallback neutro, nunca quebra o widget).
    """
    if code is None:
        return 'clouds'
    for rng, condition in _CONDITION_RANGES:
        if code in rng:
            return condition
    return 'clouds'


def _build_forecast(daily: dict | None) -> list[dict]:
    """Extrai os próximos 3 dias de daily.time/temperature_2m_max em [{label, temp}].

    Com `past_days=1` na URL, o array vem [ontem, hoje, +1, +2, +3] — pulamos os
    2 primeiros (ontem e hoje, usados por `_yesterday_today_max`) e pegamos os 3
    seguintes. Lista malformada/curta → retorna o que der (nunca levanta exceção).
    """
    if not isinstance(daily, dict):
        return []
    times = daily.get('time') or []
    temps = daily.get('temperature_2m_max') or []
    out = []
    for date_str, temp in list(zip(times, temps))[2:5]:
        try:
            weekday = datetime.strptime(date_str, '%Y-%m-%d').weekday()
            label = _WEEKDAY_PT[weekday]
        except ValueError:
            label = '?'
        out.append({'label': label, 'temp': round(temp)})
    return out


def _yesterday_today_max(daily: dict | None) -> tuple[float | None, float | None]:
    """Com `past_days=1`, daily.temperature_2m_max[0] é ontem e [1] é hoje."""
    if not isinstance(daily, dict):
        return None, None
    temps = daily.get('temperature_2m_max') or []
    yesterday = temps[0] if len(temps) > 0 else None
    today = temps[1] if len(temps) > 1 else None
    return yesterday, today


_TREND_THRESHOLD_C = 0.5


def _compute_trend(yesterday_max: float | None, today_max: float | None) -> str:
    """Compara o máximo de hoje com o de ontem → 'up'|'down'|'same'.

    Threshold de 0.5°C evita marcar como "diferente" só por ruído de
    arredondamento. Dado ausente (API não devolveu ontem) → 'same' (neutro).
    """
    if yesterday_max is None or today_max is None:
        return 'same'
    delta = today_max - yesterday_max
    if delta > _TREND_THRESHOLD_C:
        return 'up'
    if delta < -_TREND_THRESHOLD_C:
        return 'down'
    return 'same'


def _rank_locations(results: list[dict]) -> list[dict]:
    """Prioriza capitais/cidades grandes e depois população, preservando o fallback."""
    major_cities = [
        result for result in results
        if result.get('population', 0) > 100000 or result.get('feature_code') == 'PPLC'
    ]
    candidates = major_cities or results
    return sorted(candidates, key=lambda result: result.get('population', 0), reverse=True)


def _fetch_weather_payload(city: str) -> tuple[dict, dict | None, str | None]:
    """Executa geocoding + previsão no mesmo worker de I/O."""
    geocode_url = (
        'https://geocoding-api.open-meteo.com/v1/search?'
        f'name={urllib.parse.quote(city)}&count=10&language=pt&format=json'
    )
    geo_response = safe_get_sync(geocode_url, timeout=5, requester=requests.get)
    geo_response.raise_for_status()
    geo_data = geo_response.json()
    if not geo_data.get('results'):
        return geo_data, None, None

    selected = _rank_locations(geo_data['results'])[0]
    weather_url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={selected['latitude']}"
        f"&longitude={selected['longitude']}&current_weather=true"
        '&daily=temperature_2m_max&timezone=auto&forecast_days=4&past_days=1'
    )
    weather_response = safe_get_sync(weather_url, timeout=5, requester=requests.get)
    weather_response.raise_for_status()
    return geo_data, weather_response.json(), weather_url


class WeatherPlugin(BasePlugin):
    """
    Plugin dedicado para clima que usa Open-Meteo com geocoding automático.
    Simplifica para o LLM - ele só precisa passar o nome da cidade.

    Gera widgets `type: 'weather'` (tipo próprio, não mais 'stat' genérico) —
    guarda condição (WMO weathercode mapeado) e previsão de 3 dias, usados pelo
    componente do device pra escolher cor/ícone/animação reais.
    """

    @property
    def namespace(self) -> str:
        return 'weather'

    @property
    def widget_type(self) -> str | None:
        # Dono direto do tipo 'weather' — dispensa o hack _source_plugin que era
        # necessário quando o clima usava o tipo 'stat' (cujo dono é http_monitor).
        return 'weather'

    @property
    def is_singleton(self) -> bool:
        # Múltiplas cidades podem coexistir no layout.
        return False

    def get_tool_schema(self) -> dict:
        return {
            "name": "weather_get",
            "description": "Obtém o clima atual (temperatura, condição) e previsão de 3 dias de qualquer cidade do mundo. Use quando o usuário pedir tempo/clima/temperatura de uma cidade. Funciona com qualquer cidade, não precisa saber coordenadas.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "city": {
                        "type": "STRING",
                        "description": "Nome da cidade (ex: 'Araçatuba', 'São Paulo', 'Tokyo', 'New York')"
                    },
                    "label": {
                        "type": "STRING",
                        "description": "Label opcional para o widget (padrão: 'Temp {cidade}')"
                    }
                },
                "required": ["city"]
            }
        }

    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info('WeatherPlugin executing -> Action: %s | Args: %s', action, args)

        if action == 'get':
            city = args.get('city')
            label = args.get('label')

            if not city:
                return {"status": "error", "message": "Nome da cidade é obrigatório."}

            try:
                # 1. Geocoding: cidade → coordenadas
                self.logger.info("Buscando coordenadas de '%s'...", city)
                geo_data, weather_data, weather_url = await asyncio.to_thread(
                    _fetch_weather_payload, city,
                )

                if not geo_data.get('results'):
                    return {
                        "status": "error",
                        "message": f"Cidade '{city}' não encontrada. Verifique o nome e tente novamente."
                    }

                results = geo_data['results']
                results_sorted = _rank_locations(results)
                result = results_sorted[0]

                lat = result['latitude']
                lon = result['longitude']
                city_name = result['name']
                country = result.get('country', '')
                population = result.get('population', 0)
                feature = result.get('feature_code', 'N/A')

                self.logger.info(
                    f"Selecionado: {city_name}, {country} ({lat}, {lon}) - "
                    f"Pop: {population:,} [{feature}]"
                )

                # Log alternativas descartadas para debug
                if len(results_sorted) > 1:
                    self.logger.debug('Alternativas consideradas:')
                    for alt in results_sorted[1:4]:
                        alt_pop = alt.get('population', 0)
                        alt_feat = alt.get('feature_code', 'N/A')
                        self.logger.debug(f"  • {alt['name']}, {alt.get('country')} - Pop: {alt_pop:,} [{alt_feat}]")

                current = weather_data['current_weather']
                temp = current['temperature']
                condition = _condition_from_code(current.get('weathercode'))
                is_day = bool(current.get('is_day', 1))
                daily = weather_data.get('daily')
                forecast = _build_forecast(daily)
                yesterday_max, today_max = _yesterday_today_max(daily)
                trend = _compute_trend(yesterday_max, today_max)

                # 3. Cria widget weather
                widget_id = f"weather_{str(uuid.uuid4())[:8]}"
                # Adiciona país no label para desambiguação
                display_label = label or f"Temp {city_name}, {country}"

                widget = {
                    "type": "weather",
                    "id": widget_id,
                    "label": display_label,
                    "city": city_name,
                    "value": str(temp),
                    "unit": "°C",
                    "condition": condition,
                    "is_day": is_day,
                    "temp_trend": trend,
                    "forecast": forecast,
                    "last_updated": datetime.now().strftime('%H:%M:%S'),
                    "interval": 300,  # Atualiza a cada 5 minutos
                    "_tick_counter": 0,
                    "_url": weather_url,
                }

                self.logger.info(
                    f"Widget criado id={widget['id']} city={city_name} temp_c={temp} "
                    f"condition={condition} period={'dia' if is_day else 'noite'} trend={trend}"
                )
                return {"status": "success", "widget": widget}

            except UnsafeUrlError as e:
                self.logger.warning('WeatherPlugin bloqueou URL insegura: %s', e)
                return {"status": "error", "message": str(e)}
            except requests.exceptions.RequestException as e:
                self.logger.error(f"Erro ao buscar clima: {str(e)}")
                return {
                    "status": "error",
                    "message": f"Erro ao conectar com serviço de clima: {str(e)[:100]}"
                }
            except (KeyError, IndexError) as e:
                self.logger.error(f"Erro ao parsear resposta: {str(e)}")
                return {
                    "status": "error",
                    "message": "Dados de clima não disponíveis para esta cidade."
                }

        return {"status": "error", "message": f"Ação '{action}' desconhecida."}

    async def on_tick(self, widget: dict) -> dict:
        """
        Atualiza temperatura, condição e previsão a cada intervalo configurado.
        """
        new_widget = dict(widget)
        new_widget['_tick_counter'] = widget.get('_tick_counter', 0) + 1
        interval = new_widget.get('interval', 300)

        # Só atualiza no intervalo correto
        if new_widget['_tick_counter'] < interval:
            return new_widget

        # Reseta contador
        new_widget['_tick_counter'] = 0

        url = new_widget.get('_url')
        if not url:
            return new_widget

        try:
            _t0 = time.perf_counter()
            response = await asyncio.to_thread(
                safe_get_sync, url, timeout=5, requester=requests.get
            )
            t_response_ms = int((time.perf_counter() - _t0) * 1000)
            response.raise_for_status()
            data = response.json()

            log_event('api_health', url=url, status_code=response.status_code,
                      t_response_ms=t_response_ms, success=True)

            current = data['current_weather']
            new_value = str(current['temperature'])
            new_condition = _condition_from_code(current.get('weathercode'))
            new_is_day = bool(current.get('is_day', 1))
            daily = data.get('daily')
            new_forecast = _build_forecast(daily)
            yesterday_max, today_max = _yesterday_today_max(daily)
            new_trend = _compute_trend(yesterday_max, today_max)

            changed = (
                new_value != new_widget.get('value')
                or new_condition != new_widget.get('condition')
                or new_is_day != new_widget.get('is_day')
                or new_trend != new_widget.get('temp_trend')
                or new_forecast != new_widget.get('forecast')
            )
            if changed:
                new_widget['value'] = new_value
                new_widget['condition'] = new_condition
                new_widget['is_day'] = new_is_day
                new_widget['temp_trend'] = new_trend
                new_widget['forecast'] = new_forecast
                new_widget['last_updated'] = datetime.now().strftime('%H:%M:%S')
                self.logger.info('Weather widget %s updated: %s°C (%s)', new_widget['id'], new_value, new_condition)
        except RedirectBlockedError as e:
            self.logger.warning('WeatherPlugin bloqueou redirect em %s: %s', url, e)
            log_event('api_health', url=str(url), t_response_ms=0, success=False, error='redirect_blocked')
        except UnsafeUrlError as e:
            self.logger.warning('WeatherPlugin bloqueou URL insegura em %s: %s', url, e)
            log_event('api_health', url=str(url), t_response_ms=0, success=False, error='ssrf_blocked')
        except Exception as e:
            self.logger.warning(f"Falha ao atualizar weather widget: {str(e)}")
            log_event('api_health', url=url or 'unknown', t_response_ms=0, success=False, error=str(e)[:80])

        return new_widget
