/**
 * appIcon — ícones reais dos apps do catálogo (deck de programas).
 *
 * O backend extrai/cacheia o ícone do sistema em /api/app-icons/{slug}; aqui o
 * desktop busca o blob (com o header de auth injetado pelo patch de fetch do
 * config.ts) e o NORMALIZA para um PNG 64×64 via canvas. Normalizar é essencial:
 * temas Linux entregam 512px (~175KB) e o Windows 32px — sem isso o data URL
 * embutido no botão do deck estouraria o layout.json. O mesmo canvas rende o
 * accent da marca.
 *
 * O accent é a cor DOMINANTE do ícone normalizada para HSL (saturação/lightness
 * com piso/teto): o deck passa a "vestir" o programa em vez de usar sempre o azul
 * do sistema. Ícone sem cor aproveitável (P&B, transparente) devolve undefined e
 * o device cai no --accent.
 */
import { SERVER_URL } from '../config'

export type AppIcon = {
  /** PNG 64×64 já normalizado — vai direto para o `icon_b64` do botão. */
  dataUrl: string
  /** Cor de marca pronta para o chip do botão (undefined = sem cor útil). */
  accent?: string
}

export async function fetchAppIconBlob(slug: string): Promise<Blob | null> {
  try {
    const res = await fetch(`${SERVER_URL}/api/app-icons/${encodeURIComponent(slug)}`)
    if (!res.ok) return null
    const blob = await res.blob()
    return blob.size > 0 ? blob : null
  } catch {
    return null
  }
}

export async function loadAppIcon(slug: string): Promise<AppIcon | null> {
  const blob = await fetchAppIconBlob(slug)
  if (!blob) return null
  return renderIcon(blob, 64)
}

/** Executa `worker` para até `limit` itens em paralelo (fila estável). */
export async function forEachLimit<T>(items: T[], limit: number, worker: (item: T) => Promise<void>): Promise<void> {
  const queue = [...items]
  const runners = Array.from({ length: Math.min(Math.max(limit, 1), queue.length) }, async () => {
    for (;;) {
      const item = queue.shift()
      if (item === undefined) return
      await worker(item)
    }
  })
  await Promise.all(runners)
}

function loadImageElement(blob: Blob): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(blob)
    const img = new Image()
    img.onload = () => { URL.revokeObjectURL(url); resolve(img) }
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('icon decode failed')) }
    img.src = url
  })
}

async function renderIcon(blob: Blob, size: number): Promise<AppIcon | null> {
  let img: HTMLImageElement
  try {
    img = await loadImageElement(blob)
  } catch {
    return null
  }
  if (!img.width || !img.height) return null

  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  if (!ctx) return null

  const scale = Math.min(size / img.width, size / img.height)
  const w = Math.max(1, Math.round(img.width * scale))
  const h = Math.max(1, Math.round(img.height * scale))
  ctx.clearRect(0, 0, size, size)
  ctx.drawImage(img, Math.floor((size - w) / 2), Math.floor((size - h) / 2), w, h)

  try {
    return {
      dataUrl: canvas.toDataURL('image/png'),
      accent: accentFromCanvas(ctx, size),
    }
  } catch {
    return null
  }
}

/**
 * Cor de acento a partir do ícone: média ponderada pela saturação, ignorando
 * pixels transparentes, quase-preto e quase-branco (moldura/sombra do PNG).
 * Depois normaliza para HSL — a cor tem que funcionar como chip e halo no
 * device, então saturação e luminosidade têm piso/teto.
 */
function accentFromCanvas(ctx: CanvasRenderingContext2D, size: number): string | undefined {
  const { data } = ctx.getImageData(0, 0, size, size)
  let r = 0
  let g = 0
  let b = 0
  let weight = 0
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3] < 160) continue
    const pr = data[i]
    const pg = data[i + 1]
    const pb = data[i + 2]
    const max = Math.max(pr, pg, pb)
    const min = Math.min(pr, pg, pb)
    const lum = (max + min) / 2
    if (lum < 24 || lum > 232) continue
    const sat = max === min ? 0 : (max - min) / (255 - Math.abs(2 * lum - 255))
    if (sat < 0.18) continue
    const wgt = 0.2 + sat
    r += pr * wgt
    g += pg * wgt
    b += pb * wgt
    weight += wgt
  }
  if (weight === 0) return undefined

  const [hue, sat, lum] = rgbToHsl(r / weight, g / weight, b / weight)
  return hslToHex(hue, Math.max(sat, 0.55), Math.min(Math.max(lum, 0.45), 0.62))
}

function rgbToHsl(r: number, g: number, b: number): [number, number, number] {
  const rn = r / 255
  const gn = g / 255
  const bn = b / 255
  const max = Math.max(rn, gn, bn)
  const min = Math.min(rn, gn, bn)
  const l = (max + min) / 2
  if (max === min) return [0, 0, l]
  const d = max - min
  const s = l > 0.5 ? d / (2 - max - min) : d / (max + min)
  let h: number
  if (max === rn) h = ((gn - bn) / d + (gn < bn ? 6 : 0)) / 6
  else if (max === gn) h = ((bn - rn) / d + 2) / 6
  else h = ((rn - gn) / d + 4) / 6
  return [h, s, l]
}

function hslToHex(h: number, s: number, l: number): string {
  const f = (n: number) => {
    const k = (n + h * 12) % 12
    const a = s * Math.min(l, 1 - l)
    const v = l - a * Math.max(-1, Math.min(k - 3, Math.min(9 - k, 1)))
    return Math.round(v * 255).toString(16).padStart(2, '0')
  }
  return `#${f(0)}${f(8)}${f(4)}`
}
