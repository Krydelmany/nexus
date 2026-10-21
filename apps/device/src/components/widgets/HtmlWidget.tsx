import { useRef, useState, useEffect } from 'react'
import type { HtmlWidget as HtmlWidgetData, HtmlWidgetState, WidgetSize } from 'shared-types'
// Geometria canônica do device (800×480) + tokens do design system — fonte única em shared-types
import {
  DEVICE_THEME_CSS,
  DEVICE_THEME_TOKENS_LIGHT,
  SIZE_HEIGHT,
  SIZE_COL_SPAN,
  calcWidgetWidth as calcWidth,
  isThemeAdaptiveHtml,
} from 'shared-types'
import { normalizeHtmlWidgetState } from '../../utils/htmlWidgetState'
import { WidgetEmpty } from './InstrumentParts'

// CSS variables do design system injetadas no :root do iframe
const CSS_VARS = DEVICE_THEME_CSS

/**
 * Auto-fit injetado pelo HARNESS (não pelo LLM): mede o conteúdo REAL e aplica
 * transform:scale(<1) quando ele excede o iframe, garantindo que NADA seja cortado
 * — no pior caso o widget encolhe um pouco em vez de perder conteúdo.
 *
 * Pontos-chave (cada um cobre um jeito de a medição dar errado):
 *  - Solta a altura do body (height:auto, overflow:visible) antes de medir: o body
 *    gerado pelo LLM é fixo + overflow:hidden, o que ESCONDERIA o excesso da medição.
 *  - expandScrollers(): neutraliza qualquer container com overflow auto/scroll. O
 *    device é um painel de toque SEM rolagem — conteúdo "rolável" fica escondido pra
 *    sempre. Não toca em overflow:hidden (decorativo: cantos arredondados, badges).
 *  - Mede com alinhamento flex-start temporário porque scrollHeight não enxerga
 *    overflow ACIMA do topo quando o body está centralizado (align-items:center).
 *  - Se couber (scale==1): devolve o body ao original — preserva designs que
 *    preenchem a altura via flex:1 / justify-content (não regride o que já estava ok).
 *  - Widgets comuns re-medem conteúdo dinâmico (relógio, contador, lista). Em
 *    widgets screen, a escala é estabilizada após o carregamento para que abas não
 *    alterem visualmente o viewport inteiro.
 */
function autofitScript(w: number, h: number, stabilizeViewport: boolean): string {
  return `<script>
(function () {
  var W = ${w}, H = ${h};
  var de = document.documentElement, b = document.body, B = b.style, raf = 0;
  var stableViewport = ${stabilizeViewport ? 'true' : 'false'}, viewportLocked = false;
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
    if (viewportLocked) return;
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

  function schedule() { if (!viewportLocked && !raf) raf = requestAnimationFrame(fit); }
  schedule();
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(schedule);
  window.addEventListener('load', schedule);
  setTimeout(schedule, 150);
  setTimeout(function () {
    fit();
    if (stableViewport) viewportLocked = true;
  }, 500);
  if (!stableViewport) {
    try { new MutationObserver(schedule).observe(b, { childList: true, subtree: true, characterData: true }); } catch (e) {}
  }
})();
</script>`
}

/**
 * Converte o `theme` do layout (overrides de CSS vars derivados do perfil ativo) em
 * linhas CSS. Injetado DEPOIS de CSS_VARS no :root do iframe para sobrescrever — o
 * iframe é um documento separado, então var() não cruza a fronteira: a injeção é manual.
 */
function themeToCss(theme?: Record<string, string>): string {
  if (!theme) return ''
  return Object.entries(theme)
    .filter(([k]) => k.startsWith('--'))
    .map(([k, v]) => `${k}: ${v};`)
    .join('\n      ')
}

function buildSrcDoc(html: string, w: number, h: number, themeCss: string): string {
  return `<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src data:;">
  <style>
    :root {
      ${CSS_VARS}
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
<body>${html}${autofitScript(w, h, h === SIZE_HEIGHT.screen)}</body>
</html>`
}

export function HtmlWidget({
  widget,
  effectiveCols,
  layoutColumns = 2,
  onConfigEdit,
  onStateSave,
  theme,
  mode = 'dark',
}: {
  widget: HtmlWidgetData
  effectiveCols?: number
  layoutColumns?: number
  onConfigEdit?: (w: HtmlWidgetData) => void
  onStateSave?: (widgetId: string, state: HtmlWidgetState) => void
  theme?: Record<string, string>
  mode?: 'light' | 'dark'
}) {
  // Widget que pinta só com tokens acompanha o modo claro: os tokens claros entram
  // no iframe e o tema do perfil (acessibilidade) continua por cima, como no DeviceScreen.
  const frameTheme = mode === 'light' && isThemeAdaptiveHtml(widget.html)
    ? { ...DEVICE_THEME_TOKENS_LIGHT, ...theme }
    : theme
  const size = (widget.size ?? 'medium') as WidgetSize
  const h = SIZE_HEIGHT[size] ?? 120
  const colSpan = effectiveCols ?? SIZE_COL_SPAN[size] ?? 1
  const w = calcWidth(colSpan, layoutColumns)

  const iframeRef = useRef<HTMLIFrameElement>(null)
  const [iframeReady, setIframeReady] = useState(false)

  const sendConfig = () => {
    if (widget._config) {
      iframeRef.current?.contentWindow?.postMessage(
        { type: 'nexus_config', config: widget._config }, '*'
      )
    }
  }

  const sendState = () => {
    iframeRef.current?.contentWindow?.postMessage(
      { type: 'nexus_state_restore', state: widget._state ?? {} }, '*'
    )
  }

  const handleLoad = () => {
    setIframeReady(true)
    sendConfig()
    sendState()
  }

  useEffect(() => {
    if (iframeReady) sendConfig()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [iframeReady, widget._config])

  useEffect(() => {
    if (iframeReady) sendState()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [iframeReady, widget._state])

  useEffect(() => {
    if (!onStateSave) return
    const handleMessage = (event: MessageEvent) => {
      if (event.source !== iframeRef.current?.contentWindow) return
      if (event.data?.type !== 'nexus_state_save') return
      const state = normalizeHtmlWidgetState(event.data.state)
      if (!state) {
        console.warn(`[device] Estado HTML inválido ignorado (${widget.id})`)
        return
      }
      onStateSave(widget.id, state)
    }
    window.addEventListener('message', handleMessage)
    return () => window.removeEventListener('message', handleMessage)
  }, [onStateSave, widget.id])

  const hasConfig = !!widget._config_schema?.length
  const hasHtml = !!widget.html?.trim()

  return (
    // Wrapper externo relativo — sem overflow:hidden para não clipar o botão ⚙️
    <div style={{ position: 'relative', width: '100%', height: h, flexShrink: 0 }}>
      {hasConfig && onConfigEdit && (
        <button
          type="button"
          onPointerUp={() => onConfigEdit(widget)}
          aria-label="Configurar widget"
          className="touchable"
          style={{
            position: 'absolute', top: 8, right: 8, zIndex: 10,
            width: 30, height: 30,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            borderRadius: 9, background: 'var(--surface-2)',
            border: '1px solid rgba(255,255,255,0.12)',
            color: 'var(--text-secondary)', cursor: 'pointer',
          }}
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="12" cy="12" r="3"/>
            <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>
          </svg>
        </button>
      )}
      {/* Inner div com overflow:hidden — o iframe não pode vazar */}
      {hasHtml ? (
        <div style={{ width: '100%', height: h, borderRadius: 26, overflow: 'hidden', background: 'var(--surface-1)', border: '1px solid rgba(255,255,255,0.07)' }}>
          <iframe
            ref={iframeRef}
            srcDoc={buildSrcDoc(widget.html, w, h, themeToCss(frameTheme))}
            onLoad={handleLoad}
            sandbox="allow-scripts"
            width={w}
            height={h}
            // O device declara `color-scheme: dark`; o documento do widget não declara nada.
            // Sem `normal` aqui o navegador pinta um fundo BRANCO opaco atrás do iframe, e um
            // widget de fundo transparente aparece branco em vez de mostrar o card escuro.
            style={{ border: 'none', display: 'block', colorScheme: 'normal' }}
            title={widget.label ?? 'Widget personalizado'}
          />
        </div>
      ) : (
        <div
          className="widget-card h-full"
          style={{ background: 'var(--surface-1)', border: '1px solid rgba(255,255,255,0.07)', display: 'flex', padding: 10 }}
        >
          <WidgetEmpty title="Widget vazio" hint={onConfigEdit && hasConfig ? 'Toque em ⚙ para configurar' : 'Gere o conteúdo no app'} compact={h <= SIZE_HEIGHT.small} />
        </div>
      )}
    </div>
  )
}
