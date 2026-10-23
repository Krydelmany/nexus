import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import stylesheetText from '../../index.css?raw'
import { NexusLogo } from './NexusLogo'


afterEach(() => vi.unstubAllGlobals())

describe('Nexus brand color', () => {
  // A marca é azul em todos os temas; Mono só tira a cor da interface.
  // Ciano → azul nos dois fundos; no claro, um passo mais fundo para manter a forma.
  it.each([
    ['dark-mono', '#2F6FEB'],
    ['dark-ios', '#2F6FEB'],
    ['light-mono', '#1E4FC8'],
    ['light-ios', '#1E4FC8'],
  ])('renders the Polar palette suited to the %s background', (theme, expectedStop) => {
    vi.stubGlobal('localStorage', { getItem: () => theme })
    const markup = renderToStaticMarkup(<ThemeProvider><NexusLogo /></ThemeProvider>)
    expect(markup).toContain(`stop-color="${expectedStop}"`)
    if (theme.startsWith('light')) expect(markup).not.toContain('stop-color="#2F6FEB"')
    expect(markup).toContain('linearGradient')
    expect(markup).toContain('radialGradient')
    expect(markup).toContain('url(#')
    // Sem contorno: o salto ciano → azul já define a borda das fitas.
    expect(markup).not.toContain('stroke=')
    // Diamond core from the repo is kept, not the kit's circle.
    expect(markup).toContain('<rect')
    expect(markup).not.toContain('<circle')
  })

  it('supports an explicit neutral color for secondary placements', () => {
    const markup = renderToStaticMarkup(<ThemeProvider><NexusLogo color="#8E8E93" /></ThemeProvider>)
    expect(markup).toContain('color:#8E8E93')
    expect(markup).not.toContain('stroke=')
  })

  it('uses the kit orbit choreography while processing', () => {
    const markup = renderToStaticMarkup(<ThemeProvider><NexusLogo thinking label="Logo em processamento" /></ThemeProvider>)

    expect(markup).toContain('nexus-logo__ribbons nexus-logo__ribbons--orbit')
    expect(markup).toContain('<g class="nexus-logo__core">')
    expect(markup).not.toContain('nexus-logo__core--active')
    expect(stylesheetText).toContain('animation: nexusRibbonsOrbit 4.8s cubic-bezier(.65, 0, .35, 1) infinite')
    expect(stylesheetText).toContain('21%, 33% { transform: rotate(90deg); }')
    expect(stylesheetText).toContain('96%, 100% { transform: rotate(360deg); }')
  })
})
