export interface SavedSkinMeta {
  id: string
  name: string
  widget_type: string
}

export type SkinSaveFeedbackKind = 'success' | 'info' | 'error'

export function getSkinSavePresentation(savedSkin: SavedSkinMeta | null, saving: boolean) {
  if (saving) {
    return { disabled: true, label: 'Salvando...' }
  }
  if (savedSkin) {
    return { disabled: true, label: `✓ Salva como "${savedSkin.name}"` }
  }
  return { disabled: false, label: '+ Salvar na biblioteca' }
}

export function shouldShowSkinSaveFeedback(kind: SkinSaveFeedbackKind) {
  return kind === 'error'
}
