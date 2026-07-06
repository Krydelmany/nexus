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

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [themeKey, setThemeKey] = useState<ThemeKey>('dark-mono')
  const T = THEMES[themeKey]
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
