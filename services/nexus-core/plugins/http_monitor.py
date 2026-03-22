from .base import BasePlugin
import uuid
import re
import requests
import asyncio
from datetime import datetime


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
    def __init__(self):
        super().__init__()
        self.push_notification_callback = None  # Injetado pelo main.py

    @property
    def namespace(self) -> str:
        return 'http_monitor'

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
                    },
                    "threshold_min": {
                        "type": "NUMBER",
                        "description": "Optional minimum threshold - triggers notification if value goes below"
                    },
                    "threshold_max": {
                        "type": "NUMBER",
                        "description": "Optional maximum threshold - triggers notification if value goes above"
                    }
                },
                "required": ["url", "json_path", "label"]
            }
        }

    async def execute(self, action: str, args: dict) -> dict:
        self.logger.info(f"HttpMonitorPlugin executing -> Action: {action} | Args: {args}")

        if action == 'create':
            url = args.get('url')
            json_path = args.get('json_path')
            label = args.get('label', 'HTTP Monitor')
            interval = max(args.get('interval', 60), 30)  # Minimum 30s
            unit = args.get('unit', '')
            threshold_min = args.get('threshold_min')
            threshold_max = args.get('threshold_max')

            if not url or not json_path:
                return {"status": "error", "message": "URL and json_path are required."}

            # Guard: detect auth placeholders in URL
            blocked_patterns = ['YOUR_API_KEY', '{API_KEY}', 'api_key=YOUR', 'appid=YOUR', '{token}', '{key}']
            for pattern in blocked_patterns:
                if pattern in url or pattern.lower() in url.lower():
                    self.logger.warning(f"Blocked URL with auth placeholder: {url}")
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
                    self.logger.warning(f"Blocked dead API: {url}")
                    return {
                        "status": "error",
                        "message": f"A API '{dead_domain}' não funciona mais. {suggestion}"
                    }

            # Pre-flight check: test if the URL actually works
            try:
                test_response = await asyncio.to_thread(requests.get, url, timeout=8)
                test_response.raise_for_status()
                test_data = test_response.json()
                test_value = _resolve_path(test_data, json_path)
                if test_value is None:
                    self.logger.warning(f"Pre-flight: json_path '{json_path}' returned None for {url}")
                    
                    # Mostra a estrutura real para debugging
                    import json as json_lib
                    actual_structure = json_lib.dumps(test_data, indent=2, ensure_ascii=False)[:500]
                    self.logger.info(f"Estrutura real da API (primeiros 500 chars):\n{actual_structure}")
                    
                    return {
                        "status": "error",
                        "message": f"O caminho '{json_path}' não encontrou dados na resposta da API. Tente um caminho diferente ou use outra API pública de clima como 'https://api.open-meteo.com/v1/forecast?latitude=-21.21&longitude=-50.43&current_weather=true' com json_path 'current_weather.temperature'."
                    }
                initial_value = str(test_value)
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
                "_json_path": json_path,
                "_threshold_min": threshold_min,
                "_threshold_max": threshold_max,
                "_threshold_notified": False  # Flag para evitar notificações repetidas
            }

            self.logger.info(f"[HTTP MONITOR CREATED]: {label} -> {url} @ {json_path} every {interval}s (pre-flight value: {initial_value})")
            return {"status": "success", "widget": widget}

        else:
            self.logger.warning(f"HttpMonitorPlugin: Unknown action '{action}'")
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
            # Not time to fetch yet, and we already have a value
            return widget_state  # Return SAME object to signal no change

        # Reset counter
        new_state['_tick_counter'] = 0

        url = new_state.get('_url')
        json_path = new_state.get('_json_path')

        if not url or not json_path:
            new_state['value'] = 'Config inválida'
            return new_state

        try:
            # Run the blocking HTTP request in a thread to not block asyncio
            response = await asyncio.to_thread(
                requests.get, url, timeout=10
            )
            response.raise_for_status()
            data = response.json()

            value = _resolve_path(data, json_path)

            if value is not None:
                new_state['value'] = str(value)
                new_state['last_updated'] = datetime.now().strftime('%H:%M:%S')

                # Verifica threshold e dispara notificação
                threshold_min = new_state.get('_threshold_min')
                threshold_max = new_state.get('_threshold_max')
                threshold_notified = new_state.get('_threshold_notified', False)

                try:
                    numeric_value = float(value)
                    threshold_breached = False
                    breach_message = ""

                    if threshold_min is not None and numeric_value < threshold_min:
                        threshold_breached = True
                        breach_message = f"Valor abaixo do mínimo: {numeric_value} < {threshold_min}"
                    elif threshold_max is not None and numeric_value > threshold_max:
                        threshold_breached = True
                        breach_message = f"Valor acima do máximo: {numeric_value} > {threshold_max}"

                    if threshold_breached and not threshold_notified:
                        # Dispara notificação
                        if self.push_notification_callback:
                            await self.push_notification_callback(
                                title=f"Alerta: {new_state.get('label')}",
                                message=breach_message,
                                ttl=15,
                                level="warning"
                            )
                        new_state['_threshold_notified'] = True
                    elif not threshold_breached:
                        # Reset flag quando volta ao normal
                        new_state['_threshold_notified'] = False

                except (ValueError, TypeError):
                    # Valor não é numérico, ignora verificação de threshold
                    pass
            else:
                new_state['value'] = 'Dado não encontrado'
                new_state['last_updated'] = datetime.now().strftime('%H:%M:%S')

        except requests.exceptions.Timeout:
            self.logger.warning(f"HTTP Monitor timeout for {url}")
            new_state['value'] = 'Timeout'
            new_state['last_updated'] = datetime.now().strftime('%H:%M:%S')
        except requests.exceptions.RequestException as e:
            self.logger.warning(f"HTTP Monitor request failed for {url}: {str(e)}")
            new_state['value'] = 'Erro ao carregar'
            new_state['last_updated'] = datetime.now().strftime('%H:%M:%S')
        except Exception as e:
            self.logger.error(f"HTTP Monitor unexpected error: {str(e)}")
            new_state['value'] = 'Erro inesperado'
            new_state['last_updated'] = datetime.now().strftime('%H:%M:%S')

        return new_state
