/**
 * Testes para a lógica de interpolação da barra de progresso do media player.
 *
 * BUG documentado: quando o usuário pausa e retoma sem que position_s mude
 * (o valor inteiro truncado é o mesmo), anchorTime nunca é resetado. O rAF
 * calcula elapsed incluindo todo o tempo de pausa → barra salta para frente.
 */

import { describe, it, expect } from 'vitest'
import {
  type ProgressAnchor,
  computeInterpolatedPos,
  applyServerPositionUpdate,
  applyPlayingChange,
} from '../utils/mediaProgressLogic'

describe('computeInterpolatedPos', () => {
  it('interpola suavemente durante reprodução', () => {
    const anchor: ProgressAnchor = { pos: 30, time: 0, playing: true, duration: 180 }
    expect(computeInterpolatedPos(anchor, 1000)).toBeCloseTo(31.0, 1)
    expect(computeInterpolatedPos(anchor, 2500)).toBeCloseTo(32.5, 1)
  })

  it('retorna posição fixa quando pausado', () => {
    const anchor: ProgressAnchor = { pos: 45, time: 0, playing: false, duration: 180 }
    expect(computeInterpolatedPos(anchor, 5000)).toBe(45)
    expect(computeInterpolatedPos(anchor, 99999)).toBe(45)
  })

  it('não ultrapassa a duração da faixa', () => {
    const anchor: ProgressAnchor = { pos: 298, time: 0, playing: true, duration: 300 }
    expect(computeInterpolatedPos(anchor, 10_000)).toBe(300)
  })
})

describe('applyServerPositionUpdate', () => {
  it('atualiza pos e time ao receber nova posição do servidor', () => {
    const anchor: ProgressAnchor = { pos: 10, time: 0, playing: true, duration: 200 }
    const updated = applyServerPositionUpdate(anchor, 11, 1000)
    expect(updated.pos).toBe(11)
    expect(updated.time).toBe(1000)
    expect(updated.playing).toBe(true) // não altera playing
  })

  it('seek manual parte da nova posição corretamente', () => {
    const anchor: ProgressAnchor = { pos: 100, time: 0, playing: true, duration: 300 }
    const afterSeek = applyServerPositionUpdate(anchor, 150, 5000)
    expect(computeInterpolatedPos(afterSeek, 5000)).toBeCloseTo(150, 1)
    expect(computeInterpolatedPos(afterSeek, 6000)).toBeCloseTo(151, 1)
  })
})

describe('applyPlayingChange', () => {
  it('congela posição ao pausar', () => {
    const anchor: ProgressAnchor = { pos: 44, time: 0, playing: true, duration: 240 }
    const paused = applyPlayingChange(anchor, false, 44, 1000)
    expect(paused.playing).toBe(false)
    expect(computeInterpolatedPos(paused, 60_000)).toBe(44)
  })

  it('reseta anchorTime ao retomar — posição não salta para frente', () => {
    // Âncora: tocando, pos=44, anchorTime=0
    const T0 = 0
    let anchor: ProgressAnchor = { pos: 44, time: T0, playing: true, duration: 240 }

    // Pausa em T=1s — position_s não mudou (mesmo inteiro)
    anchor = applyPlayingChange(anchor, false, 44, T0 + 1000)

    // 5 segundos de pausa
    const RESUME_TIME = T0 + 6000

    // Retoma — anchorTime DEVE ser resetado para RESUME_TIME
    anchor = applyPlayingChange(anchor, true, 44, RESUME_TIME)

    // 200ms após retomar, posição deve ser ~44.2s, não ~50.2s
    const pos = computeInterpolatedPos(anchor, RESUME_TIME + 200)
    expect(pos).toBeCloseTo(44.2, 0)
    expect(pos).toBeLessThan(45) // nunca deve pular para frente
  })

  it('após longa pausa (2 min), retoma do ponto correto', () => {
    const PAUSE_TIME = 500
    let anchor: ProgressAnchor = { pos: 120, time: 0, playing: true, duration: 300 }

    anchor = applyPlayingChange(anchor, false, 120, PAUSE_TIME)

    const RESUME_TIME = PAUSE_TIME + 120_000
    anchor = applyPlayingChange(anchor, true, 120, RESUME_TIME)

    // 3 segundos após retomar → ~123s
    expect(computeInterpolatedPos(anchor, RESUME_TIME + 3000)).toBeCloseTo(123, 0)
  })
})
