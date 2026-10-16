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

export const THEMES: Record<ThemeKey, Theme> = {
  'dark-mono': {
    name: 'Mono',
    // Grafite neutro: elevação por camadas de branco translúcido, sem matiz próprio —
    // o azul da marca é a única cor da interface.
    bg:      '#111113',
    s1:      'rgba(255, 255, 255, 0.045)',
    s2:      'rgba(255, 255, 255, 0.075)',
    s3:      'rgba(255, 255, 255, 0.105)',
    s4:      'rgba(255, 255, 255, 0.140)',
    s5:      'rgba(255, 255, 255, 0.190)',
    border:  'rgba(255, 255, 255, 0.10)',
    borderV: 'rgba(255, 255, 255, 0.15)',
    spec:    'rgba(255, 255, 255, 0.04)',
    t1: '#FFFFFF',
    t2: '#EBEBF5CC',
    t3: '#EBEBF5B3',
    t4: '#A6A6AE',
    violet:  '#FFFFFF',
    violet2: '#EBEBF5',
    violetT: '#000000',
    violetG: 'rgba(255, 255, 255, 0.12)',
    violetD: 'rgba(255, 255, 255, 0.06)',
    green:   '#32D74B',
    greenG:  'rgba(50, 215, 75, 0.1)',
    amber:   '#FF9F0A',
    amberG:  'rgba(255, 159, 10, 0.1)',
    cyan:    '#64D2FF',
    cyanG:   'rgba(100, 210, 255, 0.1)',
    rose:    '#FF5C52',
    mono: "'JetBrains Mono', monospace",
    sans: "'Outfit', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    shadow: '0 8px 32px rgba(0, 0, 0, 0.32), inset 0 1px 0 rgba(255, 255, 255, 0.07)',
  },
  'light-mono': {
    name: 'Mono',
    bg:      '#F2F2F7',
    s1:      'rgba(255, 255, 255, 0.50)',
    s2:      'rgba(242, 242, 247, 0.55)',
    s3:      'rgba(229, 229, 234, 0.45)',
    s4:      'rgba(209, 209, 214, 0.50)',
    s5:      'rgba(199, 199, 204, 0.50)',
    border:  'rgba(0, 0, 0, 0.06)',
    borderV: 'rgba(0, 0, 0, 0.15)',
    spec:    'rgba(0, 0, 0, 0.03)',
    t1: '#000000',
    t2: '#4D4D55',
    t3: '#606068',
    t4: '#6C6C74',
    violet:  '#000000',
    violet2: '#3C3C43',
    violetT: '#FFFFFF',
    violetG: 'rgba(0, 0, 0, 0.06)',
    violetD: 'rgba(0, 0, 0, 0.03)',
    green:   '#1F7A37',
    greenG:  'rgba(52, 199, 89, 0.1)',
    amber:   '#9A4B00',
    amberG:  'rgba(255, 149, 0, 0.1)',
    cyan:    '#0073A3',
    cyanG:   'rgba(50, 173, 230, 0.1)',
    rose:    '#B42318',
    mono: "'JetBrains Mono', monospace",
    sans: "'Outfit', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    shadow: '0 8px 32px rgba(0, 0, 0, 0.06), inset 0 1px 0 rgba(255, 255, 255, 0.8)',
  },
  'dark-ios': {
    name: 'Escuro',
    // Grafite neutro: elevação por camadas de branco translúcido, sem matiz próprio —
    // o azul da marca é a única cor da interface.
    bg:      '#111113',
    s1:      'rgba(255, 255, 255, 0.045)',
    s2:      'rgba(255, 255, 255, 0.075)',
    s3:      'rgba(255, 255, 255, 0.105)',
    s4:      'rgba(255, 255, 255, 0.140)',
    s5:      'rgba(255, 255, 255, 0.190)',
    border:  'rgba(255, 255, 255, 0.10)',
    borderV: 'rgba(81, 170, 229, 0.30)',
    spec:    'rgba(255, 255, 255, 0.04)',
    t1: '#FFFFFF',
    t2: '#EBEBF5CC',
    t3: '#EBEBF5B3',
    t4: '#A6A6AE',
    violet:  '#2F72BA',  // NEXUS_POLAR_DEEP — filled surfaces with white text
    violet2: '#51AAE5',  // NEXUS_POLAR_MAIN — the mark's own blue
    violetT: '#FFFFFF',
    violetG: 'rgba(81, 170, 229, 0.12)',
    violetD: 'rgba(81, 170, 229, 0.06)',
    green:   '#32D74B',
    greenG:  'rgba(50, 215, 75, 0.1)',
    amber:   '#FF9F0A',
    amberG:  'rgba(255, 159, 10, 0.1)',
    cyan:    '#64D2FF',
    cyanG:   'rgba(100, 210, 255, 0.1)',
    rose:    '#FF5C52',
    mono: "'JetBrains Mono', monospace",
    sans: "'Outfit', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    shadow: '0 8px 32px rgba(0, 0, 0, 0.32), inset 0 1px 0 rgba(255, 255, 255, 0.07)',
  },
  'light-ios': {
    name: 'Claro',
    bg:      '#F2F2F7',
    s1:      'rgba(255, 255, 255, 0.50)',
    s2:      'rgba(242, 242, 247, 0.55)',
    s3:      'rgba(229, 229, 234, 0.45)',
    s4:      'rgba(209, 209, 214, 0.50)',
    s5:      'rgba(199, 199, 204, 0.50)',
    border:  'rgba(0, 0, 0, 0.06)',
    borderV: 'rgba(47, 114, 186, 0.30)',
    spec:    'rgba(0, 0, 0, 0.03)',
    t1: '#000000',
    t2: '#4D4D55',
    t3: '#606068',
    t4: '#6C6C74',
    violet:  '#2F72BA',
    violet2: '#245E9E',  // Polar deep, darkened for text on light surfaces
    violetT: '#FFFFFF',
    violetG: 'rgba(47, 114, 186, 0.08)',
    violetD: 'rgba(47, 114, 186, 0.04)',
    green:   '#1F7A37',
    greenG:  'rgba(52, 199, 89, 0.1)',
    amber:   '#9A4B00',
    amberG:  'rgba(255, 149, 0, 0.1)',
    cyan:    '#0073A3',
    cyanG:   'rgba(50, 173, 230, 0.1)',
    rose:    '#B42318',
    mono: "'JetBrains Mono', monospace",
    sans: "'Outfit', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    shadow: '0 8px 32px rgba(0, 0, 0, 0.06), inset 0 1px 0 rgba(255, 255, 255, 0.8)',
  },
}