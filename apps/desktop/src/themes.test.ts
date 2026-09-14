import { describe, expect, it } from 'vitest'
import { THEMES, type Theme } from './themes'

type Color = Readonly<{ r: number; g: number; b: number; a: number }>

function parseColor(value: string): Color {
  if (value.startsWith('#')) {
    const hex = value.slice(1)
    return {
      r: Number.parseInt(hex.slice(0, 2), 16),
      g: Number.parseInt(hex.slice(2, 4), 16),
      b: Number.parseInt(hex.slice(4, 6), 16),
      a: hex.length === 8 ? Number.parseInt(hex.slice(6, 8), 16) / 255 : 1,
    }
  }

  const match = value.match(/^rgba\((\d+),\s*(\d+),\s*(\d+),\s*([\d.]+)\)$/)
  if (!match) throw new Error(`Unsupported color: ${value}`)

  return { r: Number(match[1]), g: Number(match[2]), b: Number(match[3]), a: Number(match[4]) }
}

function composite(foreground: Color, background: Color): Color {
  const a = foreground.a + background.a * (1 - foreground.a)
  return {
    r: (foreground.r * foreground.a + background.r * background.a * (1 - foreground.a)) / a,
    g: (foreground.g * foreground.a + background.g * background.a * (1 - foreground.a)) / a,
    b: (foreground.b * foreground.a + background.b * background.a * (1 - foreground.a)) / a,
    a,
  }
}

function relativeLuminance(color: Color): number {
  const channel = (value: number) => {
    const normalized = value / 255
    return normalized <= 0.04045
      ? normalized / 12.92
      : ((normalized + 0.055) / 1.055) ** 2.4
  }

  return 0.2126 * channel(color.r) + 0.7152 * channel(color.g) + 0.0722 * channel(color.b)
}

function contrast(foreground: string, background: Color): number {
  const resolved = composite(parseColor(foreground), background)
  const [lighter, darker] = [relativeLuminance(resolved), relativeLuminance(background)].sort((a, b) => b - a)
  return (lighter + 0.05) / (darker + 0.05)
}

function resolveSurface(value: string, base: Color): Color {
  return composite(parseColor(value), base)
}

function surface(theme: Theme, key: 'bg' | 's1' | 's2'): Color {
  const background = parseColor(theme.bg)
  if (key === 'bg') return background

  const s1 = resolveSurface(theme.s1, background)
  return key === 's1' ? s1 : resolveSurface(theme.s2, s1)
}

describe('theme text contrast', () => {
  for (const [themeName, theme] of Object.entries(THEMES)) {
    for (const surfaceName of ['bg', 's1', 's2'] as const) {
      it(`${themeName} keeps normal text readable on ${surfaceName}`, () => {
        const background = surface(theme, surfaceName)

        for (const token of ['t1', 't2', 't3', 't4'] as const) {
          expect(contrast(theme[token], background), `${themeName} ${token} on ${surfaceName}`).toBeGreaterThanOrEqual(4.5)
        }

        expect(contrast(theme.t2, background), `${themeName} t2 on ${surfaceName}`).toBeGreaterThan(contrast(theme.t3, background))
        expect(contrast(theme.t3, background), `${themeName} t3 on ${surfaceName}`).toBeGreaterThan(contrast(theme.t4, background))
      })
    }
  }
})

describe('theme accent contrast', () => {
  for (const [themeName, theme] of Object.entries(THEMES)) {
    it(`${themeName} keeps its filled accent label readable`, () => {
      expect(contrast(theme.violetT, parseColor(theme.violet)), `${themeName} violetT on violet`).toBeGreaterThanOrEqual(4.5)
    })

    for (const surfaceName of ['bg', 's1'] as const) {
      it(`${themeName} keeps semantic text readable on ${surfaceName}`, () => {
        const background = surface(theme, surfaceName)

        for (const token of ['cyan', 'violet2', 'green', 'amber', 'rose'] as const) {
          expect(contrast(theme[token], background), `${themeName} ${token} on ${surfaceName}`).toBeGreaterThanOrEqual(4.5)
        }
      })
    }
  }
})