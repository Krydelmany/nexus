"""
Nexus Core — Ícones REAIS dos apps do catálogo (deck de programas).

O deck (`button_grid`) nasce no desktop a partir do catálogo do app_discovery, mas
até aqui cada botão virava só um emoji. Este módulo extrai o ícone real de cada app
para PNG/ícone em cache local; o desktop busca em /api/app-icons/{slug} e embute
como data URL no próprio botão (mesmo padrão do thumbnail_b64 do media_player),
então o device renderiza a imagem sem depender de rede/auth extra.

Windows: PowerShell + System.Drawing — o índice do ícone vem do shell
(SHGetFileInfo/SHGetImageList, ícones jumbo 256px quando disponíveis), com fallback
para ExtractAssociatedIcon. Funciona também com atalhos .lnk (o shell resolve o alvo,
inclusive apps da Store).

Linux/Raspberry Pi: campo Icon= do .desktop, buscado nos temas instalados
(hicolor/Adwaita e /usr/share/pixmaps), PNG preferido sobre SVG.

Segurança: o slug é validado contra o catálogo do app_discovery — nenhum caminho
vindo do frontend é lido. O cache fica em .cache/app_icons (gitignored) e a
assinatura do alvo (caminho + mtime + tamanho) invalida entradas obsoletas.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from logger import setup_logger

logger = setup_logger()

_CACHE_DIR = Path(__file__).resolve().parent / '.cache' / 'app_icons'
_INDEX_PATH = _CACHE_DIR / 'index.json'

# Versão da LÓGICA de extração: sobe quando a seleção/normalização muda, para o
# índice velho (ex: ícone de 512px escolhido pela regra antiga) ser regenerado.
_ICON_CACHE_VERSION = 2

_LOCK = threading.Lock()
_index: dict | None = None

_MEDIA_BY_SUFFIX = {
    '.png': 'image/png',
    '.svg': 'image/svg+xml',
    '.xpm': 'image/x-xpixmap',
}


# ── Windows ──────────────────────────────────────────────────────────────

# Extrai o ícone associado de um caminho (exe OU .lnk) e salva em 64×64 PNG.
# O fallback duplo (jumbo → ExtractAssociatedIcon) cobre desde Win10 antigo até
# instalações sem a lista jumbo disponível para aquele item.
_PS_SCRIPT = r'''
param([Parameter(Mandatory=$true)][string]$MapPath, [Parameter(Mandatory=$true)][string]$OutDir)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

$src = @"
using System;
using System.Drawing;
using System.Runtime.InteropServices;

public static class NexusIconExtractor
{
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct SHFILEINFO
    {
        public IntPtr hIcon;
        public int iIcon;
        public uint dwAttributes;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)] public string szDisplayName;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 80)] public string szTypeName;
    }

    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr SHGetFileInfo(string pszPath, uint dwFileAttributes, ref SHFILEINFO psfi, uint cbFileInfo, uint uFlags);

    [DllImport("shell32.dll")]
    private static extern int SHGetImageList(int iImageList, ref Guid riid, out IntPtr ppv);

    [DllImport("comctl32.dll")]
    private static extern IntPtr ImageList_GetIcon(IntPtr himl, int i, uint flags);

    [DllImport("user32.dll")]
    private static extern bool DestroyIcon(IntPtr hIcon);

    private const uint SHGFI_SYSICONINDEX = 0x000004000;
    private const int  SHIL_JUMBO = 4;
    private const int  SHIL_EXTRALARGE = 2;
    private const uint ILD_TRANSPARENT = 1;

    private static Bitmap FromImageList(string path, int list, out bool ok)
    {
        ok = false;
        var info = new SHFILEINFO();
        IntPtr res = SHGetFileInfo(path, 0, ref info, (uint)Marshal.SizeOf(info), SHGFI_SYSICONINDEX);
        if (res == IntPtr.Zero || info.iIcon == 0) return null;

        Guid iid = new Guid("46EB5926-582E-4017-9FDF-E8998DAA0950");
        IntPtr himl;
        if (SHGetImageList(list, ref iid, out himl) != 0 || himl == IntPtr.Zero) return null;

        IntPtr hicon = ImageList_GetIcon(himl, info.iIcon, ILD_TRANSPARENT);
        if (hicon == IntPtr.Zero) return null;

        try
        {
            using (Icon ico = Icon.FromHandle(hicon))
            {
                ok = true;
                return (Bitmap)ico.ToBitmap().Clone();
            }
        }
        finally
        {
            DestroyIcon(hicon);
        }
    }

    public static Bitmap Get(string path)
    {
        bool ok;
        Bitmap bmp = null;
        try { bmp = FromImageList(path, SHIL_JUMBO, out ok); } catch { }
        if (bmp == null) { try { bmp = FromImageList(path, SHIL_EXTRALARGE, out ok); } catch { } }
        if (bmp == null)
        {
            try
            {
                using (Icon ico = Icon.ExtractAssociatedIcon(path))
                {
                    if (ico != null) bmp = (Bitmap)ico.ToBitmap().Clone();
                }
            }
            catch { }
        }
        return bmp;
    }
}
"@
Add-Type -TypeDefinition $src -ReferencedAssemblies System.Drawing

function Save-NexusIcon([System.Drawing.Bitmap]$Source, [string]$Dest) {
    $size = 64
    $bmp = New-Object System.Drawing.Bitmap($size, $size)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
    $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
    $g.Clear([System.Drawing.Color]::Transparent)
    $scale = [Math]::Min($size / $Source.Width, $size / $Source.Height)
    $w = [int]($Source.Width * $scale)
    $h = [int]($Source.Height * $scale)
    $x = [int](($size - $w) / 2)
    $y = [int](($size - $h) / 2)
    $g.DrawImage($Source, $x, $y, $w, $h)
    $g.Dispose()
    $bmp.Save($Dest, [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
}

$map = Get-Content -Raw -Encoding UTF8 $MapPath | ConvertFrom-Json
foreach ($prop in $map.PSObject.Properties) {
    $slug = $prop.Name
    $target = [string]$prop.Value
    $dest = Join-Path $OutDir "$slug.png"
    try {
        $bmp = [NexusIconExtractor]::Get($target)
        if ($bmp -ne $null) {
            Save-NexusIcon $bmp $dest
            $bmp.Dispose()
        }
    } catch { }
}
'''


def _windows_extract(targets: dict[str, str]) -> None:
    """Um único processo PowerShell extrai todos os alvos pendentes."""
    if not targets:
        return
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    script_path = _CACHE_DIR / 'extract_icons.ps1'
    script_path.write_text(_PS_SCRIPT, encoding='utf-8')

    with tempfile.TemporaryDirectory(dir=_CACHE_DIR) as tmp:
        map_path = Path(tmp) / 'targets.json'
        map_path.write_text(json.dumps(targets, ensure_ascii=False), encoding='utf-8')
        creationflags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        try:
            proc = subprocess.run(
                [
                    'powershell.exe', '-NoProfile', '-NonInteractive',
                    '-ExecutionPolicy', 'Bypass', '-File', str(script_path),
                    '-MapPath', str(map_path), '-OutDir', str(_CACHE_DIR),
                ],
                capture_output=True, text=True, timeout=240,
                creationflags=creationflags,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            logger.warning('app_icons: PowerShell indisponível (%s)', exc)
            return
        if proc.returncode != 0:
            logger.warning('app_icons: extração Windows falhou rc=%s %s', proc.returncode, proc.stderr[:200])


# ── Linux (.desktop) ─────────────────────────────────────────────────────

def _linux_icon_dirs() -> list[Path]:
    bases = [
        Path(os.path.expanduser('~')) / '.local' / 'share' / 'icons',
        Path('/usr/local/share/icons'),
        Path('/usr/share/icons'),
        Path('/usr/share/pixmaps'),
    ]
    for raw in (os.environ.get('XDG_DATA_DIRS') or '').split(':'):
        if raw:
            bases.append(Path(raw) / 'icons')
    seen: set[str] = set()
    out: list[Path] = []
    for base in bases:
        key = str(base)
        if key not in seen:
            seen.add(key)
            out.append(base)
    return out


def _file_size(path: Path) -> int:
    """Tamanho seguro: symlink quebrado (comum em /usr/share/pixmaps) devolve -1."""
    try:
        return path.stat().st_size
    except OSError:
        return -1


# "hicolor/64x64/apps/foo.png" → 64. Preferimos o PNG mais próximo de 64px
# (tamanho de exibição no chip do deck): o tema costuma ter 512px, que viraria
# 175KB de data URL no layout.json.
_ICON_SIZE_RE = re.compile(r'/(\d+)x(\d+)/')


def _icon_size_rank(path: Path) -> int:
    match = _ICON_SIZE_RE.search(path.as_posix())
    if not match:
        return 10_000  # sem dimensão no caminho — fica atrás de qualquer tamanho conhecido
    px = int(match.group(1))
    return px - 64 if px >= 64 else 1_000 + (64 - px)


def _find_linux_icon(name: str) -> tuple[Path, str] | None:
    """Resolve o nome de ícone de um .desktop para um arquivo real."""
    value = (name or '').strip()
    if not value:
        return None
    direct = Path(value)
    if direct.is_absolute() and direct.is_file():
        return direct, _MEDIA_BY_SUFFIX.get(direct.suffix.lower(), 'image/png')

    candidates: list[Path] = []
    for base in _linux_icon_dirs():
        if not base.is_dir():
            continue
        if base.name == 'pixmaps':
            for ext in ('.png', '.svg', '.xpm'):
                candidates.append(base / f'{value}{ext}')
            continue
        for ext in ('.png', '.svg'):
            candidates.extend(sorted(base.glob(f'hicolor/*/apps/{value}{ext}')))
        for ext in ('.png', '.svg'):
            candidates.extend(sorted(base.glob(f'*/apps/{value}{ext}')))
            candidates.extend(sorted(base.glob(f'*/*/apps/{value}{ext}')))

    pngs = [p for p in candidates if p.suffix.lower() == '.png' and _file_size(p) >= 0]
    if pngs:
        return min(pngs, key=_icon_size_rank), 'image/png'
    svgs = [p for p in candidates if p.suffix.lower() == '.svg' and _file_size(p) >= 0]
    if svgs:
        return svgs[0], 'image/svg+xml'
    xpms = [p for p in candidates if p.suffix.lower() == '.xpm' and _file_size(p) >= 0]
    if xpms:
        return xpms[0], 'image/x-xpixmap'
    return None


def _resolve_linux_icon(app: dict) -> tuple[Path, str] | None:
    from app_discovery import parse_desktop_file

    target = str(app.get('target') or '')
    icon_name = ''
    if target.endswith('.desktop'):
        parsed = parse_desktop_file(target)
        if parsed:
            icon_name = parsed.get('icon') or ''
    if not icon_name:
        # Sem Icon= no .desktop (ou alvo não-desktop): tenta o nome do app no tema.
        icon_name = app.get('name') or ''
    return _find_linux_icon(icon_name.lower().replace(' ', '')) or _find_linux_icon(icon_name)


# ── Cache ────────────────────────────────────────────────────────────────

def _signature(app: dict) -> str:
    target = str(app.get('target') or '')
    try:
        st = os.stat(target)
        stamp = f'{st.st_mtime_ns}:{st.st_size}'
    except OSError:
        stamp = 'missing'
    argv = ' '.join(str(a) for a in (app.get('argv') or []))
    return hashlib.sha1(f'{_ICON_CACHE_VERSION}|{target}|{stamp}|{argv}'.encode('utf-8', 'replace')).hexdigest()[:16]


def _load_index() -> dict:
    global _index
    if _index is None:
        try:
            raw = json.loads(_INDEX_PATH.read_text(encoding='utf-8'))
            _index = raw if isinstance(raw, dict) else {}
        except Exception:
            _index = {}
    return _index


def _save_index() -> None:
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = _INDEX_PATH.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(_load_index(), ensure_ascii=False, indent=0), encoding='utf-8')
        tmp.replace(_INDEX_PATH)
    except OSError as exc:
        logger.warning('app_icons: falha ao salvar índice (%s)', exc)


def _ensure_locked(catalog: dict) -> None:
    """Extrai (em lote) tudo que está pendente ou obsoleto. Chamar com _LOCK."""
    index = _load_index()
    stale = {
        slug: app for slug, app in catalog.items()
        if index.get(slug, {}).get('sig') != _signature(app)
        or not (_CACHE_DIR / index.get(slug, {}).get('file', '')).is_file()
    }
    if not stale:
        return

    if sys.platform == 'win32':
        _windows_extract({
            slug: str(app.get('target') or '')
            for slug, app in stale.items()
            if app.get('target')
        })
        for slug in stale:
            png = _CACHE_DIR / f'{slug}.png'
            index[slug] = {
                'sig': _signature(catalog[slug]),
                'file': png.name,
                'media': 'image/png',
                'ok': png.is_file(),
            }
    else:
        for slug, app in stale.items():
            resolved = _resolve_linux_icon(app)
            if resolved is None:
                index[slug] = {'sig': _signature(app), 'ok': False}
                continue
            src, media = resolved
            dest = _CACHE_DIR / f'{slug}{src.suffix.lower()}'
            try:
                shutil.copyfile(src, dest)
            except OSError:
                index[slug] = {'sig': _signature(app), 'ok': False}
                continue
            index[slug] = {'sig': _signature(app), 'file': dest.name, 'media': media, 'ok': True}

    _save_index()


def get_icon(slug: str) -> tuple[Path, str] | None:
    """
    Devolve (arquivo, media_type) do ícone do slug — ou None se o app não existe
    no catálogo / não tem ícone extraível. A extração é em lote: a primeira
    chamada resolve o catálogo inteiro de uma vez (um PowerShell só no Windows).
    """
    from app_discovery import build_catalog

    catalog = build_catalog()
    if slug not in catalog:
        return None
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        _ensure_locked(catalog)
        entry = _load_index().get(slug)
        if not entry or not entry.get('ok'):
            return None
        path = _CACHE_DIR / entry.get('file', '')
        if not path.is_file():
            return None
        return path, entry.get('media', 'image/png')
