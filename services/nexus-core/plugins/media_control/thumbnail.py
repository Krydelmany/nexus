import asyncio
import base64
import time

CACHE_TTL_DAYS = 30


class ThumbnailMixin:
    def _cleanup_cache(self):
        """Remove thumbnails em cache que não são usadas há mais de CACHE_TTL_DAYS."""
        cutoff = time.time() - (CACHE_TTL_DAYS * 86400)
        for f in self._thumb_cache_dir.glob('*.b64'):
            try:
                if f.stat().st_mtime < cutoff:
                    f.unlink()
            except Exception:
                pass

    async def _fetch_and_cache_thumbnail(self, cache_file, for_title: str):
        """
        Baixa thumbnail em background numa thread separada.
        A thread cria sua própria sessão SMTC (COM apartment isolado).
        """
        self._fetching_thumb = True
        try:
            loop = asyncio.get_event_loop()
            thumb = await asyncio.wait_for(
                loop.run_in_executor(None, self._read_thumbnail_in_thread, for_title),
                timeout=6.0
            )

            if thumb:
                cache_file.write_text(thumb, encoding='utf-8')
                self._cached_thumbnail_b64 = thumb

        except asyncio.TimeoutError:
            self.logger.warning(f"Thumbnail timeout (6s): {for_title}")
        except Exception as e:
            self.logger.error(f"Thumbnail error: {e}")
        finally:
            self._fetching_thumb = False

    def _read_thumbnail_in_thread(self, for_title: str) -> str | None:
        """
        Lê thumbnail numa thread com event loop próprio (asyncio.run).
        Cria sessão SMTC do zero para manter tudo no mesmo COM apartment.
        """
        import asyncio as _asyncio

        async def _do_read():
            from winrt.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager
            )
            from winrt.windows.storage.streams import DataReader

            stream = None
            input_stream = None
            reader = None
            try:
                manager = await GlobalSystemMediaTransportControlsSessionManager.request_async()
                session = manager.get_current_session()
                if not session:
                    return None

                info = await session.try_get_media_properties_async()
                if not info or not info.thumbnail:
                    return None

                stream = await info.thumbnail.open_read_async()
                size = stream.size
                if size == 0:
                    return None

                input_stream = stream.get_input_stream_at(0)
                reader = DataReader(input_stream)
                await reader.load_async(int(size))

                buf = bytearray(int(size))
                reader.read_bytes(buf)
                return base64.b64encode(bytes(buf)).decode('ascii')

            except Exception as e:
                self.logger.error(f"Thumbnail stream error ({for_title}): {e}")
                return None
            finally:
                for resource in (reader, input_stream, stream):
                    if resource is not None:
                        try:
                            resource.close()
                        except Exception:
                            pass

        return _asyncio.run(_do_read())
