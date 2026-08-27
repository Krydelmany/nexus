export type SkinOperationResult = {
  ok: boolean
  message: string
}

function failureMessage(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback
}

export async function runApplySkinOperation({
  skinId,
  targetWidgetId,
  requestApply,
  onConfirmed,
}: {
  skinId: string
  targetWidgetId: string
  requestApply: (skinId: string, widgetId: string) => Promise<unknown>
  onConfirmed: (widgetId: string) => void
}): Promise<SkinOperationResult> {
  try {
    await requestApply(skinId, targetWidgetId)
    onConfirmed(targetWidgetId)
    return { ok: true, message: 'Skin aplicada com sucesso.' }
  } catch (error) {
    return { ok: false, message: failureMessage(error, 'Não foi possível aplicar a skin.') }
  }
}

export async function runClearSkinOperation({
  targetWidgetId,
  requestClear,
  onConfirmed,
}: {
  targetWidgetId: string
  requestClear: (widgetId: string) => Promise<unknown>
  onConfirmed: (widgetId: string) => void
}): Promise<SkinOperationResult> {
  try {
    await requestClear(targetWidgetId)
    onConfirmed(targetWidgetId)
    return { ok: true, message: 'Aparência nativa restaurada.' }
  } catch (error) {
    return { ok: false, message: failureMessage(error, 'Não foi possível restaurar a aparência nativa.') }
  }
}

export async function runDeleteSkinOperation({
  skinId,
  requestDelete,
}: {
  skinId: string
  requestDelete: (skinId: string) => Promise<unknown>
}): Promise<SkinOperationResult> {
  try {
    await requestDelete(skinId)
    return { ok: true, message: 'Skin excluída da biblioteca.' }
  } catch (error) {
    return { ok: false, message: failureMessage(error, 'Não foi possível excluir a skin.') }
  }
}
