"""
Nexus Core — thumbnail/álbum art no Linux via MPRIS (mpris:artUrl).

Fluxo: playerctl/dbus-send -> art_url -> file:// (lê o arquivo) ou http(s)://
(baixa com requests, já dependência) ou data: URI -> comprime/base64.
Reaproveita o cache em ~/.nexus/thumbs e a lógica de não reenviar a cada tick
do ThumbnailMixin; sem art ou em falha, devolve None sem quebrar o tick.
"""
import base64
import os
import re
from urllib.parse import unquote, urlparse

import requests

from . import mpris
from .thumbnail import ThumbnailMixin

_HTTP_TIMEOUT_S = 6.0
_MAX_ART_BYTES = 5 * 1024 * 1024
_DATA_URI_RE = re.compile(r'^data:[^;,]*;base64,(.*)$', re.DOTALL)


def _load_art_bytes(art_url: str) -> bytes | None:
    if art_url.startswith('data:'):
        match = _DATA_URI_RE.match(art_url)
        return base64.b64decode(match.group(1)) if match else None

    if art_url.startswith('file://'):
        parsed = urlparse(art_url)
        if parsed.netloc not in ('', 'localhost'):
            return None
        path = unquote(parsed.path)
        try:
            if os.path.getsize(path) > _MAX_ART_BYTES:
                return None
            with open(path, 'rb') as fh:
                return fh.read()
        except OSError:
            return None

    if art_url.startswith(('http://', 'https://')):
        response = requests.get(art_url, timeout=_HTTP_TIMEOUT_S, stream=True)
        response.raise_for_status()
        chunks: list[bytes] = []
        total = 0
        for chunk in response.iter_content(65536):
            total += len(chunk)
            if total > _MAX_ART_BYTES:
                return None
            chunks.append(chunk)
        return b''.join(chunks)

    return None


class LinuxThumbnailMixin(ThumbnailMixin):
    def _read_thumbnail_in_thread(self, for_title: str) -> str | None:
        """Busca a capa do player MPRIS ativo e devolve base64 (JPEG se houver Pillow)."""
        try:
            art_url = mpris.get_art_url()
            if not art_url:
                return None
            raw = _load_art_bytes(art_url)
            if not raw:
                return None
            return self._compress_thumbnail(raw)
        except Exception as e:
            self.logger.error('Thumbnail error (%s): %s', for_title, e)
            return None
