import { describe, expect, it } from 'vitest'
import {
  ageFromBirthdate,
  ageRangeFromBirthdate,
  formatBirthdateInput,
  maskBirthdateInput,
  parseBirthdateInput,
} from './profileAge'

const TODAY = new Date(2026, 8, 22)

describe('ageFromBirthdate', () => {
  it('conta anos completos, não o ano corrente', () => {
    expect(ageFromBirthdate('1990-09-22', TODAY)).toBe(36)
    expect(ageFromBirthdate('1990-09-23', TODAY)).toBe(35)
    expect(ageFromBirthdate('1990-12-31', TODAY)).toBe(35)
  })

  it('rejeita formatos inválidos, datas inexistentes e futuras', () => {
    expect(ageFromBirthdate('', TODAY)).toBeNull()
    expect(ageFromBirthdate('22/09/1990', TODAY)).toBeNull()
    expect(ageFromBirthdate('1990-02-31', TODAY)).toBeNull()
    expect(ageFromBirthdate('2030-01-01', TODAY)).toBeNull()
  })
})

describe('ageRangeFromBirthdate', () => {
  it('deriva a faixa etária nos limites', () => {
    expect(ageRangeFromBirthdate('2014-09-22', TODAY)).toBe('child')
    expect(ageRangeFromBirthdate('2013-09-22', TODAY)).toBe('teen')
    expect(ageRangeFromBirthdate('2009-09-22', TODAY)).toBe('teen')
    expect(ageRangeFromBirthdate('2008-09-22', TODAY)).toBe('adult')
    expect(ageRangeFromBirthdate('1967-09-22', TODAY)).toBe('adult')
    expect(ageRangeFromBirthdate('1966-09-22', TODAY)).toBe('elderly')
  })

  it('devolve null quando a data não é válida', () => {
    expect(ageRangeFromBirthdate('', TODAY)).toBeNull()
  })
})

describe('máscara dd/mm/aaaa', () => {
  it('insere as barras enquanto digita e limita a 8 dígitos', () => {
    expect(maskBirthdateInput('2')).toBe('2')
    expect(maskBirthdateInput('2209')).toBe('22/09')
    expect(maskBirthdateInput('22091990')).toBe('22/09/1990')
    expect(maskBirthdateInput('22/09/1990999')).toBe('22/09/1990')
    expect(maskBirthdateInput('abc')).toBe('')
  })

  it('converte para ISO só quando a data é real e passada', () => {
    expect(parseBirthdateInput('22/09/1990')).toBe('1990-09-22')
    expect(parseBirthdateInput('31/02/1990')).toBeNull()
    expect(parseBirthdateInput('22/09/199')).toBeNull()
    expect(parseBirthdateInput('01/01/2999')).toBeNull()
  })

  it('formata ISO de volta para exibição', () => {
    expect(formatBirthdateInput('1990-09-22')).toBe('22/09/1990')
    expect(formatBirthdateInput('')).toBe('')
  })
})
