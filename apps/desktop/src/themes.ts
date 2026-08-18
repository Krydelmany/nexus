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
    bg:      '#000000',
    s1:      'rgba(28, 28, 30, 0.38)',
    s2:      'rgba(44, 44, 46, 0.42)',
    s3:      'rgba(58, 58, 60, 0.35)',
    s4:      'rgba(72, 72, 74, 0.45)',
    s5:      'rgba(99, 99, 102, 0.45)',
    border:  'rgba(255, 255, 255, 0.08)',
    borderV: 'rgba(255, 255, 255, 0.15)',
    spec:    'rgba(255, 255, 255, 0.04)',
    t1: '#FFFFFF',
    t2: '#EBEBF599',
    t3: '#EBEBF54D',
    t4: '#8E8E93',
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
    rose:    '#FF453A',
    mono: "'JetBrains Mono', monospace",
    sans: "'Outfit', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    shadow: '0 8px 32px rgba(0, 0, 0, 0.4), inset 0 1px 0 rgba(255, 255, 255, 0.06)',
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
    t2: 'rgba(60, 60, 67, 0.6)',
    t3: 'rgba(60, 60, 67, 0.3)',
    t4: '#8E8E93',
    violet:  '#000000',
    violet2: '#3C3C43',
    violetT: '#FFFFFF',
    violetG: 'rgba(0, 0, 0, 0.06)',
    violetD: 'rgba(0, 0, 0, 0.03)',
    green:   '#34C759',
    greenG:  'rgba(52, 199, 89, 0.1)',
    amber:   '#FF9500',
    amberG:  'rgba(255, 149, 0, 0.1)',
    cyan:    '#32ADE6',
    cyanG:   'rgba(50, 173, 230, 0.1)',
    rose:    '#FF3B30',
    mono: "'JetBrains Mono', monospace",
    sans: "'Outfit', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    shadow: '0 8px 32px rgba(0, 0, 0, 0.06), inset 0 1px 0 rgba(255, 255, 255, 0.8)',
  },
  'dark-ios': {
    name: 'Escuro',
    bg:      '#000000',
    s1:      'rgba(28, 28, 30, 0.38)',
    s2:      'rgba(44, 44, 46, 0.42)',
    s3:      'rgba(58, 58, 60, 0.35)',
    s4:      'rgba(72, 72, 74, 0.45)',
    s5:      'rgba(99, 99, 102, 0.45)',
    border:  'rgba(255, 255, 255, 0.08)',
    borderV: 'rgba(10, 132, 255, 0.30)',
    spec:    'rgba(255, 255, 255, 0.04)',
    t1: '#FFFFFF',
    t2: '#EBEBF599',
    t3: '#EBEBF54D',
    t4: '#8E8E93',
    violet:  '#0A84FF',  // iOS Blue
    violet2: '#5AC8FA',  // iOS Light Blue
    violetT: '#FFFFFF',
    violetG: 'rgba(10, 132, 255, 0.12)',
    violetD: 'rgba(10, 132, 255, 0.06)',
    green:   '#32D74B',
    greenG:  'rgba(50, 215, 75, 0.1)',
    amber:   '#FF9F0A',
    amberG:  'rgba(255, 159, 10, 0.1)',
    cyan:    '#64D2FF',
    cyanG:   'rgba(100, 210, 255, 0.1)',
    rose:    '#FF453A',
    mono: "'JetBrains Mono', monospace",
    sans: "'Outfit', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    shadow: '0 8px 32px rgba(0, 0, 0, 0.4), inset 0 1px 0 rgba(255, 255, 255, 0.06)',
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
    borderV: 'rgba(0, 122, 255, 0.30)',
    spec:    'rgba(0, 0, 0, 0.03)',
    t1: '#000000',
    t2: 'rgba(60, 60, 67, 0.6)',
    t3: 'rgba(60, 60, 67, 0.3)',
    t4: '#8E8E93',
    violet:  '#007AFF',
    violet2: '#32ADE6',
    violetT: '#FFFFFF',
    violetG: 'rgba(0, 122, 255, 0.08)',
    violetD: 'rgba(0, 122, 255, 0.04)',
    green:   '#34C759',
    greenG:  'rgba(52, 199, 89, 0.1)',
    amber:   '#FF9500',
    amberG:  'rgba(255, 149, 0, 0.1)',
    cyan:    '#32ADE6',
    cyanG:   'rgba(50, 173, 230, 0.1)',
    rose:    '#FF3B30',
    mono: "'JetBrains Mono', monospace",
    sans: "'Outfit', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    shadow: '0 8px 32px rgba(0, 0, 0, 0.06), inset 0 1px 0 rgba(255, 255, 255, 0.8)',
  },
}
