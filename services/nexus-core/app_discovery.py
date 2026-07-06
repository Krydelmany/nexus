"""
Nexus Core — Descoberta de apps instalados (Windows) para o open_app (Tier 2).

Fontes confiáveis do Windows, lidas com a stdlib (sem dependência nova):
  - App Paths (registro): {exe -> caminho resolvido} — limpo e direto.
  - Atalhos .lnk do Menu Iniciar: pega apps por-usuário (Discord, Spotify, EA…) que
    não estão no App Paths.

Não RESOLVEMOS o alvo do .lnk (evita pywin32/parsing): guardamos o próprio caminho
do atalho e lançamos com os.startfile(), que o shell do Windows resolve — vale tanto
para .exe quanto para .lnk, sem injeção (é um caminho único, não uma linha de comando).

Catálogo: {slug -> {name, target}}. O LLM só referencia apps deste catálogo (sem botão
morto); o launch usa SÓ caminhos do catálogo (nunca string vinda do LLM).

Curadoria do usuário em system_actions.json (gitignored), seção "apps":
  { "apps": { "add": { "Spotify": "C:\\\\caminho\\\\Spotify.exe" }, "hide": ["GetHelp"] } }

Windows-only: fora do win32, o catálogo é vazio (feature desligada).
"""
import glob
import json
import os
import re
import sys

_USER_CONFIG = os.path.join(os.path.dirname(__file__), 'system_actions.json')

_START_MENUS = [
    os.path.join(os.environ.get('ProgramData', r'C:\ProgramData'),
                 'Microsoft', 'Windows', 'Start Menu', 'Programs'),
    os.path.join(os.environ.get('AppData', ''),
                 'Microsoft', 'Windows', 'Start Menu', 'Programs'),
]

# Nomes/expressões de ruído (desinstaladores, ajuda, ferramentas de sistema, updaters).
# manuals?\b (não só \bmanual\b) — "Python 3.14 Manuals" no plural escapava do filtro
# antigo (sem boundary entre "manual" e o "s" seguinte). Termos de release-notes/changelog
# PT+EN adicionados — eram a maior fonte de ruído real observada no catálogo (empurravam
# apps de verdade como Spotify/Steam/Word pra fora do corte de 60 no prompt).
_NOISE_RE = re.compile(
    r'uninstall|desinstal|bug ?report|crash|read ?me|\bajuda\b|\bhelp\b|documentation|'
    r'manuals?\b|tutorial|updater|atualizad|repair|reset|\bsetup\b|installer|instalad|'
    r'licen[cs]e|command line|reference|website|home ?page|\bvisit\b|configuration (editor|tutorial)|'
    r'release notes|o que h[áa] de novo|novidades|what.?s new|what is new|has changed|changelog',
    re.IGNORECASE,
)
# Executáveis de sistema do App Paths que não fazem sentido como "app" no deck.
_SKIP_EXE = {
    'iexplore.exe', 'iediag.exe', 'iediagcmd.exe', 'fsquirt.exe', 'cmmgr32.exe',
    'install.exe', 'licensemanagershellext.exe', 'msoadfsb.exe', 'msoasb.exe',
    'msohtmed.exe', 'msoxmled.exe', 'mplayer2.exe', 'wmplayer.exe',
    # Stubs/servidores internos e aliases redundantes do launcher do Python — nunca são
    # o que alguém quer dizer com "abrir X" num deck de toque (achados no catálogo real).
    'sdxhelper.exe', 'skypeserver.exe', 'xboxpcappadminserver.exe', 'xboxpcappce.exe',
    'windowspackagemanagerserver.exe', 'pymanager.exe', 'pywmanager.exe',
    'pythonw.exe', 'pyw.exe', 'python3.exe',
}
# Pastas de sistema do Menu Iniciar a ignorar inteiras.
_SKIP_PATH_PARTS = (
    'administrative tools', 'system tools', 'windows system', 'accessibility',
    'startup', 'maintenance', 'windows powershell',
)

_cache: dict | None = None


def _slug(name: str) -> str:
    return re.sub(r'[^a-z0-9]+', '', (name or '').lower())


def _is_noise(name: str) -> bool:
    return bool(_NOISE_RE.search(name or ''))


def _discover_app_paths() -> dict:
    out: dict = {}
    if sys.platform != 'win32':
        return out
    import winreg
    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths'),
        (winreg.HKEY_CURRENT_USER, r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths'),
    ]
    for hive, path in roots:
        try:
            root_key = winreg.OpenKey(hive, path)
        except OSError:
            continue
        with root_key:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(root_key, i)
                    i += 1
                except OSError:
                    break
                low = sub.lower()
                if not low.endswith('.exe') or low in _SKIP_EXE:
                    continue
                try:
                    with winreg.OpenKey(root_key, sub) as sk:
                        target, _ = winreg.QueryValueEx(sk, None)  # valor (default)
                except OSError:
                    continue
                target = (target or '').strip().strip('"')
                if not target or not os.path.exists(target):
                    continue
                display = sub[:-4]  # tira .exe
                if _is_noise(display):
                    continue
                out[_slug(display)] = {'name': display, 'target': target}
    return out


def _discover_start_menu() -> dict:
    out: dict = {}
    if sys.platform != 'win32':
        return out
    for base in _START_MENUS:
        if not base or not os.path.isdir(base):
            continue
        for lnk in glob.glob(os.path.join(base, '**', '*.lnk'), recursive=True):
            low_path = lnk.lower()
            if any(part in low_path for part in _SKIP_PATH_PARTS):
                continue
            name = os.path.splitext(os.path.basename(lnk))[0]
            if _is_noise(name):
                continue
            slug = _slug(name)
            if not slug or slug in out:
                continue
            out[slug] = {'name': name, 'target': lnk}
    return out


def _load_user_config() -> dict:
    if not os.path.exists(_USER_CONFIG):
        return {}
    try:
        with open(_USER_CONFIG, encoding='utf-8') as f:
            return (json.load(f).get('apps') or {})
    except Exception:
        return {}


def build_catalog(force: bool = False) -> dict:
    """
    Monta (e cacheia) o catálogo {slug: {name, target}}. App Paths vence o Menu
    Iniciar em colisão de slug (caminho de .exe é mais direto). Depois aplica a
    curadoria do usuário (add sobrescreve, hide remove).
    """
    global _cache
    if _cache is not None and not force:
        return _cache

    catalog: dict = {}
    catalog.update(_discover_start_menu())
    catalog.update(_discover_app_paths())

    cfg = _load_user_config()
    for alias, target in (cfg.get('add') or {}).items():
        if target:
            catalog[_slug(alias)] = {'name': alias, 'target': target}
    for hidden in (cfg.get('hide') or []):
        catalog.pop(_slug(hidden), None)

    _cache = catalog
    return catalog


def list_apps() -> list[dict]:
    """Apps do catálogo (ordenados por nome) — usado para injetar AVAILABLE APPS no prompt."""
    return sorted(build_catalog().values(), key=lambda a: a['name'].lower())


def resolve(query: str) -> dict | None:
    """
    Resolve o alias/nome pedido pelo LLM contra o catálogo, em camadas:
      1) match exato por slug;
      2) prefixo em qualquer direção (ex: 'firefox' ~ 'firefoxdeveloper');
      3) containment com tamanho mínimo 4 (ex: 'vscode' contém 'code'), evitando que
         slugs curtos como 'ea' casem dentro de 'steam'.
    None se não houver match.
    """
    if not query:
        return None
    catalog = build_catalog()
    s = _slug(query)
    if not s:
        return None
    if s in catalog:
        return catalog[s]
    items = list(catalog.items())
    for k, app in items:
        if k.startswith(s) or s.startswith(k):
            return app
    if len(s) >= 4:
        for k, app in items:
            if s in k or (len(k) >= 4 and k in s):
                return app
    return None
