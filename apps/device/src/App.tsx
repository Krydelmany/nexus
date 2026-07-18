import { useState, useRef, useEffect } from 'react'
import './index.css'
import { DeviceScreen } from './components/layout/DeviceScreen'
import { DeviceStage } from './components/layout/DeviceStage'
import { DeviceConfigModal } from './components/widgets/DeviceConfigModal'
import { useDeviceController } from './hooks/useDeviceController'
import type { HtmlWidget } from 'shared-types'

// CSS vars do design system injetadas no fullscreen modal (espelha HtmlWidget.tsx)
const FS_CSS_VARS = `
  --bg: #0c0c0e; --surface-1: #1a1a1d; --surface-2: #232326; --surface-3: #2d2d31;
  --border: #2d2d31; --text-primary: #ececef; --text-secondary: #a0a0a8;
  --text-tertiary: #6b6b73; --text-disabled: #4a4a52; --accent: #0A84FF;
  --success: #22C55E; --error: #EF4444;
  --font-sans: 'Inter', sans-serif; --font-mono: 'JetBrains Mono', monospace;
`

function buildFsSrcDoc(html: string): string {
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    :root { ${FS_CSS_VARS} }
    *, *::before, *::after { box-sizing: border-box; }
    html, body { margin: 0; padding: 0; width: 100vw; height: 100vh; overflow: hidden; position: relative; background: var(--bg); }
  </style></head><body>${html}</body></html>`
}

export default function App() {
  const { layout, connected, feedback, pendingWidget, handleAction, updateWidgetConfig } = useDeviceController()
  const [configWidget, setConfigWidget] = useState<HtmlWidget | null>(null)
  const [fsHtml, setFsHtml] = useState<string | null>(null)

  // Ref garante acesso ao handleAction mais recente sem re-registrar o listener
  const handleActionRef = useRef(handleAction)
  useEffect(() => { handleActionRef.current = handleAction }, [handleAction])

  useEffect(() => {
    const handle = (e: MessageEvent) => {
      if (!e.data) return

      // Widget abre modal fullscreen (formulário, detalhes, etc.)
      if (e.data.type === 'nexus_fullscreen_open' && typeof e.data.html === 'string') {
        setFsHtml(e.data.html)
        return
      }

      // Modal fullscreen fecha e retorna dados ao widget de origem
      if (e.data.type === 'nexus_fullscreen_close') {
        setFsHtml(null)
        if (e.data.data !== undefined) {
          // Broadcast para todos os iframes — cada widget filtra pelo que é relevante
          document.querySelectorAll('iframe').forEach(f => {
            f.contentWindow?.postMessage({ type: 'nexus_return', data: e.data.data }, '*')
          })
        }
        return
      }

      // Skin de media_player envia comandos de controle (play, next, seek, etc.)
      if (typeof e.data.command === 'string') {
        handleActionRef.current({ command: e.data.command, args: e.data.args ?? {} })
      }
    }
    window.addEventListener('message', handle)
    return () => window.removeEventListener('message', handle)
  }, [])

  // Tudo (tela, modais, fullscreen) vive DENTRO do palco 800×480 — o transform do
  // stage ancora os position:fixed, então em dev os modais cobrem o palco, não a janela.
  return (
    <DeviceStage>
      <DeviceScreen
        layout={layout}
        connected={connected}
        feedback={feedback}
        pendingWidget={pendingWidget}
        onAction={handleAction}
        onConfigEdit={setConfigWidget}
      />
      {configWidget && (
        <DeviceConfigModal
          widget={configWidget}
          onSave={(id, cfg) => { updateWidgetConfig(id, cfg); setConfigWidget(null) }}
          onClose={() => setConfigWidget(null)}
        />
      )}
      {fsHtml && (
        <div style={{ position: 'fixed', inset: 0, zIndex: 200, background: '#0c0c0e' }}>
          <iframe
            srcDoc={buildFsSrcDoc(fsHtml)}
            sandbox="allow-scripts"
            style={{ width: '100%', height: '100%', border: 'none', display: 'block' }}
            title="Modal"
          />
        </div>
      )}
    </DeviceStage>
  )
}
