/* eslint-disable react-refresh/only-export-components */
import { createContext, useContext, useState } from 'react'
import type { ReactNode } from 'react'
import { THEMES } from '../themes'
import type { Theme, ThemeKey } from '../themes'

interface ThemeContextValue {
  T: Theme
  themeKey: ThemeKey
  setThemeKey: (k: ThemeKey) => void
}

const ThemeContext = createContext<ThemeContextValue | null>(null)

// O modo Mono Escuro traduz a identidade visual principal do Nexus. Os temas
// coloridos continuam disponíveis no seletor, como preferências alternativas.
const DEFAULT_THEME: ThemeKey = 'dark-mono'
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
