from .base import BasePlugin
import uuid
import time
import requests
import asyncio
import urllib.parse
from datetime import datetime
from metrics import log_event


class WeatherPlugin(BasePlugin):
    """
    Plugin dedicado para clima que usa Open-Meteo com geocoding automático.
    Simplifica para o LLM - ele só precisa passar o nome da cidade.
    """
    
    @property
    def namespace(self) -> str:
        return 'weather'

    @property
    def widget_type(self) -> str | None:
        # Weather usa _source_plugin='weather' para identificação no tick_loop.
        # Não é o handler primário do tipo 'stat' (http_monitor é).
        return None

    @property
    def is_singleton(self) -> bool:
        # Múltiplas cidades podem coexistir no layout.
        return False
    
    def get_tool_schema(self) -> dict:
        return {
            "name": "weather_get",
            "description": "Obtém a temperatura atual de qualquer cidade do mundo. Use este plugin quando o usuário pedir tempo/clima/temperatura de uma cidade. Funciona com qualquer cidade, não precisa saber coordenadas.",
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
        self.logger.info(f"WeatherPlugin executing -> Action: {action} | Args: {args}")
        
        if action == 'get':
            city = args.get('city')
            label = args.get('label')
            
            if not city:
                return {"status": "error", "message": "Nome da cidade é obrigatório."}
            
            try:
                # 1. Geocoding: cidade → coordenadas
                self.logger.info(f"Buscando coordenadas de '{city}'...")
                geocode_url = f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote(city)}&count=10&language=pt&format=json"
                geo_response = await asyncio.to_thread(requests.get, geocode_url, timeout=5)
                geo_response.raise_for_status()
                geo_data = geo_response.json()
                
                if not geo_data.get('results'):
                    return {
                        "status": "error",
                        "message": f"Cidade '{city}' não encontrada. Verifique o nome e tente novamente."
                    }
                
                # BUGFIX: Filtrar e priorizar corretamente
                # 1. Prefere cidades grandes (pop > 100k) ou capitais (feature_code == PPLC)
                # 2. Se nenhuma grande, pega a com maior população
                results = geo_data['results']
                
                # Separa cidades grandes/capitais
                major_cities = [r for r in results if r.get('population', 0) > 100000 or r.get('feature_code') == 'PPLC']
                
                if major_cities:
                    # Ordena cidades grandes por população
                    results_sorted = sorted(major_cities, key=lambda x: x.get('population', 0), reverse=True)
                else:
                    # Fallback: ordena todas por população
                    results_sorted = sorted(results, key=lambda x: x.get('population', 0), reverse=True)
                
                result = results_sorted[0]
                
                lat = result['latitude']
                lon = result['longitude']
                city_name = result['name']
                country = result.get('country', '')
                population = result.get('population', 0)
                feature = result.get('feature_code', 'N/A')
                
                self.logger.info(f"✅ Selecionado: {city_name}, {country} ({lat}, {lon}) - Pop: {population:,} [{feature}]")
                
                # Log alternativas descartadas para debug
                if len(results_sorted) > 1:
                    self.logger.debug(f"Alternativas consideradas:")
                    for alt in results_sorted[1:4]:
                        alt_pop = alt.get('population', 0)
                        alt_feat = alt.get('feature_code', 'N/A')
                        self.logger.debug(f"  • {alt['name']}, {alt.get('country')} - Pop: {alt_pop:,} [{alt_feat}]")
                
                # 2. Weather: coordenadas → temperatura
                weather_url = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current_weather=true"
                weather_response = await asyncio.to_thread(requests.get, weather_url, timeout=5)
                weather_response.raise_for_status()
                weather_data = weather_response.json()
                
                temp = weather_data['current_weather']['temperature']
                
                # 3. Cria widget stat
                widget_id = f"weather_{str(uuid.uuid4())[:8]}"
                # Adiciona país no label para desambiguação
                display_label = label or f"Temp {city_name}, {country}"
                
                widget = {
                    "type": "stat",
                    "id": widget_id,
                    "label": display_label,
                    "value": str(temp),
                    "unit": "°C",
                    "last_updated": datetime.now().strftime('%H:%M:%S'),
                    "interval": 300,  # Atualiza a cada 5 minutos
                    "city": city_name,  # Armazena para referência do LLM e possível atualização
                    "_tick_counter": 0,
                    "_url": weather_url,
                    "_json_path": "current_weather.temperature",
                    "_source_plugin": "weather"  # Identifica que é o weather plugin que atualiza
                }
                
                self.logger.info(f"[WEATHER WIDGET CREATED]: {city_name} -> {temp}°C")
                return {"status": "success", "widget": widget}
                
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
        Atualiza a temperatura a cada intervalo configurado.
        """
        widget['_tick_counter'] = widget.get('_tick_counter', 0) + 1
        interval = widget.get('interval', 300)
        
        # Só atualiza no intervalo correto
        if widget['_tick_counter'] < interval:
            return widget
        
        # Reseta contador
        widget['_tick_counter'] = 0
        
        # Busca novos dados
        url = widget.get('_url')
        json_path = widget.get('_json_path', 'current_weather.temperature')
        
        if not url:
            return widget
        
        try:
            _t0 = time.perf_counter()
            response = await asyncio.to_thread(requests.get, url, timeout=5)
            t_response_ms = int((time.perf_counter() - _t0) * 1000)
            response.raise_for_status()
            data = response.json()

            log_event('api_health', url=url, status_code=response.status_code,
                      t_response_ms=t_response_ms, success=True)

            # Navega no JSON
            current = data
            for part in json_path.split('.'):
                current = current[part]

            new_value = str(current)
            if new_value != widget['value']:
                widget['value'] = new_value
                widget['last_updated'] = datetime.now().strftime('%H:%M:%S')
                self.logger.info(f"Weather widget {widget['id']} updated: {new_value}°C")
                return widget  # Sinaliza mudança
        except Exception as e:
            self.logger.warning(f"Falha ao atualizar weather widget: {str(e)}")
            log_event('api_health', url=url or 'unknown', t_response_ms=0, success=False, error=str(e)[:80])
        
        return widget  # Sem mudança (retorna mesmo objeto)
