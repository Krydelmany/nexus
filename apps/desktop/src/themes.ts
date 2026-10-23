export interface Theme {
  name: string
  bg: string
  s1: string
  s2: string
  s3: string
  s4: string
  s5: string
  border: string
  borderV: string
  spec: string
  t1: string
  t2: string
  t3: string
  t4: string
  violet: string
  violet2: string
  violetT: string
  violetG: string
  violetD: string
  green: string
  greenG: string
  amber: string
  amberG: string
  cyan: string
  cyanG: string
  rose: string
  mono: string
  sans: string
  shadow: string
}

export type ThemeKey = 'dark-mono' | 'light-mono' | 'dark-ios' | 'light-ios'

const FONTS = {
  mono: "'JetBrains Mono', monospace",
  sans: "'Outfit', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
} as const

/*
 * Neutros compartilhados: Mono e iOS só diferem no acento. Os quatro níveis de
 * texto têm degraus claros de contraste (escuro ≈ 17 / 12 / 8,6 / 6,9; claro ≈
 * 15 / 10 / 7,3 / 5,3 sobre o fundo) e todos passam de 4,5:1 em bg, s1 e s2 —
 * ver themes.test.ts. Antes, t3 e t4 do escuro eram praticamente iguais.
 */

// Grafite neutro: elevação por camadas de branco translúcido, sem matiz próprio.
const DARK_NEUTRALS = {
  bg:      '#111113',
  s1:      'rgba(255, 255, 255, 0.055)',
  s2:      'rgba(255, 255, 255, 0.085)',
  s3:      'rgba(255, 255, 255, 0.115)',
  s4:      'rgba(255, 255, 255, 0.150)',
  s5:      'rgba(255, 255, 255, 0.200)',
  border:  'rgba(255, 255, 255, 0.11)',
  spec:    'rgba(255, 255, 255, 0.04)',
  t1: '#F5F5F7',
  t2: '#EBEBF5D9',
  t3: '#EBEBF5B8',
  t4: '#9C9CA4',
  green:   '#32D74B',
  greenG:  'rgba(50, 215, 75, 0.12)',
  amber:   '#FF9F0A',
  amberG:  'rgba(255, 159, 10, 0.12)',
  cyan:    '#64D2FF',
  cyanG:   'rgba(100, 210, 255, 0.12)',
  rose:    '#FF6961',
  shadow: '0 8px 32px rgba(0, 0, 0, 0.36), inset 0 1px 0 rgba(255, 255, 255, 0.07)',
  ...FONTS,
} as const

// Papel claro: cartões brancos opacos sobre um cinza bem leve. Com branco
// translúcido sobre #F2F2F7 o cartão mal se separava do fundo (1,06:1) e a
// borda sumia; hover/ativo usam preto translúcido, que funciona sobre qualquer camada.
const LIGHT_NEUTRALS = {
  bg:      '#F4F4F6',
  s1:      '#FFFFFF',
  s2:      '#F3F3F6',
  s3:      'rgba(0, 0, 0, 0.045)',
  s4:      'rgba(0, 0, 0, 0.070)',
  s5:      'rgba(0, 0, 0, 0.100)',
  border:  'rgba(0, 0, 0, 0.10)',
  spec:    'rgba(0, 0, 0, 0.03)',
  t1: '#1C1C1F',
  t2: '#3A3A41',
  t3: '#505058',
  t4: '#64646C',
  green:   '#1F7A37',
  greenG:  'rgba(52, 199, 89, 0.12)',
  amber:   '#9A4B00',
  amberG:  'rgba(255, 149, 0, 0.12)',
  cyan:    '#006B99',
  cyanG:   'rgba(50, 173, 230, 0.12)',
  rose:    '#B42318',
  shadow: '0 1px 2px rgba(16, 16, 24, 0.05), 0 8px 24px rgba(16, 16, 24, 0.07)',
  ...FONTS,
} as const

export const THEMES: Record<ThemeKey, Theme> = {
  'dark-mono': {
    name: 'Mono',
    ...DARK_NEUTRALS,
    // Interface sem cor: o acento é o próprio branco. O azul fica só na marca.
    borderV: 'rgba(255, 255, 255, 0.18)',
    violet:  '#F5F5F7',
    violet2: '#F5F5F7',
    violetT: '#111113',
    violetG: 'rgba(255, 255, 255, 0.13)',
    violetD: 'rgba(255, 255, 255, 0.06)',
  },
  'light-mono': {
    name: 'Mono',
    ...LIGHT_NEUTRALS,
    borderV: 'rgba(0, 0, 0, 0.18)',
    violet:  '#1C1C1F',
    violet2: '#1C1C1F',
    violetT: '#FFFFFF',
    violetG: 'rgba(0, 0, 0, 0.075)',
    violetD: 'rgba(0, 0, 0, 0.035)',
  },
  'dark-ios': {
    name: 'Escuro',
    ...DARK_NEUTRALS,
    borderV: 'rgba(81, 170, 229, 0.35)',
    violet:  '#2F72BA',  // NEXUS_POLAR_DEEP — superfícies preenchidas com texto branco
    violet2: '#6CB8EC',  // Polar um tom acima do #51AAE5 para texto sobre cartões
    violetT: '#FFFFFF',
    // Selecionado visível: com 0,12 o item ativo quase não se distinguia no escuro.
    violetG: 'rgba(81, 170, 229, 0.20)',
    violetD: 'rgba(81, 170, 229, 0.08)',
  },
  'light-ios': {
    name: 'Claro',
    ...LIGHT_NEUTRALS,
    borderV: 'rgba(47, 114, 186, 0.40)',
    violet:  '#2F72BA',
    violet2: '#245E9E',  // Polar deep escurecido para texto sobre superfícies claras
    violetT: '#FFFFFF',
    violetG: 'rgba(47, 114, 186, 0.12)',
    violetD: 'rgba(47, 114, 186, 0.06)',
  },
}
