"""Testes do app_discovery (catálogo de apps p/ o open_app — Tier 2)."""
import pytest

import app_discovery
from app_discovery import _slug, _is_noise, parse_desktop_file, parse_exec, resolve


def test_slug_normaliza():
    assert _slug("VS Code") == "vscode"
    assert _slug("Brave!!") == "brave"
    assert _slug("AMD Software: Adrenalin") == "amdsoftwareadrenalin"
    assert _slug("") == ""


def test_is_noise_pega_lixo_de_sistema():
    assert _is_noise("Uninstall Foo")
    assert _is_noise("Ajuda do WinRAR")
    assert _is_noise("AMD Bug Report Tool")
    assert _is_noise("EA Updater")
    assert not _is_noise("Discord")
    assert not _is_noise("Visual Studio Code")


def test_is_noise_pega_manual_no_plural():
    # Bug real: \bmanual\b (singular) não batia com "Manuals" — Spotify e outros
    # apps de verdade ficavam empurrados pra fora do corte de 60 no prompt por
    # causa de ruído como esse não sendo filtrado.
    assert _is_noise("Python 3.14 Manuals")
    assert _is_noise("User Manual")


def test_is_noise_pega_release_notes_pt_e_en():
    assert _is_noise("Release Notes")
    assert _is_noise("O que há de novo na última versão")
    assert _is_noise("NEWS.txt - What is new, what has changed")
    assert _is_noise("Novidades desta versão")


def test_skip_exe_remove_stubs_internos_e_launchers_redundantes():
    for exe in ('pymanager.exe', 'pywmanager.exe', 'pythonw.exe', 'pyw.exe', 'python3.exe',
                'sdxhelper.exe', 'skypeserver.exe', 'xboxpcappadminserver.exe',
                'xboxpcappce.exe', 'windowspackagemanagerserver.exe'):
        assert exe in app_discovery._SKIP_EXE


@pytest.fixture
def catalog():
    """Injeta um catálogo fixo no cache e limpa depois."""
    app_discovery._cache = {
        'code': {'name': 'code', 'target': r'C:\Code.exe'},
        'brave': {'name': 'brave', 'target': r'C:\brave.exe'},
        'discord': {'name': 'Discord', 'target': r'C:\Discord.lnk'},
        'ea': {'name': 'EA', 'target': r'C:\EA.lnk'},
        'spotify': {'name': 'Spotify', 'target': r'C:\Spotify.lnk'},
    }
    yield
    app_discovery._cache = None


def test_resolve_exato_e_case_insensitive(catalog):
    assert resolve('code')['name'] == 'code'
    assert resolve('CODE')['name'] == 'code'
    assert resolve('discord')['name'] == 'Discord'


def test_resolve_fuzzy_vscode_casa_code(catalog):
    # 'vscode' contém 'code' (containment, len>=4)
    assert resolve('vscode')['name'] == 'code'


def test_resolve_prefixo(catalog):
    # 'brave browser' começa com 'brave'
    assert resolve('brave browser')['name'] == 'brave'


def test_resolve_evita_falso_positivo_de_slug_curto(catalog):
    # 'ea' (len 2) NÃO pode casar dentro de 'steam'
    assert resolve('steam') is None


def test_resolve_sem_match_e_vazio(catalog):
    assert resolve('appquenaoexiste') is None
    assert resolve('') is None


# ---------------------------------------------------------------------------
# Linux — parser de .desktop / catálogo / launch
# ---------------------------------------------------------------------------

_VALID_DESKTOP = """[Desktop Entry]
Type=Application
Name=Spotify
Exec=/usr/bin/spotify --uri=%U %u %f %F
Icon=spotify
Terminal=false
"""


def _write_desktop(tmp_path, filename, content):
    path = tmp_path / filename
    path.write_text(content, encoding='utf-8')
    return str(path)


def test_parse_exec_strips_field_codes_and_keeps_quotes():
    assert parse_exec('/usr/bin/app --flag=%U') == ['/usr/bin/app', '--flag=']
    assert parse_exec('"/opt/My App/app" -q %f') == ['/opt/My App/app', '-q']
    assert parse_exec('env FOO=1 /usr/bin/app %i') == ['env', 'FOO=1', '/usr/bin/app']
    assert parse_exec('100%% %U') == ['100%']
    assert parse_exec('') == []
    assert parse_exec('"unterminated') == []


def test_parse_desktop_file_extracts_exec(tmp_path):
    entry = parse_desktop_file(_write_desktop(tmp_path, 'spotify.desktop', _VALID_DESKTOP))
    assert entry['name'] == 'Spotify'
    assert entry['exec_argv'] == ['/usr/bin/spotify', '--uri=']
    assert entry['app_id'] == 'spotify'
    assert entry['terminal'] is False


@pytest.mark.parametrize('extra', [
    'NoDisplay=true',
    'Hidden=true',
    'Terminal=true',
    'Type=Link',
    'Name=Uninstall Spotify',
])
def test_parse_desktop_file_skips_invisible_or_noise(tmp_path, extra):
    content = _VALID_DESKTOP + extra + '\n'
    assert parse_desktop_file(_write_desktop(tmp_path, 'x.desktop', content)) is None


def test_parse_desktop_file_requires_name_and_exec(tmp_path):
    assert parse_desktop_file(_write_desktop(tmp_path, 'a.desktop', '[Desktop Entry]\nType=Application\n')) is None
    assert parse_desktop_file(str(tmp_path / 'missing.desktop')) is None


def test_discover_desktop_entries_filters_and_dedups(monkeypatch, tmp_path):
    _write_desktop(tmp_path, 'spotify.desktop', _VALID_DESKTOP.replace('/usr/bin/spotify', '/bin/sh'))
    _write_desktop(tmp_path, 'hidden.desktop', _VALID_DESKTOP.replace('Spotify', 'Hidden App') + 'Hidden=true\n')
    _write_desktop(tmp_path, 'missing-bin.desktop', _VALID_DESKTOP.replace('Spotify', 'Ghost').replace('/usr/bin/spotify', '/no/such/binary'))
    monkeypatch.setattr(app_discovery, '_linux_app_dirs', lambda: [str(tmp_path)])
    entries = app_discovery._discover_desktop_entries()
    assert set(entries) == {'spotify'}
    assert entries['spotify']['argv'] == ['/bin/sh', '--uri=']
    assert entries['spotify']['target'].endswith('spotify.desktop')


def test_build_catalog_linux_applies_add_and_hide(monkeypatch, tmp_path):
    _write_desktop(tmp_path, 'spotify.desktop', _VALID_DESKTOP.replace('/usr/bin/spotify', '/bin/sh'))
    monkeypatch.setattr(app_discovery, '_linux_app_dirs', lambda: [str(tmp_path)])
    monkeypatch.setattr(app_discovery, '_load_user_config',
                        lambda: {'add': {'Meu App': '/usr/bin/meuapp'}, 'hide': ['Spotify']})
    try:
        catalog = app_discovery.build_catalog(force=True)
        assert catalog['meuapp'] == {'name': 'Meu App', 'target': '/usr/bin/meuapp'}
        assert 'spotify' not in catalog
    finally:
        app_discovery._cache = None


def test_launch_linux_uses_argv_without_shell(monkeypatch):
    # Sem isto, no Windows launch() cai em os.startfile e abre 'Escolher um app'.
    monkeypatch.setattr(app_discovery.sys, 'platform', 'linux')
    captured = {}

    class _FakePopen:
        def __init__(self, argv, **kwargs):
            captured['argv'] = argv
            captured['kwargs'] = kwargs

    monkeypatch.setattr(app_discovery.subprocess, 'Popen', _FakePopen)
    app_discovery.launch({'name': 'Spotify', 'target': '/x/spotify.desktop',
                          'argv': ['/usr/bin/spotify', '--uri=']})
    assert captured['argv'] == ['/usr/bin/spotify', '--uri=']
    assert captured['kwargs'].get('shell', False) is False
    assert captured['kwargs']['start_new_session'] is True


def test_launch_linux_parses_desktop_when_argv_missing(monkeypatch, tmp_path):
    # Sem isto, no Windows launch() cai em os.startfile e abre 'Escolher um app'.
    monkeypatch.setattr(app_discovery.sys, 'platform', 'linux')
    path = _write_desktop(tmp_path, 'app.desktop', _VALID_DESKTOP.replace('/usr/bin/spotify', '/bin/sh'))
    captured = {}

    class _FakePopen:
        def __init__(self, argv, **kwargs):
            captured['argv'] = argv

    monkeypatch.setattr(app_discovery.subprocess, 'Popen', _FakePopen)
    app_discovery.launch({'name': 'Spotify', 'target': path})
    assert captured['argv'] == ['/bin/sh', '--uri=']


def test_launch_linux_falls_back_to_target_path(monkeypatch):
    # Sem isto, no Windows launch() cai em os.startfile e abre 'Escolher um app'.
    monkeypatch.setattr(app_discovery.sys, 'platform', 'linux')
    captured = {}

    class _FakePopen:
        def __init__(self, argv, **kwargs):
            captured['argv'] = argv

    monkeypatch.setattr(app_discovery.subprocess, 'Popen', _FakePopen)
    app_discovery.launch({'name': 'Foo', 'target': '/usr/bin/foo'})
    assert captured['argv'] == ['/usr/bin/foo']


def test_launch_without_target_raises(monkeypatch):
    with pytest.raises(ValueError):
        app_discovery.launch({'name': 'Foo'})
