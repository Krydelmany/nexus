import { describe, expect, it } from 'vitest'
import type { CatalogPackage, PluginVersion } from 'shared-types'
import {
  defaultVersion,
  formatDuration,
  journey,
  packageAuthor,
  packageTitle,
  reasonText,
  scenarioLabel,
  thresholdLabel,
} from './pluginsModel'

const base: PluginVersion = { version: '0.1.0', state: 'draft', revision: 1, last_reason: 'package-staged', assessment: null }
const pkg = (versions: PluginVersion[], deployment: CatalogPackage['deployment'] = null): CatalogPackage => ({
  package_id: 'thermal-guardian-human', versions, deployment,
})
const tones = (p: CatalogPackage, v: PluginVersion) => Object.fromEntries(journey(p, v).map(step => [step.key, step.tone]))

describe('plugin journey', () => {
  it('keeps unregistered facts unknown instead of successful', () => {
    expect(tones(pkg([base]), base)).toEqual({
      contract: 'unknown', package: 'done', assessment: 'waiting', approval: 'waiting', execution: 'waiting', safety: 'unknown',
    })
  })

  it('marks a failed assessment and a quarantine as failures', () => {
    const quarantined: PluginVersion = { ...base, state: 'quarantined', last_reason: 'runtime-violation-limit',
      assessment: { status: 'failed', created_at: '2026-10-17T12:00:00Z', verification_codes: [] } }
    const result = tones(pkg([quarantined]), quarantined)
    expect(result.assessment).toBe('failed')
    expect(result.approval).toBe('failed')
    expect(result.safety).toBe('failed')
  })

  it('flags an altered artifact on the package step', () => {
    const altered: PluginVersion = { ...base, state: 'quarantined', last_reason: 'artifact-integrity-failed' }
    expect(journey(pkg([altered]), altered)[1]).toMatchObject({ key: 'package', tone: 'failed' })
  })

  it('reads execution only for the selected version', () => {
    const approved: PluginVersion = { ...base, version: '0.2.0', state: 'approved', revision: 3, last_reason: 'host-approved' }
    const deployment = { state: 'degraded' as const, revision: 2, active_version: '0.2.0', previous_version: '0.1.0', last_reason: 'provider-unavailable' }
    const p = pkg([base, approved], deployment)
    expect(journey(p, approved)[4]).toMatchObject({ tone: 'warning', status: 'Degradado' })
    expect(journey(p, base)[4]).toMatchObject({ tone: 'waiting', status: 'Versão anterior' })
  })

  it('reports an unconfirmed safe state on the active version', () => {
    const approved: PluginVersion = { ...base, state: 'approved', last_reason: 'host-approved' }
    const p = pkg([approved], { state: 'disabled', revision: 4, active_version: '0.1.0', previous_version: null, last_reason: 'safe-state-unconfirmed' })
    expect(journey(p, approved)[5]).toMatchObject({ tone: 'failed', status: 'Estado seguro não confirmado' })
  })

  it('focuses the active version, otherwise the newest', () => {
    const newer: PluginVersion = { ...base, version: '0.10.0' }
    const older: PluginVersion = { ...base, version: '0.2.0' }
    expect(defaultVersion(pkg([older, newer])).version).toBe('0.10.0')
    expect(defaultVersion(pkg([older, newer], { state: 'active', revision: 1, active_version: '0.2.0', previous_version: null, last_reason: 'deployment-activated' })).version).toBe('0.2.0')
  })
})

describe('plugin labels', () => {
  it('derives the author and a readable title from the package id', () => {
    expect(packageAuthor('thermal-guardian-human')).toBe('human')
    expect(packageAuthor('thermal-guardian-llm')).toBe('llm')
    expect(packageAuthor('thermal-guardian-candidate')).toBe('llm')
    expect(packageAuthor('weather')).toBeNull()
    expect(packageTitle('thermal-guardian-llm')).toBe('Thermal Guardian')
  })

  it('formats policy values for people', () => {
    expect(thresholdLabel({ comparison: 'gte', temperature_threshold: 30, temperature_unit: 'Cel' })).toBe('≥ 30 °C')
    expect(formatDuration(5000)).toBe('5 s')
    expect(formatDuration(1500)).toBe('1,5 s')
    expect(formatDuration(250)).toBe('250 ms')
  })

  it('does not translate inherited object names', () => {
    expect(reasonText('constructor')).toBeNull()
    expect(scenarioLabel('toString')).toBeNull()
    expect(reasonText('host-approved')).toContain('Aprovação')
  })
})
