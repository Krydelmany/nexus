// Formatação de hora/data do device. pt-BR fixo (idioma do produto) e funções
// puras para serem testáveis sem depender do relógio real.

export function formatClock(date: Date): string {
  const hours = String(date.getHours()).padStart(2, '0')
  const minutes = String(date.getMinutes()).padStart(2, '0')
  return `${hours}:${minutes}`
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
