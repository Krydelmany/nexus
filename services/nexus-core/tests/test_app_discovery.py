"""Testes do app_discovery (catálogo de apps p/ o open_app — Tier 2)."""
import pytest

import app_discovery
from app_discovery import _slug, _is_noise, resolve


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
