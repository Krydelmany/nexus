import sys


class VolumeMixin:
    def _get_volume_interface(self):
        if self._volume_iface is not None:
            try:
                self._volume_iface.GetMasterVolumeLevelScalar()
                return self._volume_iface
            except Exception:
                self._volume_iface = None

        if sys.platform == 'win32':
            return self._create_windows_interface()
        if sys.platform.startswith('linux'):
            return self._create_linux_interface()
        return None

    def _create_windows_interface(self):
        try:
            from ctypes import cast, POINTER
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

            devices = AudioUtilities.GetSpeakers()
            if not devices:
                return None
            raw_device = getattr(devices, '_dev', devices)
            interface = raw_device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            self._volume_iface = cast(interface, POINTER(IAudioEndpointVolume))
            return self._volume_iface
        except Exception as e:
            self.logger.error('Volume interface error: %s', e)
            return None

    def _create_linux_interface(self):
        try:
            from .linux_volume import create_volume_interface

            self._volume_iface = create_volume_interface()
        except Exception as e:
            self.logger.error('Volume interface error: %s', e)
            self._volume_iface = None
        return self._volume_iface

    def _get_current_volume(self) -> int:
        interface = self._get_volume_interface()
        if interface:
            try:
                return int(round(interface.GetMasterVolumeLevelScalar() * 100))
            except Exception:
                pass
        return 50
