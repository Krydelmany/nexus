/* eslint-disable react-refresh/only-export-components */
import { createContext, useContext, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { THEMES } from '../themes'
import type { Theme, ThemeKey } from '../themes'
import { reportDesktopMode } from '../components/settings/deviceSettingsApi'

interface ThemeContextValue {
  T: Theme
  themeKey: ThemeKey
  setThemeKey: (k: ThemeKey) => void
}

const ThemeContext = createContext<ThemeContextValue | null>(null)

// iOS é o tema padrão (identidade colorida que a tela de Widgets usava antes da
// identidade monocromática). O modo Mono Escuro continua disponível no seletor.
const DEFAULT_THEME: ThemeKey = 'dark-ios'
const STORAGE_KEY = 'nexus_theme_v1'

function loadThemeKey(): ThemeKey {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved && saved in THEMES) return saved as ThemeKey
  } catch { /* localStorage indisponível — usa o padrão */ }
  return DEFAULT_THEME
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [themeKey, setThemeKeyState] = useState<ThemeKey>(loadThemeKey)
  const T = THEMES[themeKey]

  // index.css declara color-scheme: dark (o tema padrão é dark-ios), mas existem
  // temas claros. Sem isto, scrollbar e controles nativos ficam escuros sobre
  // página clara. Sobrescreve o valor da folha, que é o fallback do 1º paint.
  useEffect(() => {
    document.documentElement.style.colorScheme = themeKey.startsWith('dark') ? 'dark' : 'light'
    // Shared button system (.nx-btn in index.css) reads the active theme from CSS variables.
    const root = document.documentElement.style
    root.setProperty('--nx-accent', T.violet)
    root.setProperty('--nx-accent-ink', T.violetT)
    root.setProperty('--nx-accent-text', T.violet2)
    root.setProperty('--nx-soft', T.violetG)
    root.setProperty('--nx-fill', T.s3)
    root.setProperty('--nx-fill-hover', T.s4)
    root.setProperty('--nx-line', T.border)
    root.setProperty('--nx-ink', T.t1)
    root.setProperty('--nx-font', T.sans)
    root.setProperty('--nx-ink-2', T.t2)
    root.setProperty('--nx-ink-3', T.t3)
    root.setProperty('--nx-success', T.green)
    root.setProperty('--nx-warning', T.amber)
    root.setProperty('--nx-danger', T.rose)
    root.setProperty('--nx-surface', T.bg)
    // Painéis flutuantes (diálogos) precisam de fundo OPACO: as superfícies do tema são translúcidas.
    root.setProperty('--nx-panel', themeKey.startsWith('dark') ? '#1C1C1E' : '#FFFFFF')
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', themeKey.startsWith('dark') ? '#111113' : '#ffffff')
  }, [T, themeKey])

  // O device pode acompanhar o modo do desktop ("Igual ao desktop" nas Configurações).
  const mode = themeKey.startsWith('dark') ? 'dark' : 'light'
  useEffect(() => {
    reportDesktopMode(mode)
  }, [mode])

  const setThemeKey = (k: ThemeKey) => {
    setThemeKeyState(k)
    try { localStorage.setItem(STORAGE_KEY, k) } catch { /* ok sem persistir */ }
  }

  return (
    <ThemeContext.Provider value={{ T, themeKey, setThemeKey }}>
      {children}
    </ThemeContext.Provider>
  )
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext)
  if (!ctx) throw new Error('useTheme must be used inside ThemeProvider')
  return ctx
}
