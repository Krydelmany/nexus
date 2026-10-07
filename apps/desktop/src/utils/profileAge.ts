import type { AgeRange } from '../types/desktop'

// Espelha a derivação do backend (user_profile_store.age_range_from_birthdate):
// a data de nascimento é a fonte de verdade da faixa etária; o formulário usa
// estas funções só para pré-visualizar antes de salvar.
export function ageFromBirthdate(birthdate: string, today: Date = new Date()): number | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(birthdate.trim())
  if (!match) return null
  const year = Number(match[1])
  const month = Number(match[2]) - 1
  const day = Number(match[3])
  const born = new Date(year, month, day)
  if (born.getFullYear() !== year || born.getMonth() !== month || born.getDate() !== day) return null
  if (born > today) return null

  let age = today.getFullYear() - born.getFullYear()
  const beforeBirthday =
    today.getMonth() < born.getMonth() ||
    (today.getMonth() === born.getMonth() && today.getDate() < born.getDate())
  if (beforeBirthday) age -= 1
  return age
}

export function ageRangeFromBirthdate(
  birthdate: string,
  today: Date = new Date(),
): AgeRange | null {
  const age = ageFromBirthdate(birthdate, today)
  if (age === null) return null
  if (age < 13) return 'child'
  if (age < 18) return 'teen'
  if (age < 60) return 'adult'
  return 'elderly'
}

// A data é exibida em dd/mm/aaaa (independente do locale do navegador, que o
// input[type=date] nativo segue) e convertida para ISO antes de ir ao backend.
export function maskBirthdateInput(text: string): string {
  const digits = text.replace(/\D/g, '').slice(0, 8)
  if (digits.length <= 2) return digits
  if (digits.length <= 4) return `${digits.slice(0, 2)}/${digits.slice(2)}`
  return `${digits.slice(0, 2)}/${digits.slice(2, 4)}/${digits.slice(4)}`
}

export function parseBirthdateInput(text: string): string | null {
  const match = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(text.trim())
  if (!match) return null
  const iso = `${match[3]}-${match[2]}-${match[1]}`
  return ageFromBirthdate(iso) === null ? null : iso
}

export function formatBirthdateInput(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso.trim())
  return match ? `${match[3]}/${match[2]}/${match[1]}` : ''
}
