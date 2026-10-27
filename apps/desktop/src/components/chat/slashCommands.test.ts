import { describe, expect, it } from 'vitest'
import { parsePluginCommand, parseSlashCommand, slashPreview, slashSuggestions } from './slashCommands'

describe('/plugin in the chat', () => {
  it('takes the request after the command, even empty', () => {
    expect(parsePluginCommand('/plugin acender o LED quando eu pausar a mídia')).toBe('acender o LED quando eu pausar a mídia')
    expect(parsePluginCommand('  /PLUGIN   piscar 3 vezes  ')).toBe('piscar 3 vezes')
    expect(parsePluginCommand('/plugin')).toBe('')
  })

  it('leaves everything else to the assistant', () => {
    expect(parsePluginCommand('adicione um timer')).toBeNull()
    expect(parsePluginCommand('/plugins')).toBeNull()
    expect(parsePluginCommand('quero um /plugin')).toBeNull()
    expect(parsePluginCommand('/skin neon')).toBeNull()
  })
})

describe('slash shortcuts', () => {
  it('lists every shortcut on "/" and narrows while typing', () => {
    expect(slashSuggestions('/').map(command => command.name)).toEqual(
      ['/widget', '/skin', '/organizar', '/plugin', '/desfazer', '/limpar'])
    expect(slashSuggestions('/PL').map(command => command.name)).toEqual(['/plugin'])
    expect(slashSuggestions('/s').map(command => command.name)).toEqual(['/skin'])
    expect(slashSuggestions('/plugin acender')).toEqual([])
    expect(slashSuggestions('/x')).toEqual([])
    expect(slashSuggestions('plugin')).toEqual([])
  })

  it('turns a request shortcut into an explicit sentence for the AI', () => {
    const skin = parseSlashCommand('/skin neon verde no relógio')!

    expect(skin.command.kind).toBe('prompt')
    expect(skin.command.prompt!(skin.text)).toBe('Mude o tema visual (skin) dos cartões do dispositivo: neon verde no relógio')
    expect(slashPreview(skin)).toContain('Vai pedir à IA')
    expect(parseSlashCommand('/widget clima de Recife')!.command.prompt!('clima de Recife'))
      .toBe('Adicione ao dispositivo um cartão que mostre: clima de Recife')
  })

  it('needs the text before sending a request, but not for local actions', () => {
    expect(slashPreview(parseSlashCommand('/skin')!)).toBeNull()
    expect(slashPreview(parseSlashCommand('/organizar   ')!)).toBeNull()
    expect(slashPreview(parseSlashCommand('/desfazer')!)).toContain('sem chamar a IA')
    expect(slashPreview(parseSlashCommand('/limpar')!)).toBe('Apaga esta conversa')
    expect(slashPreview(parseSlashCommand('/plugin')!)).toBe('Abre a tela de Plugins para criar um plugin')
  })

  it('an unknown command is just a message', () => {
    expect(parseSlashCommand('/tema escuro')).toBeNull()
    expect(parseSlashCommand('olá /skin')).toBeNull()
  })
})
