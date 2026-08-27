import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { Sidebar } from './Sidebar'

describe('Sidebar widget navigation', () => {
  it('exposes one Widgets route and no separate Skins route', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <Sidebar active="widgets" setActive={vi.fn()} activeProfile={null} onOpenProfile={vi.fn()} />
      </ThemeProvider>,
    )

    expect(markup.match(/>Widgets</g)).toHaveLength(1)
    expect(markup).not.toContain('>Skins<')
  })
})
