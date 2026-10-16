// Formatação de hora/data do device. pt-BR fixo (idioma do produto) e funções
// puras para serem testáveis sem depender do relógio real.

export function formatClock(date: Date): string {
  const hours = String(date.getHours()).padStart(2, '0')
  const minutes = String(date.getMinutes()).padStart(2, '0')
  return `${hours}:${minutes}`
}

const WEEKDAY_SHORT = new Intl.DateTimeFormat('pt-BR', { weekday: 'short' })
const MONTH_SHORT = new Intl.DateTimeFormat('pt-BR', { month: 'short' })

// "qua, 15 out" — data curta da barra superior (sem os pontos de abreviação).
export function formatShortDate(date: Date): string {
  const weekday = WEEKDAY_SHORT.format(date).replace('.', '')
  const month = MONTH_SHORT.format(date).replace('.', '')
  return `${weekday}, ${date.getDate()} ${month}`
}

// "Boa noite, Giovani" — saudação do painel de espera. Sem nome, só o período.
export function greetingFor(date: Date, name?: string | null): string {
  const hour = date.getHours()
  const period = hour < 6 ? 'Boa madrugada' : hour < 12 ? 'Bom dia' : hour < 18 ? 'Boa tarde' : 'Boa noite'
  const first = name?.trim()
  return first ? `${period}, ${first}` : period
}

const FULL_DATE_FORMATTER = new Intl.DateTimeFormat('pt-BR', {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
})

// "quinta-feira, 17 de setembro" — usada no painel de espera (tela vazia).
export function formatFullDate(date: Date): string {
  return FULL_DATE_FORMATTER.format(date)
}
