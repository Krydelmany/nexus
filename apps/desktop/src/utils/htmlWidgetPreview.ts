import type { WidgetSize } from 'shared-types'
import { DEVICE_CSS_VARS_CSS } from './deviceTokens'

/**
 * Porta fiel do dimensionamento e do srcDoc de apps/device/src/components/widgets/
 * HtmlWidget.tsx — a prévia expandida do RightPanel precisa montar o widget HTML
 * exatamente nas dimensões nativas do device (a mesma matemática que o LLM assume ao
 * gerar o HTML, documentada em prompts/system_prompt.py), e só então escalar
 * visualmente para caber na célula menor do desktop.
 */

const TOTAL_WIDTH = 780
const GAP = 8
const ROW_HEIGHT = 120
const ROW_GAP = 8

export const SIZE_HEIGHT: Record<WidgetSize, number> = {
  small: 120,
  medium: 120,
  tall: ROW_HEIGHT * 2 + ROW_GAP, // 248
  large: ROW_HEIGHT * 2 + ROW_GAP, // 248
  full: 120,
  screen: ROW_HEIGHT * 4 + ROW_GAP * 3, // 504
}

export const SIZE_COL_SPAN: Record<WidgetSize, number> = {
  small: 1,
  medium: 2,
  tall: 1,
  large: 2,
  full: 4,
  screen: 4,
}

export function calcWidth(colSpan: number, layoutColumns: number): number {
  const colWidth = (TOTAL_WIDTH - (layoutColumns - 1) * GAP) / layoutColumns
  return Math.round(colSpan * colWidth + (colSpan - 1) * GAP)
}

// Auto-fit: mede o conteúdo real e aplica scale<1 só se exceder o iframe — igual ao
// harness do device real, garante que a prévia nunca mostre algo cortado que na
// verdade caberia (ou vice-versa).
function autofitScript(w: number, h: number): string {
  return `<script>
(function () {
  var W = ${w}, H = ${h};
  var de = document.documentElement, b = document.body, B = b.style, raf = 0;
  var ORIG = { h: B.height, ov: B.overflow };

  try {
    var bg = getComputedStyle(b).backgroundColor;
    if (bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent') de.style.background = bg;
  } catch (e) {}

  function expandScrollers() {
    var n = b.querySelectorAll('*');
    for (var i = 0; i < n.length; i++) {
      var cs = getComputedStyle(n[i]);
      if (/(auto|scroll)/.test(cs.overflowY + ' ' + cs.overflowX)) {
        n[i].style.overflow = 'visible';
        n[i].style.maxHeight = 'none';
        n[i].style.flexShrink = '0';
      }
    }
  }

  function fit() {
    raf = 0;
    try {
      expandScrollers();
      B.transform = 'none';
      B.height = 'auto'; B.overflow = 'visible';
      var ai = B.alignItems, jc = B.justifyContent, ac = B.alignContent;
      B.alignItems = 'flex-start'; B.justifyContent = 'flex-start'; B.alignContent = 'flex-start';
      var sw = b.scrollWidth, sh = b.scrollHeight;
      B.alignItems = ai; B.justifyContent = jc; B.alignContent = ac;
      var s = Math.min(W / sw, H / sh, 1);
      if (s < 1 && isFinite(s) && s > 0) {
        B.transformOrigin = 'top center';
        B.transform = 'scale(' + s + ')';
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

function themeToCss(theme?: Record<string, string>): string {
  if (!theme) return ''
  return Object.entries(theme)
    .filter(([k]) => k.startsWith('--'))
    .map(([k, v]) => `${k}: ${v};`)
    .join('\n      ')
}

export function buildHtmlPreviewSrcDoc(html: string, w: number, h: number, theme?: Record<string, string>): string {
  const themeCss = themeToCss(theme)
  return `<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    :root {
      ${DEVICE_CSS_VARS_CSS}
      ${themeCss}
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
