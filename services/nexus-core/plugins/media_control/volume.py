class VolumeMixin:
    def _get_volume_interface(self):
        if self._volume_iface is not None:
            try:
                self._volume_iface.GetMasterVolumeLevelScalar()
                return self._volume_iface
            except Exception:
                self._volume_iface = None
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
            self.logger.error(f"Volume interface error: {e}")
            return None

    def _get_current_volume(self) -> int:
        interface = self._get_volume_interface()
        if interface:
            try:
                return int(round(interface.GetMasterVolumeLevelScalar() * 100))
            except Exception:
                pass
        return 50
