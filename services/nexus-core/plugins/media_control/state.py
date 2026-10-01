import asyncio
import hashlib


class StateMixin:
    async def _read_state(self) -> dict:
        """
        Lê título, artista, timeline e playback do SMTC.
        Thumbnail é relida apenas quando o título muda.
        Rastreia source_app para detectar troca de player (ex: Spotify↔YouTube).
        """
        no_media = {
            "playing": False,
            "title": "Nenhuma mídia ativa",
            "artist": "",
            "album": "",
            "position_s": 0,
            "duration_s": 0,
            "thumbnail_b64": None,
        }

        session = await self._get_session()
        if not session:
            self._last_source_app = None
            return no_media

        # ── Detecta troca de source app (ex: Spotify → Chrome) ──
        try:
            source_app = session.source_app_user_model_id or ""
        except Exception:
            source_app = ""

        prev_source = getattr(self, '_last_source_app', None)
        source_changed = prev_source is not None and source_app != prev_source
        self._last_source_app = source_app

        if source_changed:
            # Source app mudou — reseta tudo para evitar dados cruzados
            self._cached_thumbnail_title = None
            self._cached_thumbnail_b64 = None

        # ── Metadados ──
        # Força leitura mesmo durante fetch de thumb se a source mudou
        info = None
        title = self._last_state["title"]
        artist = self._last_state["artist"]
        album = self._last_state["album"]

        title_just_changed = False
        if not self._fetching_thumb or source_changed:
            try:
                info = await session.try_get_media_properties_async()
                if info:
                    new_title = info.title or "Mídia desconhecida"
                    if new_title != title:
                        self.logger.info("SMTC [Title Change]: '%s' -> '%s'", title, new_title)
                        title_just_changed = True
                    title = new_title
                    artist = info.artist or ""
                    album = info.album_title or ""
            except Exception as e:
                self.logger.warning('SMTC properties error: %s', e)
                if source_changed:
                    return no_media
                return self._last_state.copy()

        # ── Timeline e playback ──
        position_s, duration_s = self._read_timeline(session, title_just_changed)
        is_playing = self._read_playback_status(session)

        # ── Proteção: se source acabou de mudar, garante que title e position
        #    são do MESMO session (evita position do Spotify com title do YouTube) ──
        if source_changed and info is None:
            # Não conseguiu ler properties do novo session — usa dados seguros
            position_s = 0
            duration_s = 0

        # ── Thumbnail — cache em disco + download em background ──
        thumb_b64 = None
        cache_key = hashlib.md5(f"{title}|{artist}".encode()).hexdigest()
        cache_file = self._thumb_cache_dir / f"{cache_key}.b64"

        if title != self._cached_thumbnail_title:
            self._cached_thumbnail_title = title

            # Verifica cache em disco
            if cache_file.exists():
                try:
                    thumb_b64 = cache_file.read_text(encoding='utf-8')
                    self._cached_thumbnail_b64 = thumb_b64
                    cache_file.touch()  # Renova TTL ao usar
                except Exception:
                    pass

            if not thumb_b64:
                # Mantém a thumbnail anterior em memória até a nova chegar
                # (evita flash de null no frontend)
                asyncio.create_task(self._fetch_and_cache_thumbnail(cache_file, title))
        else:
            thumb_b64 = self._cached_thumbnail_b64

            # Auto-retry: se não conseguiu na primeira tentativa, tenta de novo
            if not thumb_b64 and not self._fetching_thumb:
                asyncio.create_task(self._fetch_and_cache_thumbnail(cache_file, title))

        self._last_state = {
            "playing": is_playing,
            "title": title,
            "artist": artist,
            "album": album,
            "position_s": position_s,
            "duration_s": duration_s,
            "thumbnail_b64": thumb_b64,
            "playback_session_id": source_app,
        }

        return self._last_state.copy()

    def _read_timeline(self, session, title_just_changed: bool = False) -> tuple[int, int]:
        try:
            timeline = session.get_timeline_properties()
            start = int(timeline.start_time.total_seconds())
            end = int(timeline.end_time.total_seconds())
            pos = int(timeline.position.total_seconds())
            
            # Heurística para contornar bug de cache do Chrome no Youtube:
            last_raw = getattr(self, '_last_raw_pos', pos)
            raw_jump = abs(pos - last_raw)
            self._last_raw_pos = pos

            # Duração real = end - start
            duration = max(0, end - start)
            
            # Posição relativa crua
            relative_pos = max(0, pos - start)

            if title_just_changed and raw_jump <= 3:
                # Mudou de vídeo, mas continuou de fininho (Chrome dormiu no ponto) -> MASCARA!
                self._virtual_offset = relative_pos
            elif raw_jump > 3:
                # Atualizou a timeline abruptamente -> Chrome estabilizou ou usuário fez seek
                self._virtual_offset = 0
            
            # Aplica a máscara e garante que não fique negativa
            virtual_pos = relative_pos - getattr(self, '_virtual_offset', 0)
            position = max(0, virtual_pos)

            # Clamp: posição nunca ultrapassa duração
            if duration > 0:
                position = min(position, duration)

            return position, duration
        except Exception as e:
            self.logger.error('SMTC _read_timeline error: %s', e)
            return 0, 0

    def _read_playback_status(self, session) -> bool:
        try:
            playback = session.get_playback_info()
            return playback.playback_status == 4  # 4 = Playing
        except Exception:
            return False
