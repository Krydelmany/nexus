from .base import BasePlugin
import asyncio
import ipaddress
import re
import socket
import time
import urllib.parse
import uuid
from datetime import datetime
import requests
from metrics import log_event


def _is_global_ip(raw_ip: str) -> bool:
    """Return True only for globally routable unicast IPs (blocks RFC 1918, loopback, link-local, CGNAT, etc.)."""
    ip = ipaddress.ip_address(raw_ip)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return (
        ip.is_global
        and not ip.is_private
        and not ip.is_loopback
        and not ip.is_link_local
        and not ip.is_multicast
        and not ip.is_reserved
        and not ip.is_unspecified
    )


def validate_public_url(url: str) -> str:
    """Validate that a URL uses http/https and resolves exclusively to public global IPs."""
    if not isinstance(url, str):
        raise ValueError("URL inválida: esperado texto.")
    cleaned = url.strip()
    if not cleaned or any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise ValueError("URL inválida.")

    parsed = urllib.parse.urlsplit(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https"):
        raise ValueError("Esquema de URL não permitido: use apenas http:// ou https://.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise ValueError("URL sem hostname válido.")
    if hostname == "localhost" or hostname.endswith(".localhost"):
        raise ValueError("URL bloqueada: acesso a localhost não é permitido.")

    try:
        port = parsed.port or (443 if scheme == "https" else 80)
    except ValueError as exc:
        raise ValueError("Porta de URL inválida.") from exc

    # Direct IP literal check before DNS resolution
    try:
        ip_literal = ipaddress.ip_address(hostname)
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        if not _is_global_ip(str(ip_literal)):
            raise ValueError("URL bloqueada: endereços locais, privados ou não públicos não são permitidos.")
        return cleaned

    try:
        addrinfos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"Não foi possível resolver o host '{hostname}'.") from exc

    if not addrinfos:
        raise ValueError(f"Nenhum endereço IP encontrado para '{hostname}'.")

    for _family, _socktype, _proto, _canonname, sockaddr in addrinfos:
        ip_str = sockaddr[0]
        if "%" in ip_str:
            ip_str = ip_str.split("%", 1)[0]
        try:
            allowed = _is_global_ip(ip_str)
        except ValueError as exc:
            raise ValueError("URL bloqueada: endereço IP inválido.") from exc
        if not allowed:
            raise ValueError("URL bloqueada: endereços locais, privados ou não públicos não são permitidos.")

    return cleaned


def validate_layout_http_monitor_urls(layout: dict | None) -> None:
    """Validate any HTTP monitor URL present in a layout before saving or broadcasting."""
    if not isinstance(layout, dict):
        return
    widgets = layout.get("widgets")
    if not isinstance(widgets, list):
        return
    for widget in widgets:
        if not isinstance(widget, dict):
            continue
        if "_url" in widget and widget.get("_url") is not None:
            validate_public_url(widget.get("_url"))
        elif widget.get("_source_plugin") == "http_monitor" and "_url" in widget:
            raise ValueError("URL inválida no widget Monitor HTTP.")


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

            # Guard: SSRF protection (strict http/https + public global IP resolution)
            try:
                url = validate_public_url(url)
            except ValueError as exc:
                self.logger.warning('Blocked unsafe HTTP monitor URL (%s): %s', url, exc)
                return {"status": "error", "message": str(exc)}

            # Pre-flight check: test if the URL actually works (no redirects allowed)
            try:
                test_response = await asyncio.to_thread(
                    requests.get, url, timeout=8, allow_redirects=False
                )
                if 300 <= test_response.status_code < 400 or test_response.is_redirect or test_response.is_permanent_redirect:
                    self.logger.warning('Blocked HTTP redirect during pre-flight for %s (status=%s)', url, test_response.status_code)
                    return {
                        "status": "error",
                        "message": "Redirecionamentos HTTP não são permitidos no Monitor HTTP por segurança."
                    }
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
                "_source_plugin": "http_monitor",
                "_url": url,
                "_json_path": json_path,
                "_interval": interval,
                "_tick_counter": 0
            }

            return {
                "status": "success",
                "message": f"Monitor '{label}' criado! Valor atual: {initial_value} {unit}".strip(),
                "widget": widget
            }

        return {"status": "error", "message": f"Unknown action: {action}"}

    async def tick(self, widget_state: dict) -> dict:
        """
        Called every 1s by the background loop in main.py.
        Only performs the HTTP request when _tick_counter >= _interval.
        """
        new_state = widget_state.copy()
        counter = new_state.get('_tick_counter', 0) + 1
        interval = new_state.get('_interval', 60)
        new_state['_tick_counter'] = counter

        if counter < interval:
            return new_state

        # Reset counter
        new_state['_tick_counter'] = 0

        url = new_state.get('_url')
        json_path = new_state.get('_json_path')

        if not url or not json_path:
            new_state['value'] = 'Config inválida'
            return new_state

        try:
            url = validate_public_url(url)
        except ValueError as exc:
            self.logger.warning('HTTP Monitor blocked unsafe URL on refresh (%s): %s', url, exc)
            log_event('api_health', url=str(url), t_response_ms=0, success=False, error='ssrf_blocked')
            new_state['value'] = 'URL bloqueada'
            new_state['last_updated'] = datetime.now().strftime('%H:%M:%S')
            return new_state

        try:
            # Run the blocking HTTP request in a thread to not block asyncio
            _t0 = time.perf_counter()
            response = await asyncio.to_thread(
                requests.get, url, timeout=10, allow_redirects=False
            )
            t_response_ms = int((time.perf_counter() - _t0) * 1000)
            if 300 <= response.status_code < 400 or response.is_redirect or response.is_permanent_redirect:
                self.logger.warning('HTTP Monitor blocked redirect for %s (status=%s)', url, response.status_code)
                log_event('api_health', url=url, status_code=response.status_code,
                          t_response_ms=t_response_ms, success=False, error='redirect_blocked')
                new_state['value'] = 'Redirect bloqueado'
                new_state['last_updated'] = datetime.now().strftime('%H:%M:%S')
                return new_state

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
