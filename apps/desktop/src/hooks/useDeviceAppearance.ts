import { useEffect, useState } from 'react'
import type { DeviceBackground, DeviceSettingsPayload } from 'shared-types'
import { requestDeviceSettings } from '../components/settings/deviceSettingsApi'

/** Disparado pelo socket quando o Core avisa que a aparência do device mudou. */
export const DEVICE_SETTINGS_EVENT = 'nexus:device-settings'

/** O que as prévias precisam para desenhar a tela como o device desenha. */
export interface DeviceAppearance {
  mode: 'light' | 'dark'
  background: DeviceBackground
}

export const DEFAULT_DEVICE_APPEARANCE: DeviceAppearance = { mode: 'dark', background: 'plain' }

const BACKGROUNDS: DeviceBackground[] = ['plain', 'aurora', 'dots']

export function appearanceFromPayload(payload: unknown): DeviceAppearance | null {
  if (!payload || typeof payload !== 'object') return null
  const { mode, background } = payload as Partial<DeviceSettingsPayload>
  if (mode !== 'light' && mode !== 'dark') return null
  return { mode, background: background && BACKGROUNDS.includes(background) ? background : 'plain' }
}

export function useDeviceAppearance(): DeviceAppearance {
  const [appearance, setAppearance] = useState(DEFAULT_DEVICE_APPEARANCE)

  useEffect(() => {
    const controller = new AbortController()
    requestDeviceSettings(controller.signal)
      .then(payload => { const next = appearanceFromPayload(payload); if (next) setAppearance(next) })
      .catch(() => { /* Core offline: a prévia fica no padrão escuro */ })
    const onChange = (event: Event) => {
      const next = appearanceFromPayload((event as CustomEvent).detail)
      if (next) setAppearance(next)
    }
    window.addEventListener(DEVICE_SETTINGS_EVENT, onChange)
    return () => {
      controller.abort()
      window.removeEventListener(DEVICE_SETTINGS_EVENT, onChange)
    }
  }, [])

  return appearance
}
