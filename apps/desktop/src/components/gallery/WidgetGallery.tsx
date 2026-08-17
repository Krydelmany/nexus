import { useEffect, useRef, useState } from 'react'
import type { Widget, WidgetSize } from 'shared-types'
import { DEFAULT_WIDGET_SIZE, WIDGET_SIZE_DIMENSIONS } from 'shared-types'
import type { QuickAction, QuickActionResult } from '../../types/desktop'
import { useTheme } from '../../contexts/ThemeContext'
import { WidgetMiniature } from '../widgets/DeviceMiniature'
import { AppDeckModal } from './AppDeckModal'

/**
 * WidgetGallery — página "Widgets": catálogo dos widgets pré-prontos.
 *
 * Cada card mostra um preview com dados de amostra (reusa DeviceWidget, o mesmo
 * espelho visual do RightPanel), chips de tamanho SELECIONÁVEIS (o padrão vem de
 * DEFAULT_WIDGET_SIZE — fonte única em shared-types) e o estado real no device:
 *   - singleton (media/timer/pomodoro/system): instalado → "Remover do device";
 *   - multi-instância (clima/indicadores/lembretes/decks): adicionar sempre
 *     disponível + chips por instância com remoção individual.
 * Todo resultado (sucesso/duplicado/erro) aparece in-place no card — o chat
 * continua registrando a operação, mas a página não depende dele.
 * O card "Deck de Programas" abre o AppDeckModal (catálogo Tier 2 via /api/apps).
 */

type GalleryItem = {
  key: string
  name: string
  description: string
  quickAction: QuickAction
  // Tamanhos que fazem sentido para o tipo (o padrão vem de DEFAULT_WIDGET_SIZE)
  sizes: WidgetSize[]
  preview: Widget
  // Só um no layout? (espelha is_singleton do plugin — o backend é quem garante)
  singleton: boolean
  // Identifica instâncias deste item no layout atual do device
  match: (w: Widget) => boolean
}

const ERROR_RED = '#FF453A'

const GALLERY_ITEMS: GalleryItem[] = [
  {
    key: 'media',
    name: 'Controle de Mídia',
    description: 'Player com capa, controles e volume — sincroniza com o que toca no PC (SMTC).',
    quickAction: { namespace: 'media', action: 'create', args: {} },
    // Só 'large': o player nativo é desenhado p/ o orçamento de 210px
    // (arte 90 + controles + progresso + volume) — em 100px ele corta.
    sizes: ['large'],
    singleton: true,
    match: w => w.type === 'media_player',
    preview: {
      id: 'gallery-media', type: 'media_player', label: 'Mídia',
      title: 'Midnight City', artist: 'M83', album: 'Hurry Up, We\'re Dreaming',
      playing: true, position_s: 94, duration_s: 243, volume: 40,
      actions: {
        play_pause: { command: 'media.play_pause' },
        next: { command: 'media.next' },
        previous: { command: 'media.previous' },
        set_volume: { command: 'media.set_volume' },
        seek: { command: 'media.seek' },
      },
    },
  },
  {
    key: 'timer',
    name: 'Timer',
    description: 'Contagem regressiva com anel de progresso — toque no card inicia/pausa.',
    quickAction: { namespace: 'timer', action: 'create', args: { duration: 1500, label: 'Timer 25 min' } },
    sizes: ['small', 'medium', 'large'],
    singleton: true,
    match: w => w.type === 'timer',
    preview: {
      id: 'gallery-timer', type: 'timer', label: 'Timer 25 min',
      mode: 'countdown', duration: 1500, remaining: 1130, running: true,
    },
  },
  {
    key: 'pomodoro',
    name: 'Pomodoro',
    description: 'Ciclos de foco e pausa com fases e sessões — a técnica completa, não um timer.',
    quickAction: { namespace: 'pomodoro', action: 'create', args: {} },
    sizes: ['large'],
    singleton: true,
    match: w => w.type === 'pomodoro',
    preview: {
      id: 'gallery-pomodoro', type: 'pomodoro', label: 'Pomodoro',
      phase: 'focus', remaining: 1130, running: true,
      sessions_completed: 1, total_sessions: 4,
      work_duration: 1500, short_break_duration: 300, long_break_duration: 900,
      auto_advance: false,
    },
  },
  {
    key: 'system',
    name: 'Monitor do Sistema',
    description: 'CPU, RAM, rede e disco em tempo real, com histórico em gráfico.',
    quickAction: { namespace: 'system_stats', action: 'get', args: {} },
    sizes: ['medium', 'large'],
    singleton: true,
    match: w => w.type === 'system_monitor',
    preview: {
      id: 'gallery-sysmon', type: 'system_monitor', label: 'Sistema',
      cpu_percent: 34.2, ram_used_mb: 11468, ram_total_mb: 16384,
      net_sent_mb: 2.1, net_recv_mb: 8.4, disk_used_gb: 412, disk_total_gb: 931,
    },
  },
  {
    key: 'weather',
    name: 'Clima',
    description: 'Hero card com condição real, dia/noite e previsão de 3 dias (São Paulo por padrão).',
    quickAction: { namespace: 'weather', action: 'get', args: { city: 'São Paulo' } },
    sizes: ['large'],
    singleton: false,
    match: w => w.type === 'weather',
    preview: {
      id: 'gallery-weather', type: 'weather', label: 'São Paulo',
      city: 'São Paulo', value: '24', unit: '°C', condition: 'clear', is_day: true,
      temp_trend: 'up', interval: 600,
      forecast: [{ label: 'SEX', temp: 24 }, { label: 'SAB', temp: 24 }, { label: 'DOM', temp: 26 }],
    },
  },
  {
    key: 'bitcoin',
    name: 'Preço do Bitcoin',
    description: 'Indicador HTTP com atualização periódica e sparkline (CoinGecko).',
    quickAction: { namespace: 'http_monitor', action: 'create', args: { url: 'https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd', json_path: 'bitcoin.usd', label: 'Bitcoin', unit: 'USD', interval: 60 } },
    sizes: ['small', 'medium'],
    singleton: false,
    match: w => w.type === 'stat' && w.label === 'Bitcoin',
    preview: {
      id: 'gallery-btc', type: 'stat', label: 'Bitcoin',
      value: '97432', unit: 'USD', interval: 60, last_updated: 'agora',
    },
  },
  {
    key: 'dolar',
    name: 'Cotação do Dólar',
    description: 'Indicador HTTP do câmbio USD→BRL (AwesomeAPI).',
    quickAction: { namespace: 'http_monitor', action: 'create', args: { url: 'https://economia.awesomeapi.com.br/json/last/USD-BRL', json_path: 'USDBRL.bid', label: 'Dólar', unit: 'BRL', interval: 60 } },
    sizes: ['small', 'medium'],
    singleton: false,
    match: w => w.type === 'stat' && w.label === 'Dólar',
    preview: {
      id: 'gallery-usd', type: 'stat', label: 'Dólar',
      value: '5.43', unit: 'BRL', interval: 60, last_updated: 'agora',
    },
  },
  {
    key: 'reminder',
    name: 'Lembrete Diário',
    description: 'Lembrete recorrente nativo — destaca na hora, persiste e reseta à meia-noite.',
    quickAction: { namespace: 'reminder', action: 'create', args: { title: 'Beber água', time: '15:00' } },
    sizes: ['medium', 'large'],
    singleton: false,
    match: w => w.type === 'reminder',
    preview: {
      id: 'gallery-reminder', type: 'reminder', label: 'Beber água',
      title: 'Beber água', time: '15:00', done: false, due: false,
    },
  },
  {
    key: 'deck',
    name: 'Deck de Botões',
    description: 'Grade estilo Stream Deck com comandos reais — o exemplo combina mídia e perfis. Todos os decks do device aparecem aqui.',
    quickAction: { namespace: 'controls', action: 'deck_create', args: { label: 'Modo Foco', columns: 3, buttons: [
      { label: 'Pausar mídia', command: 'media.play_pause', icon: '⏸️' },
      { label: 'Perfil Foco', command: 'system.set_profile', args: { profile: 'ana-pro' }, icon: '🎯' },
      { label: 'Restaurar Perfil', command: 'system.set_profile', args: { profile: 'default' }, icon: '🔄' },
    ] } },
    sizes: ['tall', 'large', 'full', 'screen'],
    singleton: false,
    match: w => w.type === 'button_grid',
    preview: {
      id: 'gallery-deck', type: 'button_grid', label: 'Modo Foco', columns: 3,
      buttons: [
        { label: 'Pausar mídia', icon: '⏸️', action: { command: 'media.play_pause' } },
        { label: 'Perfil Foco', icon: '🎯', action: { command: 'system.set_profile' } },
        { label: 'Restaurar', icon: '🔄', action: { command: 'system.set_profile' } },
      ],
    },
  },
]

// Preview do card "Deck de Programas" — só amostra visual, o deck real nasce no modal.
const APP_DECK_PREVIEW: Widget = {
  id: 'gallery-app-deck', type: 'button_grid', label: 'Programas', columns: 3,
  buttons: [
    { label: 'Spotify', icon: '🎵', action: { command: 'app.open' } },
    { label: 'Discord', icon: '💬', action: { command: 'app.open' } },
    { label: 'Navegador', icon: '🌐', action: { command: 'app.open' } },
  ],
}
const APP_DECK_KEY = 'app-deck'

function sizeLabel(size: WidgetSize): string {
  const { cols, rows } = WIDGET_SIZE_DIMENSIONS[size]
  return `${size} ${cols}×${rows}`
}

type Feedback = { kind: 'success' | 'error' | 'info'; text: string }

export function WidgetGallery({ handleQuickAction, removeWidget, deviceWidgets, isGenerating }: {
  handleQuickAction: (qa: QuickAction, label?: string, size?: WidgetSize) => Promise<QuickActionResult>
  removeWidget: (widgetId: string, label?: string) => Promise<QuickActionResult>
  deviceWidgets: Widget[]
  isGenerating: boolean
}) {
  const { T } = useTheme()
  const [selectedSizes, setSelectedSizes] = useState<Record<string, WidgetSize>>({})
  const [feedback, setFeedback] = useState<Record<string, Feedback>>({})
  const [busyKey, setBusyKey] = useState<string | null>(null)
  const [appDeckOpen, setAppDeckOpen] = useState(false)
  const timeouts = useRef<Record<string, ReturnType<typeof setTimeout>>>({})

  useEffect(() => {
    const pending = timeouts.current
    return () => { Object.values(pending).forEach(clearTimeout) }
  }, [])

  const flash = (key: string, fb: Feedback) => {
    setFeedback(prev => ({ ...prev, [key]: fb }))
    clearTimeout(timeouts.current[key])
    // Erros ficam mais tempo na tela; sucesso/info somem sozinhos.
    timeouts.current[key] = setTimeout(() => {
      setFeedback(prev => {
        const next = { ...prev }
        delete next[key]
        return next
      })
    }, fb.kind === 'error' ? 7000 : 3500)
  }

  const resultToFeedback = (key: string, result: QuickActionResult, successText: string) => {
    if (result.status === 'success') flash(key, { kind: 'success', text: successText })
    else if (result.status === 'duplicate') flash(key, { kind: 'info', text: result.message ?? 'Já existe no device.' })
    else flash(key, { kind: 'error', text: result.message ?? 'Algo deu errado — tente de novo.' })
  }

  const handleAdd = async (item: GalleryItem) => {
    if (busyKey || isGenerating) return
    setBusyKey(item.key)
    const result = await handleQuickAction(item.quickAction, item.name, selectedSizes[item.key])
    setBusyKey(null)
    resultToFeedback(item.key, result, 'Adicionado ao device ✓')
  }

  const handleRemove = async (key: string, widget: Widget, fallbackName: string) => {
    if (busyKey || isGenerating) return
    setBusyKey(key)
    const result = await removeWidget(widget.id, widget.label || fallbackName)
    setBusyKey(null)
    resultToFeedback(key, result, 'Removido do device ✓')
  }

  const handleDeckAdd = async (qa: QuickAction, label: string, size: WidgetSize): Promise<QuickActionResult> => {
    const result = await handleQuickAction(qa, label, size)
    if (result.status === 'success') flash(APP_DECK_KEY, { kind: 'success', text: `Deck "${label}" adicionado ✓` })
    return result
  }

  const feedbackColor = (fb: Feedback) =>
    fb.kind === 'success' ? T.green : fb.kind === 'error' ? ERROR_RED : T.cyan

  const cardStyle = (i: number) => ({
    background: T.s1, border: `1px solid ${T.border}`, borderRadius: 12,
    display: 'flex', flexDirection: 'column' as const, overflow: 'hidden',
    animation: 'msgIn 460ms cubic-bezier(0.16,1,0.3,1) both',
    animationDelay: `${Math.min(i, 8) * 45}ms`,
  })

  const actionButtonStyle = (disabled: boolean, danger = false) => ({
    padding: '8px 12px', borderRadius: 9, fontSize: 'calc(12px * var(--ui-scale, 1))', fontWeight: 600,
    background: danger ? 'rgba(255, 69, 58, 0.10)' : T.violetG,
    color: danger ? ERROR_RED : T.violet2,
    border: `1px solid ${danger ? 'rgba(255, 69, 58, 0.35)' : T.borderV}`,
    cursor: disabled ? 'not-allowed' : 'pointer',
    opacity: disabled ? 0.5 : 1,
  })

  return (
    <div className="nexus-scroll" style={{ flex: 1, overflowY: 'auto', padding: 24, background: T.bg, display: 'flex', flexDirection: 'column', gap: 20 }}>

      {/* Header */}
      <div style={{ animation: 'msgIn 460ms cubic-bezier(0.16,1,0.3,1) both' }}>
        <h2 style={{ margin: 0, fontSize: 'calc(14px * var(--ui-scale, 1))', fontWeight: 600, color: T.t1, display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ width: 6, height: 6, borderRadius: '50%', background: T.violet2, boxShadow: `0 0 7px ${T.violet2}` }} />
          Galeria de Widgets
        </h2>
        <p style={{ margin: '4px 0 0 14px', fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t3 }}>
          Widgets pré-prontos, sem passar pelo LLM — escolha o tamanho e adicione. O que já está no device pode ser removido daqui.
          Para variações (cidade, duração, conteúdo), peça no chat.
        </p>
      </div>

      {/* Grid de cards */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: 16 }}>
        {GALLERY_ITEMS.map((item, i) => {
          const defaultSize = DEFAULT_WIDGET_SIZE[item.preview.type]
          const selected = selectedSizes[item.key] ?? defaultSize
          const instances = deviceWidgets.filter(item.match)
          const installed = instances.length > 0
          const isBusy = busyKey === item.key
          const disabled = isGenerating || (busyKey !== null && !isBusy)
          const fb = feedback[item.key]
          return (
            <div key={item.key} style={cardStyle(i)}>
              {/* Preview em miniatura fiel (px reais do device × scale) — muda
                  junto com o chip de tamanho selecionado */}
              <div style={{ background: '#050507', padding: 12, height: 168, display: 'flex' }}>
                <WidgetMiniature widget={item.preview} size={selected} />
              </div>

              {/* Nome + estado no device + descrição */}
              <div style={{ padding: '12px 14px', display: 'flex', flexDirection: 'column', gap: 8, flex: 1 }}>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <span style={{ fontSize: 'calc(13px * var(--ui-scale, 1))', fontWeight: 600, color: T.t1, flex: 1 }}>{item.name}</span>
                    {installed && (
                      <span style={{
                        fontSize: 'calc(9.5px * var(--ui-scale, 1))', fontWeight: 600, color: T.green, letterSpacing: '0.04em',
                        display: 'flex', alignItems: 'center', gap: 4, whiteSpace: 'nowrap',
                      }}>
                        <span style={{ width: 5, height: 5, borderRadius: '50%', background: T.green, boxShadow: `0 0 6px ${T.green}` }} />
                        {instances.length > 1 ? `${instances.length} no device` : 'no device'}
                      </span>
                    )}
                  </div>
                  <p style={{ margin: '3px 0 0', fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t3, lineHeight: 1.45 }}>{item.description}</p>
                </div>

                {/* Tamanhos selecionáveis (o padrão vem marcado) */}
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, alignItems: 'center' }}>
                  {item.sizes.map(size => {
                    const isSelected = size === selected
                    const isDefault = size === defaultSize
                    return (
                      <button
                        key={size}
                        onClick={() => setSelectedSizes(prev => ({ ...prev, [item.key]: size }))}
                        aria-pressed={isSelected}
                        title={isDefault ? 'Tamanho padrão' : 'Adicionar neste tamanho'}
                        style={{
                          fontSize: 'calc(9.5px * var(--ui-scale, 1))', fontFamily: T.sans, letterSpacing: '0.03em',
                          padding: '3px 8px', borderRadius: 6, cursor: 'pointer',
                          background: isSelected ? T.violetG : T.s2,
                          color: isSelected ? T.violet2 : T.t3,
                          border: `1px solid ${isSelected ? T.borderV : T.border}`,
                        }}
                      >
                        {sizeLabel(size)}{isDefault ? ' · padrão' : ''}
                      </button>
                    )
                  })}
                </div>

                {/* Instâncias no device (multi-instância) — remoção individual */}
                {!item.singleton && installed && (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
                    {instances.map(w => (
                      <span key={w.id} style={{
                        display: 'inline-flex', alignItems: 'center', gap: 5,
                        fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t2, padding: '3px 4px 3px 9px', borderRadius: 7,
                        background: T.s2, border: `1px solid ${T.border}`,
                        maxWidth: 160,
                      }}>
                        <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {w.label || item.name}
                        </span>
                        <button
                          onClick={() => handleRemove(item.key, w, item.name)}
                          disabled={disabled || isBusy}
                          title="Remover do device"
                          style={{
                            width: 16, height: 16, borderRadius: 5, border: 'none', cursor: disabled || isBusy ? 'not-allowed' : 'pointer',
                            background: 'rgba(255, 69, 58, 0.12)', color: ERROR_RED,
                            fontSize: 'calc(11px * var(--ui-scale, 1))', lineHeight: '15px', padding: 0,
                          }}
                        >
                          ×
                        </button>
                      </span>
                    ))}
                  </div>
                )}

                {/* Ação principal: singleton instalado remove; o resto adiciona */}
                <div style={{ marginTop: 'auto', display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {item.singleton && installed ? (
                    <button
                      onClick={() => handleRemove(item.key, instances[0], item.name)}
                      disabled={disabled || isBusy}
                      className="nav-btn"
                      style={actionButtonStyle(disabled || isBusy, true)}
                    >
                      {isBusy ? 'Removendo…' : '− Remover do device'}
                    </button>
                  ) : (
                    <button
                      onClick={() => handleAdd(item)}
                      disabled={disabled || isBusy}
                      className="nav-btn"
                      style={actionButtonStyle(disabled || isBusy)}
                    >
                      {isBusy ? 'Adicionando…' : `+ Adicionar (${sizeLabel(selected).split(' ')[0]})`}
                    </button>
                  )}

                  {/* Feedback in-place — altura reservada p/ não pular o layout */}
                  <span aria-live="polite" style={{ fontSize: 'calc(10.5px * var(--ui-scale, 1))', minHeight: 14, color: fb ? feedbackColor(fb) : 'transparent' }}>
                    {fb ? (fb.kind === 'error' ? `✗ ${fb.text}` : fb.text) : '•'}
                  </span>
                </div>
              </div>
            </div>
          )
        })}

        {/* Card especial: Deck de Programas (Tier 2 — catálogo real de apps) */}
        <div key={APP_DECK_KEY} style={cardStyle(GALLERY_ITEMS.length)}>
          <div style={{ background: '#050507', padding: 12, height: 168, display: 'flex' }}>
            <WidgetMiniature widget={APP_DECK_PREVIEW} size="large" />
          </div>
          <div style={{ padding: '12px 14px', display: 'flex', flexDirection: 'column', gap: 8, flex: 1 }}>
            <div>
              <span style={{ fontSize: 'calc(13px * var(--ui-scale, 1))', fontWeight: 600, color: T.t1 }}>Deck de Programas</span>
              <p style={{ margin: '3px 0 0', fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t3, lineHeight: 1.45 }}>
                Monte um deck com os programas instalados no PC — cada botão abre o app de verdade
                (catálogo curado do Windows, sem comando inventado). O deck criado aparece em "Deck de Botões".
              </p>
            </div>
            <div style={{ marginTop: 'auto', display: 'flex', flexDirection: 'column', gap: 6 }}>
              <button
                onClick={() => setAppDeckOpen(true)}
                disabled={isGenerating || busyKey !== null}
                className="nav-btn"
                style={actionButtonStyle(isGenerating || busyKey !== null)}
              >
                Escolher programas…
              </button>
              <span aria-live="polite" style={{ fontSize: 'calc(10.5px * var(--ui-scale, 1))', minHeight: 14, color: feedback[APP_DECK_KEY] ? feedbackColor(feedback[APP_DECK_KEY]) : 'transparent' }}>
                {feedback[APP_DECK_KEY]?.text ?? '•'}
              </span>
            </div>
          </div>
        </div>
      </div>

      {appDeckOpen && (
        <AppDeckModal
          onClose={() => setAppDeckOpen(false)}
          onAdd={handleDeckAdd}
          isGenerating={isGenerating}
        />
      )}
    </div>
  )
}
