/**
 * Utilitários compartilhados para widgets com skin HTML (iframe sandboxed + postMessage).
 *
 * Usado por: MediaPlayerWidget, SystemMonitorWidget, ButtonGridWidget.
 * Dimensões em px vêm da geometria canônica de shared-types (SIZE_HEIGHT/calcWidgetWidth).
 */

export const SKIN_CSS_VARS = `
  --bg: #0c0c0e;
  --surface-1: #1a1a1d;
  --surface-2: #232326;
  --surface-3: #2d2d31;
  --border: #2d2d31;
  --text-primary: #ececef;
  --text-secondary: #a0a0a8;
  --text-tertiary: #6b6b73;
  --text-disabled: #4a4a52;
  --accent: #0A84FF;
  --stat-cyan: #22D3EE;
  --sysmon-accent: var(--stat-cyan);
  --success: #22C55E;
  --error: #EF4444;
  --timer-orange: #F59E0B;
  --font-sans: 'Inter', sans-serif;
  --font-mono: 'JetBrains Mono', monospace;
`

function themeToCss(theme?: Record<string, string>): string {
  if (!theme) return ''
  return Object.entries(theme)
    .filter(([key]) => key.startsWith('--'))
    .map(([key, value]) => `${key}: ${value};`)
    .join('\n      ')
}

// Skins também vivem em iframe. Quando um perfil amplia os tokens usados pelo
// HTML, mede o conteúdo e reduz somente o necessário para impedir clipping.
function autofitScript(w: number, h: number): string {
  return `<script>
(function () {
  var W = ${w}, H = ${h}, b = document.body, B = b.style, raf = 0;
  var ORIG = { h: B.height, ov: B.overflow };
  function fit() {
    raf = 0;
    try {
      B.transform = 'none'; B.height = 'auto'; B.overflow = 'visible';
      var sw = b.scrollWidth, sh = b.scrollHeight;
      var s = Math.min(W / sw, H / sh, 1);
      if (s < 1 && isFinite(s) && s > 0) {
        B.transformOrigin = 'top center'; B.transform = 'scale(' + s + ')';
      } else {
        B.height = ORIG.h; B.overflow = ORIG.ov; B.transform = 'none';
      }
    } catch (e) {}
  }
  function schedule() { if (!raf) raf = requestAnimationFrame(fit); }
  schedule();
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(schedule);
  window.addEventListener('load', schedule);
  setTimeout(schedule, 150); setTimeout(schedule, 500);
  try { new MutationObserver(schedule).observe(b, { childList: true, subtree: true, characterData: true }); } catch (e) {}
})();
</script>`
}

export function buildSkinSrcDoc(
  html: string,
  w: number,
  h: number,
  theme?: Record<string, string>,
): string {
  return `<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    :root {
      ${SKIN_CSS_VARS}
      ${themeToCss(theme)}
      --widget-width: ${w}px;
      --widget-height: ${h}px;
    }
    *, *::before, *::after { box-sizing: border-box; }
    html, body {
      margin: 0; padding: 0;
      width: ${w}px; height: ${h}px;
      overflow: hidden;
      position: relative;
    }
  </style>
</head>
<body>${html}${autofitScript(w, h)}</body>
</html>`
}
