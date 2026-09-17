/**
 * Utilitários compartilhados para widgets com skin HTML (iframe sandboxed + postMessage).
 *
 * Usado por: MediaPlayerWidget, SystemMonitorWidget, ButtonGridWidget.
 * Dimensões em px vêm da geometria canônica de shared-types (SIZE_HEIGHT/calcWidgetWidth).
 */
import { DEVICE_THEME_CSS } from 'shared-types'

// Tokens do design system + alias do system monitor — fonte única em shared-types.
export const SKIN_CSS_VARS = `${DEVICE_THEME_CSS}
  --sysmon-accent: var(--stat-cyan);`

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
