"""
Nexus Core — Descoberta de apps instalados para o open_app (Tier 2).

Windows (stdlib, sem dependência nova):
  - App Paths (registro): {exe -> caminho resolvido} — limpo e direto.
  - Atalhos .lnk do Menu Iniciar: pega apps por-usuário (Discord, Spotify, EA…) que
    não estão no App Paths.
  Não RESOLVEMOS o alvo do .lnk: guardamos o próprio caminho e lançamos com
  os.startfile(), que o shell do Windows resolve — sem injeção (caminho único).

Linux/Raspberry Pi (stdlib):
  - Arquivos .desktop de ~/.local/share/applications, /usr/local/share/applications
    e /usr/share/applications (+ XDG_DATA_DIRS). Parse manual de Name/Exec/Type/
    NoDisplay/Hidden/Terminal; field codes (%U, %f…) são removidos do Exec.
  - O lançamento usa subprocess.Popen com argv em lista (sem shell), nunca uma
    string vinda do LLM.

Catálogo: {slug -> {name, target[, argv]}}. O LLM só referencia apps deste catálogo;
o launch usa SÓ entradas do catálogo (nunca string vinda do LLM).

Curadoria do usuário em system_actions.json (gitignored), seção "apps":
  { "apps": { "add": { "Spotify": "C:\\\\caminho\\\\Spotify.exe" }, "hide": ["GetHelp"] } }
"""
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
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

# Field codes do Exec= (.desktop spec): %f/%F/%u/%U arquivos/URLs, %i ícone,
# %c nome, %k local; %d/%D/%n/%N/%v/%m estão obsoletos. %% é o escape de %.
_EXEC_FIELD_CODES = re.compile(r'%[fFuUdDnNickvm]')

_cache: dict | None = None
# Catálogo do PC recebido do Nexus Agent ({slug: {name}}, sem caminhos). Quando
# definido, substitui a descoberta local; o launch acontece no agente, não aqui.
_remote_catalog: dict | None = None


def set_remote_catalog(catalog: dict | None) -> None:
    global _remote_catalog
    _remote_catalog = catalog


def has_remote_catalog() -> bool:
    return _remote_catalog is not None


def _slug(name: str) -> str:
    return re.sub(r'[^a-z0-9]+', '', (name or '').lower())


def _is_noise(name: str) -> bool:
    return bool(_NOISE_RE.search(name or ''))


def _truthy(value: str | None) -> bool:
    return (value or '').strip().lower() == 'true'


# ── Windows ──────────────────────────────────────────────────────────────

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


# ── Linux (.desktop) ─────────────────────────────────────────────────────

def parse_exec(exec_line: str) -> list[str]:
    """Converte Exec= em argv (sem shell), removendo os field codes do spec."""
    line = (exec_line or '').strip()
    if not line:
        return []
    line = line.replace('%%', '\x00')          # protege o escape antes do strip
    line = _EXEC_FIELD_CODES.sub('', line)
    line = line.replace('\x00', '%')
    try:
        argv = shlex.split(line)
    except ValueError:
        return []
    return [arg for arg in argv if arg]


def parse_desktop_file(path: str) -> dict | None:
    """
    Lê um .desktop ([Desktop Entry]) com a stdlib e devolve o essencial:
    {name, exec_argv, try_exec, terminal, app_id}. None se não for um app
    exibível (Type != Application, NoDisplay/Hidden, Terminal, sem Name/Exec).
    A checagem de existência do executável fica em _discover_desktop_entries.
    """
    entry: dict[str, str] = {}
    section = None
    try:
        with open(path, encoding='utf-8-sig', errors='replace') as fh:
            for raw_line in fh:
                line = raw_line.strip()
                if not line or line.startswith('#'):
                    continue
                if line.startswith('[') and line.endswith(']'):
                    section = line[1:-1]
                    continue
                if section != 'Desktop Entry' or '=' not in line:
                    continue
                key, _, value = line.partition('=')
                entry[key.strip()] = value.strip()
    except OSError:
        return None

    if entry.get('Type', 'Application') != 'Application':
        return None
    if _truthy(entry.get('NoDisplay')) or _truthy(entry.get('Hidden')):
        return None
    if _truthy(entry.get('Terminal')):
        return None

    name = (entry.get('Name') or '').strip()
    if not name or _is_noise(name):
        return None

    exec_argv = parse_exec(entry.get('Exec', ''))
    if not exec_argv:
        return None

    return {
        'name': name,
        # Icon= alimenta o app_icons (deck de programas com ícone real no device)
        'icon': (entry.get('Icon') or '').strip(),
        'exec_argv': exec_argv,
        'try_exec': (entry.get('TryExec') or '').strip(),
        'terminal': False,
        'app_id': os.path.splitext(os.path.basename(path))[0],
    }


def _linux_app_dirs() -> list[str]:
    """Diretórios de .desktop, do mais específico (usuário) ao mais genérico."""
    candidates = [
        os.path.join(os.path.expanduser('~'), '.local', 'share', 'applications'),
        '/usr/local/share/applications',
        '/usr/share/applications',
    ]
    for base in (os.environ.get('XDG_DATA_DIRS') or '').split(':'):
        if base:
            candidates.append(os.path.join(base, 'applications'))
    seen: set[str] = set()
    out: list[str] = []
    for directory in candidates:
        if directory not in seen:
            seen.add(directory)
            out.append(directory)
    return out


def _exec_available(command: str) -> bool:
    if not command:
        return False
    return bool(shutil.which(command)) or os.path.exists(command)


def _discover_desktop_entries() -> dict:
    out: dict = {}
    if not sys.platform.startswith('linux'):
        return out
    for base in _linux_app_dirs():
        if not os.path.isdir(base):
            continue
        for path in sorted(glob.glob(os.path.join(base, '*.desktop'))):
            entry = parse_desktop_file(path)
            if not entry:
                continue
            if entry['try_exec'] and not _exec_available(entry['try_exec']):
                continue
            if not _exec_available(entry['exec_argv'][0]):
                continue
            slug = _slug(entry['name'])
            if not slug or slug in out:  # usuário vence o sistema em colisão
                continue
            out[slug] = {'name': entry['name'], 'target': path, 'argv': entry['exec_argv']}
    return out


# ── Catálogo ─────────────────────────────────────────────────────────────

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
    Monta (e cacheia) o catálogo {slug: {name, target[, argv]}}. No Windows, App
    Paths vence o Menu Iniciar em colisão de slug (caminho de .exe é mais direto);
    no Linux, o diretório do usuário vence o sistema. Depois aplica a curadoria
    do usuário (add sobrescreve, hide remove).
    """
    global _cache
    if _remote_catalog is not None:
        return _remote_catalog
    if _cache is not None and not force:
        return _cache

    catalog: dict = {}
    if sys.platform == 'win32':
        catalog.update(_discover_start_menu())
        catalog.update(_discover_app_paths())
    else:
        catalog.update(_discover_desktop_entries())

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


def list_catalog() -> list[tuple[str, dict]]:
    """(slug, app) ordenado por nome — o slug é a chave que o deck/ícones referenciam."""
    return sorted(build_catalog().items(), key=lambda kv: kv[1]['name'].lower())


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


def launch(app: dict) -> None:
    """
    Inicia um app do catálogo — nunca uma string vinda do LLM.
    Windows: os.startfile (o shell resolve .exe/.lnk).
    Linux: subprocess.Popen com argv em lista (sem shell), lendo o Exec= do
    .desktop quando o alvo é um arquivo .desktop.
    """
    target = (app or {}).get('target') or ''
    if sys.platform == 'win32':
        if not target:
            raise ValueError('app sem alvo')
        os.startfile(target)  # noqa: S606 — caminho do catálogo, sem shell
        return

    argv = list((app or {}).get('argv') or [])
    if not argv and target.endswith('.desktop'):
        parsed = parse_desktop_file(target)
        argv = list(parsed['exec_argv']) if parsed else []
    if not argv and target:
        argv = [target]
    if not argv:
        raise ValueError('app sem comando de lançamento')

    subprocess.Popen(
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        close_fds=True,
    )
