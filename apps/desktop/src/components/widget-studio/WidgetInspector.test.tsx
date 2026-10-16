import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { Widget } from 'shared-types'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { WidgetInspectorView } from './WidgetInspector'
import { runQuickActionMutation, scheduleRemoveConfirmation } from './widgetInspectorState'

const idleOperation = { phase: 'idle' as const, message: null }

function renderInspector(widget: Widget, overrides: Partial<React.ComponentProps<typeof WidgetInspectorView>> = {}) {
  return renderToStaticMarkup(
    <ThemeProvider>
      <WidgetInspectorView
        widget={widget}
        supportedSizes={['large']}
        skinStatus={{ phase: 'ready', saved: false, skin: null }}
        operation={idleOperation}
        removeConfirm={false}
        skinName=""
        skinSaveFeedbackKind={null}
        onSkinNameChange={vi.fn()}
        onResize={vi.fn()}
        onOpenSkins={vi.fn()}
        onRestore={vi.fn()}
        onSave={vi.fn()}
        onRemove={vi.fn()}
        {...overrides}
      />
    </ThemeProvider>,
  )
}

describe('WidgetInspectorView', () => {
  it('shows only valid media sizes and explicit appearance actions', () => {
    const markup = renderInspector({
      id: 'media-1',
      type: 'media_player',
      label: 'Mídia',
      size: 'large',
      _skin_html: '<div />',
    } as Widget)

    expect(markup).toContain('Mídia')
    expect(markup).toContain('Grande 2×2')
    // Aparência vive no inspetor: "Nativa" + skins como opções, e um atalho para gerenciar.
    expect(markup).toContain('role="radiogroup" aria-label="Aparência do widget"')
    expect(markup).toContain('>Nativa<')
    expect(markup).toContain('aria-checked="false"')
    expect(markup).toContain('Ver todas as skins')
    expect(markup).not.toContain('Voltar à nativa')
    expect(markup).toContain('Salvar na biblioteca')
    expect(markup).toContain('Nome da skin')
    expect(markup).not.toContain('Pequeno 1×1')
  })

  it('keeps non-skinnable widgets on their native appearance', () => {
    const markup = renderInspector(
      { id: 'timer-1', type: 'timer', label: 'Timer', size: 'small' } as Widget,
      {
        supportedSizes: ['small', 'medium'],
        skinStatus: { phase: 'idle', saved: false, skin: null },
      },
    )

    expect(markup).not.toContain('Aparência')
    expect(markup).not.toContain('Instância')
    expect(markup).toContain('Pequeno')
    expect(markup).toContain('Médio')
    expect(markup).not.toContain('Aparência do widget')
    expect(markup).not.toContain('Ver todas as skins')
    expect(markup).not.toContain('Salvar na biblioteca')
  })

  it('exposes errors as alerts and asks for a second removal click', () => {
    const markup = renderInspector(
      { id: 'timer-1', type: 'timer', label: 'Timer', size: 'small' } as Widget,
      {
        supportedSizes: ['small'],
        skinStatus: { phase: 'idle', saved: false, skin: null },
        operation: { phase: 'error', message: 'Não foi possível remover.' },
        removeConfirm: true,
      },
    )

    expect(markup).toContain('role="alert"')
    expect(markup).toContain('Não foi possível remover.')
    expect(markup).toContain('Confirmar remoção')
  })

  it('identifies a duplicate skin through the persisted name', () => {
    const markup = renderInspector(
      {
        id: 'system-1',
        type: 'system_monitor',
        label: 'Sistema',
        size: 'medium',
        _skin_html: '<div />',
      } as Widget,
      {
        supportedSizes: ['medium', 'large'],
        skinStatus: {
          phase: 'ready',
          saved: true,
          skin: {
            id: 'skin-1',
            name: 'Neon',
            widget_type: 'system_monitor',
            created_at: '2026-08-27T00:00:00Z',
          },
        },
        operation: { phase: 'success', message: 'Esta skin já estava salva como "Neon".' },
        skinSaveFeedbackKind: 'info',
      },
    )

    expect(markup).toContain('Salva como &quot;Neon&quot;')
    expect(markup).not.toContain('Esta skin já estava salva')
    expect(markup).not.toContain('Nome da skin')
  })
})

describe('runQuickActionMutation', () => {
  it('confirms the target only after a successful result', async () => {
    const onConfirmed = vi.fn()

    const operation = await runQuickActionMutation({
      widgetId: 'timer-1',
      request: async () => ({ status: 'success' }),
      successMessage: 'Widget atualizado.',
      fallbackMessage: 'Não foi possível atualizar.',
      onConfirmed,
    })

    expect(operation).toEqual({ phase: 'success', message: 'Widget atualizado.' })
    expect(onConfirmed).toHaveBeenCalledOnce()
    expect(onConfirmed).toHaveBeenCalledWith('timer-1')
  })

  it('turns a rejected callback into an explicit error without confirming', async () => {
    const onConfirmed = vi.fn()

    const operation = await runQuickActionMutation({
      widgetId: 'timer-1',
      request: async () => { throw new Error('Backend indisponível.') },
      successMessage: 'Widget atualizado.',
      fallbackMessage: 'Não foi possível atualizar.',
      onConfirmed,
    })

    expect(operation).toEqual({ phase: 'error', message: 'Backend indisponível.' })
    expect(onConfirmed).not.toHaveBeenCalled()
  })
})

it('expires destructive confirmation after three seconds', () => {
  vi.useFakeTimers()
  const onExpire = vi.fn()

  try {
    const timer = scheduleRemoveConfirmation(onExpire)
    vi.advanceTimersByTime(2_999)
    expect(onExpire).not.toHaveBeenCalled()

    vi.advanceTimersByTime(1)
    expect(onExpire).toHaveBeenCalledOnce()
    clearTimeout(timer)
  } finally {
    vi.useRealTimers()
  }
})

describe('WidgetInspectorView skin picker', () => {
  it('marks Nativa as selected when the widget has no skin', () => {
    const markup = renderInspector({
      id: 'media-2',
      type: 'media_player',
      label: 'Mídia',
      size: 'large',
    } as Widget)

    expect(markup).toMatch(/role="radio" aria-checked="true"[^>]*>(?:(?!<\/button>)[\s\S])*>Nativa</)
  })
})
