import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { ConfirmButton } from './ConfirmButton'

function render(props: Partial<Parameters<typeof ConfirmButton>[0]> = {}) {
  return renderToStaticMarkup(
    <ConfirmButton variant="block" armed={false} idleLabel="Limpar tudo" armedLabel="Confirmar limpeza" {...props} />,
  )
}

describe('ConfirmButton', () => {
  it('shows the idle label directly after the trash icon, without data-armed', () => {
    const markup = render()

    expect(markup).toMatch(/<button[^>]*type="button"[^>]*>\s*<svg[^>]*aria-hidden="true"[\s\S]*?<\/svg>Limpar tudo<\/button>/)
    expect(markup).not.toContain('data-armed')
  })

  it('swaps to the armed label and flags the armed state for the shared animation', () => {
    const markup = render({ armed: true })

    expect(markup).toContain('data-armed="true"')
    expect(markup).toContain('>Confirmar limpeza</button>')
    expect(markup).not.toContain('Limpar tudo')
  })

  it('draws a trash can whose lid is a separate path, so the lid can animate on its own', () => {
    const markup = render()

    expect(markup).toContain('class="nx-trash__lid"')
    expect(markup).toContain('nx-trash-host')
  })

  it('applies the variant and the caller class, and forwards native button props', () => {
    const markup = render({ variant: 'pill', className: 'extra', disabled: true, title: 'Dica' })

    expect(markup).toContain('nx-confirm--pill')
    expect(markup).toContain('class="nx-confirm nx-trash-host nx-confirm--pill extra"')
    expect(markup).toMatch(/<button[^>]*disabled=""/)
    expect(markup).toContain('title="Dica"')
  })

  it('sizes the icon per variant unless the caller overrides it', () => {
    expect(render({ variant: 'block' })).toContain('width="15"')
    expect(render({ variant: 'pill' })).toContain('width="16"')
    expect(render({ variant: 'toolbar' })).toContain('width="14"')
    expect(render({ variant: 'toolbar', iconSize: 20 })).toContain('width="20"')
  })
})
