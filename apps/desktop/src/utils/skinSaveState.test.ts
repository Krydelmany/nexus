import { describe, expect, it } from 'vitest'
import { getSkinSavePresentation, shouldShowSkinSaveFeedback } from './skinSaveState'

describe('skin save presentation', () => {
  it('disables saving and identifies the saved skin', () => {
    const presentation = getSkinSavePresentation({
      id: 'skin-1',
      name: 'Homem Aranha',
      widget_type: 'system_monitor',
    }, false)

    expect(presentation).toEqual({
      disabled: true,
      label: '✓ Salva como "Homem Aranha"',
    })
  })

  it('keeps an unsaved active skin available to save', () => {
    expect(getSkinSavePresentation(null, false)).toEqual({
      disabled: false,
      label: '+ Salvar na biblioteca',
    })
  })

  it('keeps inline feedback only for errors', () => {
    expect(shouldShowSkinSaveFeedback('success')).toBe(false)
    expect(shouldShowSkinSaveFeedback('info')).toBe(false)
    expect(shouldShowSkinSaveFeedback('error')).toBe(true)
  })
})
