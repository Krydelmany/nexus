import { describe, expect, it } from 'vitest'
import { buildSkinSrcDoc } from './skinUtils'

describe('buildSkinSrcDoc accessibility harness', () => {
  it('injects profile tokens and an overflow safety fit into skin iframes', () => {
    const src = buildSkinSrcDoc(
      '<div>Player</div>',
      385,
      210,
      { '--ui-scale': '1.3', '--text-primary': '#ffffff' },
    )

    expect(src).toContain('--ui-scale: 1.3;')
    expect(src).toContain('--text-primary: #ffffff;')
    expect(src).toContain('Math.min(W / sw, H / sh, 1)')
    expect(src).toContain('<body><div>Player</div><script>')
  })

  it('gives the skin the viewer first name without letting it close the script tag', () => {
    const src = buildSkinSrcDoc('<div />', 100, 100, undefined, { firstName: ' Ana</script> ' })

    expect(src).toContain('window.nexusUser = {"firstName":"Ana\\u003c/script>"};')
    expect(src.match(/<\/script>/g)).toHaveLength(2)
  })

  it('leaves window.nexusUser undefined when there is no profile name', () => {
    expect(buildSkinSrcDoc('<div />', 100, 100)).not.toContain('nexusUser')
    expect(buildSkinSrcDoc('<div />', 100, 100, undefined, { firstName: null })).not.toContain('nexusUser')
  })

  it('ignores entries that are not CSS custom properties', () => {
    const src = buildSkinSrcDoc('<div />', 100, 100, { color: 'red' })

    expect(src).not.toContain('color: red;')
  })
})
