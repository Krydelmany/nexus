import asyncio
import base64
import io
import time

CACHE_TTL_DAYS = 30
THUMB_SIZE = (300, 300)
THUMB_QUALITY = 80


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

    def _compress_thumbnail(self, raw_bytes: bytes) -> str:
        """Redimensiona e comprime thumbnail para JPEG 300x300 q80 (~15KB vs ~200KB)."""
        try:
            # Pillow é opcional no Linux: no Windows vem via pyautogui
            # (requirements-windows); sem ele o fallback abaixo manda base64 cru.
            from PIL import Image

            img = Image.open(io.BytesIO(raw_bytes))
            img = img.convert('RGB')
            img.thumbnail(THUMB_SIZE, Image.LANCZOS)

            buf = io.BytesIO()
            img.save(buf, format='JPEG', quality=THUMB_QUALITY, optimize=True)
            return base64.b64encode(buf.getvalue()).decode('ascii')
        except Exception:
            # Fallback: retorna base64 cru se compressão falhar
            return base64.b64encode(raw_bytes).decode('ascii')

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
            self.logger.warning('Thumbnail timeout (6s): %s', for_title)
        except Exception as e:
            self.logger.error('Thumbnail error: %s', e)
        finally:
            self._fetching_thumb = False

    def _read_thumbnail_in_thread(self, for_title: str) -> str | None:
        """
        Lê thumbnail numa thread com event loop próprio (asyncio.run).
        Cria sessão SMTC do zero para manter tudo no mesmo COM apartment.
        Comprime para 300x300 JPEG antes de encodar em base64.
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

                # Comprime: ~200KB → ~15KB
                return self._compress_thumbnail(bytes(buf))

            except Exception as e:
                self.logger.error('Thumbnail stream error (%s): %s', for_title, e)
                return None
            finally:
                for resource in (reader, input_stream, stream):
                    if resource is not None:
                        try:
                            resource.close()
                        except Exception:
                            pass

        return _asyncio.run(_do_read())
