"""
Nexus Core — volume do sistema no Linux via CLI (PulseAudio/PipeWire/ALSA).

Detecção em ordem, sem dependência pip: pactl > wpctl > amixer.
O objeto devolvido é duck-typed com a interface pycaw usada no Windows
(Get/SetMasterVolumeLevelScalar), então VolumeMixin/plugin.py não mudam.
Se nenhuma CLI existir, create_volume_interface() devolve None e o plugin
responde erro estruturado.
"""
import re
import shutil
import subprocess

_TIMEOUT_S = 3.0
_PERCENT_RE = re.compile(r'(\d{1,3})%')
_WPCTL_RE = re.compile(r'Volume:\s*([0-9.]+)')


def _which(name: str) -> str | None:
    try:
        return shutil.which(name)
    except Exception:
        return None


def _run(cmd: list[str], timeout: float = _TIMEOUT_S) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError):
        return None


def _stdout(proc: subprocess.CompletedProcess | None) -> str:
    if proc is None or proc.returncode != 0:
        return ''
    return proc.stdout or ''


def _percent_scalar(value: float) -> int:
    return max(0, min(100, int(round(float(value) * 100))))


class PactlVolume:
    """PulseAudio/PipeWire via pactl (padrão no Raspberry Pi OS)."""

    name = 'pactl'

    @staticmethod
    def available() -> bool:
        return _which('pactl') is not None

    def GetMasterVolumeLevelScalar(self) -> float:
        match = _PERCENT_RE.search(_stdout(_run(['pactl', 'get-sink-volume', '@DEFAULT_SINK@'])))
        if not match:
            raise RuntimeError('pactl: volume do sink padrão indisponível')
        return min(1.0, int(match.group(1)) / 100.0)

    def SetMasterVolumeLevelScalar(self, scalar: float, _ctx=None) -> None:
        proc = _run(['pactl', 'set-sink-volume', '@DEFAULT_SINK@', f'{_percent_scalar(scalar)}%'])
        if proc is None or proc.returncode != 0:
            raise RuntimeError('pactl: falha ao definir volume')


class WpctlVolume:
    """WirePlumber via wpctl."""

    name = 'wpctl'

    @staticmethod
    def available() -> bool:
        return _which('wpctl') is not None

    def GetMasterVolumeLevelScalar(self) -> float:
        match = _WPCTL_RE.search(_stdout(_run(['wpctl', 'get-volume', '@DEFAULT_AUDIO_SINK@'])))
        if not match:
            raise RuntimeError('wpctl: volume do sink padrão indisponível')
        return max(0.0, min(1.0, float(match.group(1))))

    def SetMasterVolumeLevelScalar(self, scalar: float, _ctx=None) -> None:
        value = max(0.0, min(1.0, float(scalar)))
        proc = _run(['wpctl', 'set-volume', '@DEFAULT_AUDIO_SINK@', f'{value:.2f}'])
        if proc is None or proc.returncode != 0:
            raise RuntimeError('wpctl: falha ao definir volume')


class AmixerVolume:
    """ALSA puro via amixer (último recurso)."""

    name = 'amixer'

    @staticmethod
    def available() -> bool:
        return _which('amixer') is not None

    def GetMasterVolumeLevelScalar(self) -> float:
        match = _PERCENT_RE.search(_stdout(_run(['amixer', 'get', 'Master'])))
        if not match:
            raise RuntimeError('amixer: controle Master indisponível')
        return min(1.0, int(match.group(1)) / 100.0)

    def SetMasterVolumeLevelScalar(self, scalar: float, _ctx=None) -> None:
        proc = _run(['amixer', 'set', 'Master', f'{_percent_scalar(scalar)}%'])
        if proc is None or proc.returncode != 0:
            raise RuntimeError('amixer: falha ao definir volume')


def create_volume_interface() -> PactlVolume | WpctlVolume | AmixerVolume | None:
    """Primeira CLI de volume disponível (pactl > wpctl > amixer) ou None."""
    for factory in (PactlVolume, WpctlVolume, AmixerVolume):
        try:
            if factory.available():
                return factory()
        except Exception:
            continue
    return None
