import type { DeviceAppearance, DeviceBackground, DeviceSettingsPayload } from 'shared-types'
import { SERVER_URL } from '../../config'

export type DeviceSettingsPatch = Partial<{
  appearance: DeviceAppearance
  desktop_mode: 'light' | 'dark'
  aura: boolean
  background: DeviceBackground
  night_dim: boolean
}>

function isPayload(data: unknown): data is DeviceSettingsPayload {
  if (!data || typeof data !== 'object') return false
  const value = data as Record<string, unknown>
  return (value.appearance === 'follow' || value.appearance === 'light' || value.appearance === 'dark')
    && (value.mode === 'light' || value.mode === 'dark')
    && typeof value.aura === 'boolean'
}

export async function requestDeviceSettings(signal?: AbortSignal): Promise<DeviceSettingsPayload> {
  const response = await fetch(`${SERVER_URL}/api/device/settings`, { signal })
  const data: unknown = await response.json()
  if (!response.ok || !isPayload(data)) throw new Error('Não foi possível carregar as opções do dispositivo.')
  return data
}

export async function updateDeviceSettings(patch: DeviceSettingsPatch): Promise<DeviceSettingsPayload> {
  const response = await fetch(`${SERVER_URL}/api/device/settings`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  })
  const data: unknown = await response.json()
  if (!response.ok || !isPayload(data)) {
    const message = data && typeof data === 'object' && typeof (data as { message?: unknown }).message === 'string'
      ? (data as { message: string }).message
      : 'Não foi possível salvar a opção do dispositivo.'
    throw new Error(message)
  }
  return data
}

/** O desktop informa seu modo; o device usa quando está em "Igual ao desktop". */
export function reportDesktopMode(mode: 'light' | 'dark'): void {
  void updateDeviceSettings({ desktop_mode: mode }).catch(() => { /* Core offline: tenta na próxima troca */ })
}
