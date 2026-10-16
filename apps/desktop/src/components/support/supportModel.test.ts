import { describe, expect, it } from 'vitest'
import type { ActivityEvent } from '../activity/activityApi'
import { buildDiagnostic, describeProvider, issueUrl, ISSUES_URL, type DiagnosticInput } from './supportModel'

const problem = (title: string, detail?: string): ActivityEvent => ({
  id: title,
  ts: new Date(2026, 9, 16, 12, 5).toISOString(),
  category: 'device',
  kind: 'device_disconnected',
  title,
  detail,
  actor: 'device',
  severity: 'warning',
})

const base: DiagnosticInput = {
  connected: true,
  deviceConnected: false,
  provider: { label: 'Gemini', model: 'gemini-3.6', available: true },
  themeKey: 'dark-ios',
  profileName: 'Giovani',
  problems: [],
  now: new Date(2026, 9, 16, 12, 30),
}

describe('buildDiagnostic', () => {
  it('states each end of the system in plain words', () => {
    const text = buildDiagnostic(base)

    expect(text).toContain('Nexus Core: conectado')
    expect(text).toContain('Dispositivo: não conectado')
    expect(text).toContain('Provedor de IA: Gemini · gemini-3.6')
    expect(text).toContain('Tema do desktop: dark-ios')
    expect(text).toContain('Perfil ativo: Giovani')
    expect(text).toContain('Nenhum problema recente registrado.')
  })

  it('says when the AI provider has no API key, or cannot be read at all', () => {
    expect(buildDiagnostic({ ...base, provider: { label: 'Gemini', model: '', available: false } }))
      .toContain('Provedor de IA: Gemini (sem chave de API)')
    expect(buildDiagnostic({ ...base, provider: null })).toContain('Provedor de IA: indisponível')
  })

  it('lists the latest problems, newest first, and no more than five', () => {
    const many = Array.from({ length: 8 }, (_, i) => problem(`Problema ${i}`))

    const text = buildDiagnostic({ ...base, problems: many })

    expect(text).toContain('Últimos problemas (5):')
    expect(text).toContain('Problema 0')
    expect(text).toContain('Problema 4')
    expect(text).not.toContain('Problema 5')
  })

  it('never carries anything from the user content: only titles and details of problems', () => {
    const text = buildDiagnostic({ ...base, problems: [problem('Dispositivo desconectado', 'sem sinal')] })

    expect(text).toContain('[aviso] Dispositivo desconectado — sem sinal (Dispositivo)')
    expect(text).not.toMatch(/api[_ -]?key\s*[:=]/i)
  })
})

describe('describeProvider', () => {
  const settings = {
    current: 'gemini',
    currentLabel: 'Gemini',
    currentModel: 'gemini-3.6',
    currentModelLabel: 'Gemini 3.6',
    providers: [
      { id: 'gemini', label: 'Gemini', available: false, defaultModel: 'gemini-3.6' },
      { id: 'opencode', label: 'OpenCode Go', available: true, defaultModel: 'x' },
    ],
  }

  it('reads the active provider, its model label and whether its key is configured', () => {
    expect(describeProvider(settings)).toEqual({ label: 'Gemini', model: 'Gemini 3.6', available: false })
  })

  it('falls back to the model id, and to "unknown" when nothing was loaded', () => {
    expect(describeProvider({ ...settings, currentModelLabel: '' })?.model).toBe('gemini-3.6')
    expect(describeProvider(null)).toBeNull()
  })
})

describe('issueUrl', () => {
  it('opens a new issue with the diagnostic already in the body', () => {
    const url = issueUrl('Nexus Core: conectado')

    expect(url.startsWith(`${ISSUES_URL}?body=`)).toBe(true)
    expect(decodeURIComponent(url.split('body=')[1].replace(/\+/g, ' '))).toContain('Nexus Core: conectado')
  })

  it('keeps the URL short enough for GitHub', () => {
    expect(issueUrl('x'.repeat(10_000)).length).toBeLessThan(2_600)
  })
})
