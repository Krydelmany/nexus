import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import stylesheetText from '../../index.css?raw'
import { NexusLogo } from './NexusLogo'


afterEach(() => vi.unstubAllGlobals())

describe('Nexus brand color', () => {
  it.each([
    ['dark-mono', '#FFFFFF'],
    ['light-mono', '#000000'],
  ])('stays neutral in the %s theme instead of adopting the control accent', (theme, expectedColor) => {
    vi.stubGlobal('localStorage', { getItem: () => theme })
    const markup = renderToStaticMarkup(<ThemeProvider><NexusLogo /></ThemeProvider>)
    expect(markup).toContain(`color:${expectedColor}`)
    expect(markup).toContain('fill="currentColor"')
    expect(markup).not.toContain('url(#')
  })

  it.each([
    ['dark-ios', '#FFFFFF'],
    ['light-ios', '#000000'],
  ])('renders the Polar palette in the normal %s theme', (theme, expectedColor) => {
    vi.stubGlobal('localStorage', { getItem: () => theme })
    const markup = renderToStaticMarkup(<ThemeProvider><NexusLogo /></ThemeProvider>)
    expect(markup).toContain(`color:${expectedColor}`)
    expect(markup).toContain('linearGradient')
    expect(markup).toContain('radialGradient')
    expect(markup).toContain('url(#')
    // Diamond core from the repo is kept, not the kit's circle.
    expect(markup).toContain('<rect')
    expect(markup).not.toContain('<circle')
  })

  it('supports an explicit neutral color for secondary placements', () => {
    const markup = renderToStaticMarkup(<ThemeProvider><NexusLogo color="#8E8E93" /></ThemeProvider>)
    expect(markup).toContain('color:#8E8E93')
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
