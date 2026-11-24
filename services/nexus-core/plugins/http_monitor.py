from .base import BasePlugin
import uuid
import re
import time
import requests
import asyncio
from datetime import datetime
from metrics import log_event
from safe_http import (
    RedirectBlockedError,
    UnsafeUrlError,
    safe_get_sync,
    validate_layout_urls_syntax,
    validate_public_url,
    validate_url_syntax,
)


def _resolve_path(data, path: str):
    """
    Navigates a nested JSON object using dot notation with array index support.
    Examples: "bpi.USD.rate", "results[0].price", "data[2].name"
    Returns None on any KeyError/IndexError instead of raising.
    """
    if not path or data is None:
        return None

    # Split on dots, but keep array indices attached to their key
    # e.g. "results[0].price" -> ["results[0]", "price"]
    parts = path.split('.')
    current = data

    for part in parts:
        try:
            # Check for array index pattern like "results[0]"
            match = re.match(r'^(.+?)\[(\d+)\]$', part)
            if match:
                key = match.group(1)
                index = int(match.group(2))
                if key:
                    current = current[key]
                current = current[index]
            elif part.startswith('[') and part.endswith(']'):
                # Pure index like [0]
                index = int(part[1:-1])
                current = current[index]
            else:
                current = current[part]
        except (KeyError, IndexError, TypeError):
            return None

    return current


class HttpMonitorPlugin(BasePlugin):
    @property
    def namespace(self) -> str:
        return 'http_monitor'

    @property
    def widget_type(self) -> str:
        # Handler primário de widgets 'stat' sem _source_plugin definido.
        return 'stat'

    @property
    def is_singleton(self) -> bool:
        # Múltiplos monitores podem coexistir no layout.
        return False

    def get_tool_schema(self) -> dict:
        return {
            "name": "http_monitor_create",
            "description": """Creates a live data monitor widget that fetches data from public REST APIs. 
            
WORKING APIs (use these):
- Weather: https://api.open-meteo.com/v1/forecast?latitude=LAT&longitude=LON&current_weather=true
  Example: Araçatuba (lat=-21.21, lon=-50.43), json_path: 'current_weather.temperature', unit: '°C'
  
- Bitcoin price: https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd
  json_path: 'bitcoin.usd', unit: 'USD'
  
- Exchange rate: https://api.exchangerate-api.com/v4/latest/USD
  json_path: 'rates.BRL', unit: 'BRL'

BLOCKED APIs (do NOT use): wttr.in, openweathermap.org, api.coindesk.com""",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "url": {
                        "type": "STRING",
                        "description": "The public REST API URL to fetch data from (e.g. 'https://api.coindesk.com/v1/bpi/currentprice.json')"
                    },
                    "json_path": {
                        "type": "STRING",
                        "description": "Dot notation path to extract the value from the JSON response (e.g. 'bpi.USD.rate', 'data[0].price')"
                    },
                    "label": {
                        "type": "STRING",
                        "description": "Display label for the widget (e.g. 'Bitcoin (USD)', 'Temperatura SP')"
                    },
                    "interval": {
                        "type": "INTEGER",
                        "description": "Update interval in seconds (minimum 30, default 60)"
                    },
                    "unit": {
                        "type": "STRING",
                        "description": "Optional unit of measurement displayed next to the value (e.g. 'USD', '°C', '%')"
                    }
                },
                "required": ["url", "json_path", "label"]
            }
        }

    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info('HttpMonitorPlugin executing -> Action: %s | Args: %s', action, args)

        if action == 'create':
            url = args.get('url')
            json_path = args.get('json_path')
            label = args.get('label', 'Monitor web')
            interval = max(args.get('interval', 60), 30)  # Minimum 30s
            unit = args.get('unit', '')

            if not url or not json_path:
                return {"status": "error", "message": "URL and json_path are required."}

            # Guard: detect auth placeholders in URL
            blocked_patterns = ['YOUR_API_KEY', '{API_KEY}', 'api_key=YOUR', 'appid=YOUR', '{token}', '{key}']
            for pattern in blocked_patterns:
                if pattern in url or pattern.lower() in url.lower():
                    self.logger.warning('Blocked URL with auth placeholder: %s', url)
                    return {
                        "status": "error",
                        "message": f"Esta API requer autenticação ({pattern} detectado na URL). Use apenas APIs públicas sem chave."
                    }

            # Guard: block known dead/broken APIs
            dead_apis = {
                'api.coindesk.com': 'Experimente: https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd com json_path "bitcoin.usd"',
                'openweathermap.org': 'Experimente Open-Meteo (sem API key): https://api.open-meteo.com/v1/forecast?latitude=-21.21&longitude=-50.43&current_weather=true com json_path "current_weather.temperature"',
                'wttr.in': 'Experimente Open-Meteo: https://api.open-meteo.com/v1/forecast?latitude=-21.21&longitude=-50.43&current_weather=true com json_path "current_weather.temperature"'
            }
            
            for dead_domain, suggestion in dead_apis.items():
                if dead_domain in url:
                    self.logger.warning('Blocked dead API: %s', url)
                    return {
                        "status": "error",
                        "message": f"A API '{dead_domain}' não funciona mais. {suggestion}"
                    }

            # Pre-flight check: valida SSRF/DNS (em thread com timeout) e proíbe redirects
            try:
                test_response = await asyncio.to_thread(
                    safe_get_sync, url, timeout=8, requester=requests.get
                )
                test_response.raise_for_status()
                test_data = test_response.json()
                test_value = _resolve_path(test_data, json_path)
                if test_value is None:
                    self.logger.warning("Pre-flight: json_path '%s' returned None for %s", json_path, url)
                    
                    # Mostra a estrutura real para debugging
                    import json as json_lib
                    actual_structure = json_lib.dumps(test_data, indent=2, ensure_ascii=False)[:500]
                    self.logger.info('Estrutura real da API (primeiros 500 chars):\n%s', actual_structure)
                    
                    return {
                        "status": "error",
                        "message": f"O caminho '{json_path}' não encontrou dados na resposta da API. Tente um caminho diferente ou use outra API pública de clima como 'https://api.open-meteo.com/v1/forecast?latitude=-21.21&longitude=-50.43&current_weather=true' com json_path 'current_weather.temperature'."
                    }
                initial_value = str(test_value)
            except RedirectBlockedError as e:
                self.logger.warning('Blocked HTTP redirect during pre-flight for %s: %s', url, e)
                return {
                    "status": "error",
                    "message": "Redirecionamentos HTTP não são permitidos no Monitor HTTP por segurança."
                }
            except UnsafeUrlError as e:
                self.logger.warning('Blocked unsafe HTTP monitor URL (%s): %s', url, e)
                return {"status": "error", "message": str(e)}
            except requests.exceptions.RequestException as e:
                self.logger.warning(f"Pre-flight failed for {url}: {str(e)}")
                return {
                    "status": "error",
                    "message": f"A URL não respondeu corretamente: {str(e)[:100]}. Verifique se é uma API pública válida."
                }

            widget_id = f"http_monitor_{str(uuid.uuid4())[:8]}"

            widget = {
                "type": "stat",
                "id": widget_id,
                "label": label,
                "value": initial_value,
                "unit": unit,
                "last_updated": datetime.now().strftime('%H:%M:%S'),
                "interval": interval,
                "_tick_counter": 0,
                "_url": url,
                "_json_path": json_path
            }

            self.logger.info(
                'Widget criado id=%s label=%r url=%s json_path=%s interval_s=%s value=%s',
                widget['id'], label, url, json_path, interval, initial_value,
            )
            return {"status": "success", "widget": widget}

        else:
            self.logger.warning("HttpMonitorPlugin: Unknown action '%s'", action)
            return {"status": "error", "message": f"Unknown action '{action}' in namespace '{self.namespace}'"}

    async def on_tick(self, widget_state: dict) -> dict:
        """
        Fetches data from the configured URL at the configured interval.
        Uses asyncio.to_thread to avoid blocking the event loop.
        """
        new_state = widget_state.copy()
        interval = new_state.get('interval', 60)
        tick_counter = new_state.get('_tick_counter', 0)

        # Only fetch on the correct interval (tick_loop runs every 1s)
        tick_counter += 1
        new_state['_tick_counter'] = tick_counter

        if tick_counter < interval and new_state.get('value', '--') != '--':
            # O runtime aplica bookkeeping interno sem transmitir ao device. Antes
            # retornávamos o objeto original e o contador nunca avançava, então o
            # monitor podia deixar de atualizar para sempre após o pre-flight.
            return new_state

        # Reset counter
        new_state['_tick_counter'] = 0

        url = new_state.get('_url')
        json_path = new_state.get('_json_path')

        if not url or not json_path:
            new_state['value'] = 'Config inválida'
            return new_state

        try:
            # Run DNS validation + blocking HTTP request in a thread (no redirects)
            _t0 = time.perf_counter()
            response = await asyncio.to_thread(
                safe_get_sync, url, timeout=10, requester=requests.get
            )
            t_response_ms = int((time.perf_counter() - _t0) * 1000)
            response.raise_for_status()
            data = response.json()

            log_event('api_health', url=url, status_code=response.status_code,
                      t_response_ms=t_response_ms, success=True)

            value = _resolve_path(data, json_path)

            if value is not None:
                new_state['value'] = str(value)
                new_state['last_updated'] = datetime.now().strftime('%H:%M:%S')
            else:
                new_state['value'] = 'Dado não encontrado'
                new_state['last_updated'] = datetime.now().strftime('%H:%M:%S')

        except RedirectBlockedError as e:
            self.logger.warning('HTTP Monitor blocked redirect for %s: %s', url, e)
            log_event('api_health', url=str(url), t_response_ms=0, success=False, error='redirect_blocked')
            new_state['value'] = 'Redirect bloqueado'
            new_state['last_updated'] = datetime.now().strftime('%H:%M:%S')
        except UnsafeUrlError as e:
            self.logger.warning('HTTP Monitor blocked unsafe URL on refresh (%s): %s', url, e)
            log_event('api_health', url=str(url), t_response_ms=0, success=False, error='ssrf_blocked')
            new_state['value'] = 'URL bloqueada'
            new_state['last_updated'] = datetime.now().strftime('%H:%M:%S')
        except requests.exceptions.Timeout:
            self.logger.warning('HTTP Monitor timeout for %s', url)
            log_event('api_health', url=url, t_response_ms=10000, success=False, error='timeout')
            new_state['value'] = 'Timeout'
            new_state['last_updated'] = datetime.now().strftime('%H:%M:%S')
        except requests.exceptions.RequestException as e:
            self.logger.warning(f"HTTP Monitor request failed for {url}: {str(e)}")
            log_event('api_health', url=url, t_response_ms=0, success=False, error=str(e)[:80])
            new_state['value'] = 'Erro ao carregar'
            new_state['last_updated'] = datetime.now().strftime('%H:%M:%S')
        except Exception as e:
            self.logger.error(f"HTTP Monitor unexpected error: {str(e)}")
            new_state['value'] = 'Erro inesperado'
            new_state['last_updated'] = datetime.now().strftime('%H:%M:%S')

        return new_state
