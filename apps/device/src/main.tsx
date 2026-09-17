import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { applyDeviceThemeTokens } from 'shared-types'
import './index.css'
import App from './App.tsx'

// Tokens do design system como custom properties no <html>. Fonte única em
// shared-types (DEVICE_THEME_TOKENS) — tema do perfil (layout.theme) sobrescreve
// no wrapper do DeviceScreen e cascateia por cima destes valores.
applyDeviceThemeTokens(document.documentElement)

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
