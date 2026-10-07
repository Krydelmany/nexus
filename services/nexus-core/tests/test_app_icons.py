"""Testes do app_icons (ícones reais do deck de programas)."""
import json

import pytest

import app_discovery
import app_icons


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path, monkeypatch):
    cache = tmp_path / 'app_icons'
    monkeypatch.setattr(app_icons, '_CACHE_DIR', cache)
    monkeypatch.setattr(app_icons, '_INDEX_PATH', cache / 'index.json')
    monkeypatch.setattr(app_icons, '_index', None)
    yield cache
    app_discovery._cache = None


def _write(path, content=''):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')
    return path


def test_get_icon_slug_fora_do_catalogo_retorna_none():
    app_discovery._cache = {'code': {'name': 'code', 'target': '/nope'}}
    assert app_icons.get_icon('naoexiste') is None


def test_find_linux_icon_aceita_caminho_absoluto(tmp_path):
    icon = _write(tmp_path / 'meuapp.png', 'x')
    assert app_icons._find_linux_icon(str(icon)) == (icon, 'image/png')


def test_find_linux_icon_prefere_resolucao_proxima_de_64(tmp_path, monkeypatch):
    base = tmp_path / 'icons'
    _write(base / 'hicolor' / '32x32' / 'apps' / 'foo.png', 'a')
    mid = _write(base / 'hicolor' / '64x64' / 'apps' / 'foo.png', 'a' * 20)
    _write(base / 'hicolor' / '512x512' / 'apps' / 'foo.png', 'a' * 200)
    _write(base / 'hicolor' / 'scalable' / 'apps' / 'foo.svg', '<svg/>')
    monkeypatch.setattr(app_icons, '_linux_icon_dirs', lambda: [base])
    assert app_icons._find_linux_icon('foo') == (mid, 'image/png')


def test_find_linux_icon_sem_64_usa_o_maior_disponivel(tmp_path, monkeypatch):
    base = tmp_path / 'icons'
    _write(base / 'hicolor' / '48x48' / 'apps' / 'foo.png', 'a')
    big = _write(base / 'hicolor' / '256x256' / 'apps' / 'foo.png', 'a' * 50)
    monkeypatch.setattr(app_icons, '_linux_icon_dirs', lambda: [base])
    assert app_icons._find_linux_icon('foo') == (big, 'image/png')


def test_find_linux_icon_cai_para_svg(tmp_path, monkeypatch):
    base = tmp_path / 'icons'
    svg = _write(base / 'Adwaita' / 'scalable' / 'apps' / 'bar.svg', '<svg/>')
    monkeypatch.setattr(app_icons, '_linux_icon_dirs', lambda: [base])
    assert app_icons._find_linux_icon('bar') == (svg, 'image/svg+xml')


def test_find_linux_icon_no_pixmaps(tmp_path, monkeypatch):
    pixmaps = tmp_path / 'pixmaps'
    png = _write(pixmaps / 'baz.png', 'p')
    monkeypatch.setattr(app_icons, '_linux_icon_dirs', lambda: [pixmaps])
    assert app_icons._find_linux_icon('baz') == (png, 'image/png')


def test_find_linux_icon_ignora_symlink_quebrado(tmp_path, monkeypatch):
    # Bug real (E2E): /usr/share/pixmaps/brave.png é symlink quebrado e o
    # stat() estourava FileNotFoundError → /api/app-icons devolvia 500.
    pixmaps = tmp_path / 'pixmaps'
    pixmaps.mkdir()
    (pixmaps / 'broken.png').symlink_to(pixmaps / 'naoexiste.png')
    svg = _write(pixmaps / 'broken.svg', '<svg/>')
    monkeypatch.setattr(app_icons, '_linux_icon_dirs', lambda: [pixmaps])
    assert app_icons._find_linux_icon('broken') == (svg, 'image/svg+xml')


def test_resolve_linux_icon_le_icon_do_desktop(tmp_path, monkeypatch):
    base = tmp_path / 'icons'
    icon = _write(base / 'hicolor' / '128x128' / 'apps' / 'meuapp.png', 'img')
    desktop = _write(
        tmp_path / 'meuapp.desktop',
        '[Desktop Entry]\nType=Application\nName=Meu App\nExec=meuapp\nIcon=meuapp\n',
    )
    monkeypatch.setattr(app_icons, '_linux_icon_dirs', lambda: [base])
    resolved = app_icons._resolve_linux_icon({'name': 'Meu App', 'target': str(desktop)})
    assert resolved == (icon, 'image/png')


def test_get_icon_copia_para_cache_e_reusa(tmp_path, monkeypatch):
    base = tmp_path / 'icons'
    icon = _write(base / 'hicolor' / '64x64' / 'apps' / 'meuapp.png', 'img')
    desktop = _write(
        tmp_path / 'meuapp.desktop',
        '[Desktop Entry]\nType=Application\nName=Meu App\nExec=meuapp\nIcon=meuapp\n',
    )
    monkeypatch.setattr(app_icons, '_linux_icon_dirs', lambda: [base])
    app_discovery._cache = {'meuapp': {'name': 'Meu App', 'target': str(desktop)}}

    first = app_icons.get_icon('meuapp')
    assert first is not None
    path, media = first
    assert media == 'image/png'
    assert path.is_file() and path.read_bytes() == b'img'

    # Fonte some, mas o cache continua servindo (assinatura do alvo não mudou)
    icon.unlink()
    second = app_icons.get_icon('meuapp')
    assert second is not None and second[0] == path


def test_get_icon_sem_icone_retorna_none_e_nao_re_tenta(tmp_path, monkeypatch):
    base = tmp_path / 'icons'
    base.mkdir()
    desktop = _write(
        tmp_path / 'x.desktop',
        '[Desktop Entry]\nType=Application\nName=X\nExec=x\nIcon=x\n',
    )
    monkeypatch.setattr(app_icons, '_linux_icon_dirs', lambda: [base])
    app_discovery._cache = {'x': {'name': 'X', 'target': str(desktop)}}

    assert app_icons.get_icon('x') is None
    entry = json.loads(app_icons._INDEX_PATH.read_text(encoding='utf-8'))['x']
    assert entry['ok'] is False


def test_signature_muda_quando_alvo_muda(tmp_path):
    target = _write(tmp_path / 'app.desktop', 'a')
    app = {'name': 'App', 'target': str(target)}
    sig1 = app_icons._signature(app)
    target.write_text('bb', encoding='utf-8')
    assert app_icons._signature(app) != sig1
