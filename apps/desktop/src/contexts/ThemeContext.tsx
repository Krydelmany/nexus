/* eslint-disable react-refresh/only-export-components */
import { createContext, useContext, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { THEMES } from '../themes'
import type { Theme, ThemeKey } from '../themes'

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
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', themeKey.startsWith('dark') ? '#000000' : '#ffffff')
  }, [themeKey])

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
