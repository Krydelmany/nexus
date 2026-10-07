"""Registro de plugins dependentes de SO (media/app em win32/linux)."""
import sys

import plugins as plugins_module


def _names(registry):
    return [plugin.__name__ for plugin in registry]


def test_core_plugins_always_registered():
    assert 'SystemActionsPlugin' in _names(plugins_module.AVAILABLE_PLUGINS)


def test_current_platform_registers_media_and_app():
    names = _names(plugins_module.AVAILABLE_PLUGINS)
    supported = sys.platform == 'win32' or sys.platform.startswith('linux')
    assert ('MediaControlPlugin' in names) is supported
    assert ('AppControlPlugin' in names) is supported


def test_unsupported_platform_skips_platform_plugins(monkeypatch):
    monkeypatch.setattr(sys, 'platform', 'darwin')
    registry = []
    assert plugins_module._register_platform_plugins(registry) is registry
    assert registry == []


def test_linux_registration_adds_media_and_app(monkeypatch):
    monkeypatch.setattr(sys, 'platform', 'linux')
    registry = []
    plugins_module._register_platform_plugins(registry)
    assert _names(registry) == ['MediaControlPlugin', 'AppControlPlugin']


def test_win32_registration_adds_media_and_app(monkeypatch):
    monkeypatch.setattr(sys, 'platform', 'win32')
    registry = []
    plugins_module._register_platform_plugins(registry)
    assert _names(registry) == ['MediaControlPlugin', 'AppControlPlugin']
