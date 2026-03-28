import asyncio
import time
from pathlib import Path
import sys

# Adiciona o diretório raiz do nexus-core ao path para podermos importar os plugins
sys.path.append(str(Path(__file__).parent.parent))

from plugins.media_control.session import SMTCMixin
from plugins.media_control.state import StateMixin

class MockLogger:
    def info(self, msg): print(f"[INFO] {msg}")
    def warning(self, msg): print(f"[WARN] {msg}")
    def error(self, msg): print(f"[ERROR] {msg}")
    def debug(self, msg): print(f"[DEBUG] {msg}")

class TestMediaScanner(StateMixin, SMTCMixin):
    def __init__(self):
        self.logger = MockLogger()
        self._thumb_cache_dir = Path.home() / '.nexus' / 'thumbs'
        self._cached_thumbnail_b64 = None
        self._cached_thumbnail_title = None
        self._fetching_thumb = False
        self._last_source_app = None
        self._last_sent_thumb = None
        self._last_state = {
            "playing": False,
            "title": "Nenhuma mídia ativa",
            "artist": "",
            "album": "",
            "position_s": 0,
            "duration_s": 0,
            "thumbnail_b64": None,
        }
        self._manager = None
        self._volume_iface = None
        
    async def poll_loop(self):
        print("Iniciando monitoramento SMTC... Abra o YouTube e mude de vídeo!")
        last_played_title = ""
        last_calc_pos = -1
        
        while True:
            try:
                # 1. Obter a sessão bruta para logarmos os dados cruzeiros da timeline
                session = await self._get_session()
                if session:
                    timeline = session.get_timeline_properties()
                    start = int(timeline.start_time.total_seconds()) if timeline else 0
                    end = int(timeline.end_time.total_seconds()) if timeline else 0
                    pos = int(timeline.position.total_seconds()) if timeline else 0
                    
                    props = await session.try_get_media_properties_async()
                    current_title = props.title if props else "Unknown"
                else:
                    start, end, pos, current_title = 0, 0, 0, "No Session"

                # 2. Ler o estado calculado
                state = await self._read_state()
                calc_pos = state['position_s']
                calc_dur = state['duration_s']
                
                # Só imprime se algo mudar (título ou posição teve salto irregular)
                if current_title != last_played_title:
                    print(f"\n[{time.strftime('%H:%M:%S')}] 🎵 Título mudou: '{last_played_title}' -> '{current_title}'")
                    print(f"   -> Raw Timeline : Start={start}  End={end}  Pos={pos}")
                    print(f"   -> Calc Timeline: Position={calc_pos} Duration={calc_dur}")
                    last_played_title = current_title
                    last_calc_pos = calc_pos
                elif abs(calc_pos - last_calc_pos) > 2:  # Salto > 2s ou reset
                    print(f"[{time.strftime('%H:%M:%S')}] ⏱️ Salto de Posição Detectado (Provável troca de vídeo / Reset)")
                    print(f"   -> Raw Timeline : Start={start}  End={end}  Pos={pos}")
                    print(f"   -> Calc Timeline: Position={calc_pos}  Antiga={last_calc_pos}")
                    last_calc_pos = calc_pos
                else:
                    last_calc_pos = calc_pos
                    
            except Exception as e:
                print(f"Error em poll loop: {e}")
                
            await asyncio.sleep(1)

if __name__ == "__main__":
    scanner = TestMediaScanner()
    asyncio.run(scanner.poll_loop())
