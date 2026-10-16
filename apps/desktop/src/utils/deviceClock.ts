const WEEKDAY_SHORT = new Intl.DateTimeFormat('pt-BR', { weekday: 'short' })
const MONTH_SHORT = new Intl.DateTimeFormat('pt-BR', { month: 'short' })

// Mesmo formato da barra do device (apps/device/src/utils/clock.ts): "qua, 15 out".
export function formatShortDate(date: Date): string {
  const weekday = WEEKDAY_SHORT.format(date).replace('.', '')
  const month = MONTH_SHORT.format(date).replace('.', '')
  return `${weekday}, ${date.getDate()} ${month}`
}
