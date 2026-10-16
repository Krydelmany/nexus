import type { DeviceBackground, DeviceSettingsPayload } from 'shared-types'

/** O que o device precisa saber das preferências escolhidas no desktop. */
export interface DeviceDisplay {
  mode: 'light' | 'dark'
  aura: boolean
  background: DeviceBackground
  nightDim: boolean
}

export const DEFAULT_DISPLAY: DeviceDisplay = { mode: 'dark', aura: true, background: 'plain', nightDim: false }

const BACKGROUNDS: DeviceBackground[] = ['plain', 'aurora', 'dots']

/** Converte o payload do Core no que a tela usa (campos ausentes caem no padrão). */
export function displayFromPayload(payload: DeviceSettingsPayload): DeviceDisplay {
  return {
    mode: payload.mode,
    aura: payload.aura,
    background: BACKGROUNDS.includes(payload.background) ? payload.background : 'plain',
    nightDim: payload.night_dim === true,
  }
}

/** 22h às 6h: a tela escurece se "Escurecer à noite" estiver ligado. */
export function isNightTime(date: Date): boolean {
  const hour = date.getHours()
  return hour >= 22 || hour < 6
}

export function isDeviceSettingsPayload(value: unknown): value is DeviceSettingsPayload {
  if (!value || typeof value !== 'object') return false
  const payload = value as Record<string, unknown>
  return (payload.mode === 'light' || payload.mode === 'dark') && typeof payload.aura === 'boolean'
}

export { keepsDarkSurface } from 'shared-types'
