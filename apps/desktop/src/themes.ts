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

export type ThemeKey = 'dark' | 'light'

export const THEMES: Record<ThemeKey, Theme> = {
  dark: {
    name: 'Dark',
    bg:      '#1D1D1B',
    s1:      '#242423',
    s2:      '#2A2A28',
    s3:      '#30302E',
    s4:      '#3A3A38',
    s5:      '#444442',
    border:  'rgba(255,255,255,0.07)',
    borderV: 'rgba(168,85,247,0.35)',
    spec:    'rgba(255,255,255,0.05)',
    t1: '#F0F0F0',
    t2: '#A0A0A0',
    t3: '#707070',
    t4: '#484848',
    violet:  '#7C3AED',
    violet2: '#A855F7',
    violetG: 'rgba(168,85,247,0.12)',
    violetD: 'rgba(168,85,247,0.07)',
    green:   '#34D399',
    greenG:  'rgba(52,211,153,0.1)',
    amber:   '#F59E0B',
    amberG:  'rgba(245,158,11,0.1)',
    cyan:    '#22D3EE',
    cyanG:   'rgba(34,211,238,0.1)',
    rose:    '#F87171',
    mono: "'JetBrains Mono', monospace",
    sans: "'Outfit', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    shadow: '0 4px 14px rgba(0,0,0,0.15)',
  },
  light: {
    name: 'Light',
    bg:      '#FAF9F5',
    s1:      '#FFFFFF',
    s2:      '#F5F4F0',
    s3:      '#EEECEA',
    s4:      '#E4E2DE',
    s5:      '#D8D6D2',
    border:  'rgba(0,0,0,0.07)',
    borderV: 'rgba(109,40,217,0.25)',
    spec:    'rgba(255,255,255,0.8)',
    t1: '#1A1A1A',
    t2: '#555555',
    t3: '#888888',
    t4: '#BBBBBB',
    violet:  '#6D28D9',
    violet2: '#7C3AED',
    violetG: 'rgba(109,40,217,0.08)',
    violetD: 'rgba(109,40,217,0.05)',
    green:   '#059669',
    greenG:  'rgba(5,150,105,0.08)',
    amber:   '#B45309',
    amberG:  'rgba(180,83,9,0.08)',
    cyan:    '#0369A1',
    cyanG:   'rgba(3,105,161,0.08)',
    rose:    '#BE123C',
    mono: "'JetBrains Mono', monospace",
    sans: "'Outfit', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    shadow: '0 4px 14px rgba(0,0,0,0.04)',
  },
}
