class SMTCMixin:
    async def _create_manager(self):
        """Cria manager SMTC. Chamado apenas no startup ou em falha."""
        try:
            from winrt.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager as MediaManager
            )
            self._manager = await MediaManager.request_async()
            self.logger.debug("SMTC manager criado")
            return self._manager.get_current_session()
        except Exception as e:
            self.logger.error('SMTC manager error: %s', e)
            self._manager = None
            return None

    async def _get_session(self):
        """Retorna sessão ativa. Recria manager apenas em falha."""
        if self._manager is None:
            return await self._create_manager()
        try:
            return self._manager.get_current_session()
        except Exception:
            self._manager = None
            return await self._create_manager()
