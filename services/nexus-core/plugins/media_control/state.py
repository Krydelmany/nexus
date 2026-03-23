import asyncio
import hashlib


class StateMixin:
    async def _read_state(self) -> dict:
        """
        Lê título, artista, timeline e playback do SMTC.
        Thumbnail é relida apenas quando o título muda.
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
            return no_media

        # Lê metadados — IPC local, rápido.
        # Pula a leitura se a thread de thumbnail estiver ativa (evita deadlock COM).
        info = None
        title = self._last_state["title"]
        artist = self._last_state["artist"]
        album = self._last_state["album"]

        if not self._fetching_thumb:
            try:
                info = await session.try_get_media_properties_async()
                if info:
                    title = info.title or "Mídia desconhecida"
                    artist = info.artist or ""
                    album = info.album_title or ""
            except Exception as e:
                self.logger.warning(f"SMTC properties error: {e}")
                return self._last_state.copy()

        # Timeline e playback (chamadas síncronas, sem risco de deadlock)
        position_s, duration_s = self._read_timeline(session)
        is_playing = self._read_playback_status(session)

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
        }

        return self._last_state.copy()

    def _read_timeline(self, session) -> tuple[int, int]:
        try:
            timeline = session.get_timeline_properties()
            return (
                int(timeline.position.total_seconds()),
                int(timeline.end_time.total_seconds()),
            )
        except Exception:
            return 0, 0

    def _read_playback_status(self, session) -> bool:
        try:
            playback = session.get_playback_info()
            return playback.playback_status == 4  # 4 = Playing
        except Exception:
            return False
