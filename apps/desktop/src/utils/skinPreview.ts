/**
 * Preview de skins na galeria do desktop.
 *
 * Reaproveita o contrato de render do device (apps/device/src/utils/skinUtils.ts):
 * iframe sandboxed com srcDoc + postMessage (nexus_media / nexus_sysmon).
 * Aqui geramos dados de EXEMPLO animados para mostrar a skin "em uso", sem
 * depender de um device conectado.
 */
import type { Widget } from 'shared-types'

// Tamanho natural do preview (escalado por CSS transform no card).
export const PREVIEW_W = 380

export function previewHeight(widgetType: string): number {
  if (widgetType === 'system_monitor') return 150
  if (widgetType === 'button_grid') return 180
  return 130
}

// O documento do iframe é o MESMO do device (shared-types), com o autoajuste
// que impede a skin de cortar — a prévia mostra exatamente o que o aparelho mostra.
export { buildSkinSrcDoc } from 'shared-types'

const clamp = (n: number, lo = 0, hi = 100) => Math.max(lo, Math.min(hi, n))

// Faixa fictícia "tocando" — barra de progresso anda e dá loop.
function sampleMedia(elapsedMs: number) {
  const duration_s = 213
  const position_s = Math.floor(elapsedMs / 1000) % duration_s
  return {
    type: 'nexus_media',
    data: {
      title: 'Midnight City',
      artist: 'M83',
      album: 'Hurry Up, We’re Dreaming',
      playing: true,
      position_s,
      duration_s,
      volume: 72,
      thumbnail_b64: null,
      ts: Date.now(),
    },
  }
}

// CPU/RAM/rede oscilando suavemente.
function sampleSysmon(elapsedMs: number) {
  const t = elapsedMs / 1000
  const cpu = clamp(38 + Math.sin(t / 2) * 22 + Math.sin(t * 1.7) * 9)
  const ram_pct = clamp(54 + Math.sin(t / 3 + 1) * 12)
  const ram_total_mb = 16384
  return {
    type: 'nexus_sysmon',
    data: {
      cpu_percent: Math.round(cpu * 10) / 10,
      ram_used_mb: Math.round((ram_pct / 100) * ram_total_mb),
      ram_total_mb,
      ram_pct: Math.round(ram_pct * 10) / 10,
      net_sent_mb: Math.round((2 + Math.abs(Math.sin(t)) * 6) * 10) / 10,
      net_recv_mb: Math.round((5 + Math.abs(Math.cos(t / 1.5)) * 14) * 10) / 10,
      disk_used_gb: 312,
      disk_total_gb: 512,
      display_fields: ['cpu', 'ram', 'net', 'disk', 'sparkline'],
      ts: Date.now(),
    },
  }
}

// Deck de exemplo — estático (nexus_buttons não é "ao vivo": só muda quando o
// deck real é editado), então elapsedMs é ignorado aqui de propósito.
function sampleDeck() {
  return {
    type: 'nexus_buttons',
    data: {
      buttons: [
        { label: 'Spotify', icon: '🎵', command: 'app.open', args: { app: 'Spotify' } },
        { label: 'Discord', icon: '💬', command: 'app.open', args: { app: 'Discord' } },
        { label: 'Mutar', icon: '🔇', command: 'media.set_volume', args: { value: 0 } },
        { label: 'Volume Máximo', icon: '🔊', command: 'media.set_volume', args: { value: 100 } },
      ],
    },
  }
}

export function sampleMessage(widgetType: string, elapsedMs: number) {
  if (widgetType === 'system_monitor') return sampleSysmon(elapsedMs)
  if (widgetType === 'button_grid') return sampleDeck()
  return sampleMedia(elapsedMs)
}

/**
 * Mensagem de uma skin com o estado REAL do widget (faixa tocando, uso de CPU,
 * botões do deck), no mesmo formato que o device envia. Campos ausentes caem nos
 * dados de exemplo, para a miniatura nunca ficar vazia.
 */
export function messageForWidget(widget: Widget, elapsedMs: number) {
  const sample = sampleMessage(widget.type, elapsedMs)
  const raw = widget as unknown as Record<string, unknown>
  if (widget.type === 'media_player') {
    if (!raw.title) return sample
    return {
      type: 'nexus_media',
      data: {
        title: raw.title,
        artist: raw.artist,
        album: raw.album,
        playing: raw.playing,
        position_s: raw.position_s,
        duration_s: raw.duration_s,
        volume: raw.volume,
        thumbnail_b64: raw.thumbnail_b64 ?? null,
        ts: Date.now(),
      },
    }
  }
  if (widget.type === 'system_monitor') {
    if (typeof raw.cpu_percent !== 'number') return sample
    const total = Number(raw.ram_total_mb) || 0
    return {
      type: 'nexus_sysmon',
      data: {
        cpu_percent: raw.cpu_percent,
        ram_used_mb: raw.ram_used_mb,
        ram_total_mb: total,
        ram_pct: total > 0 ? (Number(raw.ram_used_mb) / total) * 100 : 0,
        net_sent_mb: raw.net_sent_mb ?? null,
        net_recv_mb: raw.net_recv_mb ?? null,
        disk_used_gb: raw.disk_used_gb ?? null,
        disk_total_gb: raw.disk_total_gb ?? null,
        display_fields: raw.display_fields ?? ['cpu', 'ram', 'net', 'disk', 'sparkline'],
        ts: Date.now(),
      },
    }
  }
  if (widget.type === 'button_grid') {
    const buttons = Array.isArray(raw.buttons) ? raw.buttons as Array<Record<string, unknown>> : []
    if (buttons.length === 0) return sample
    return {
      type: 'nexus_buttons',
      data: {
        buttons: buttons.map(button => {
          const action = (button.action ?? {}) as { command?: string; args?: Record<string, unknown> }
          return {
            label: button.label,
            icon: button.icon,
            icon_b64: button.icon_b64,
            sublabel: button.sublabel,
            accent: button.accent,
            command: action.command,
            args: action.args ?? {},
          }
        }),
      },
    }
  }
  return sample
}

// Os mesmos tipos em que o device troca o widget nativo pela skin (WidgetRenderer).
const SKINNABLE_TYPES = new Set(['media_player', 'system_monitor', 'button_grid'])

export function skinHtmlOf(widget: Widget): string | null {
  if (!SKINNABLE_TYPES.has(widget.type)) return null
  const html = (widget as { _skin_html?: unknown })._skin_html
  return typeof html === 'string' && html.trim() ? html : null
}
