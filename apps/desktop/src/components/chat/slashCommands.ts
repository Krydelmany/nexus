/*
 * Comandos com "/" no chat. É a pessoa quem escolhe o comando: o chat continua sem
 * decidir nada por palavras-chave. Há dois tipos:
 * - locais, que o Desktop faz sozinho, sem chamar a IA (/plugin, /desfazer, /limpar);
 * - pedidos, que viram uma frase explícita para a IA do chat (/widget, /skin,
 *   /organizar). A frase aparece na conversa como foi enviada, sem nada escondido.
 * Criar um plugin continua exigindo o clique da pessoa na tela de Plugins.
 */

export type SlashKind = 'plugin' | 'prompt' | 'undo' | 'clear'

export interface SlashCommand {
  name: string
  usage: string
  description: string
  kind: SlashKind
  /** Precisa de texto depois do nome (o comando sozinho não faz nada). */
  needsText: boolean
  /** Para 'prompt': a frase que vai para a IA. */
  prompt?: (text: string) => string
}

export const SLASH_COMMANDS: SlashCommand[] = [
  {
    name: '/widget',
    usage: '/widget <o que mostrar>',
    description: 'Adicionar um cartão ao dispositivo',
    kind: 'prompt',
    needsText: true,
    prompt: text => `Adicione ao dispositivo um cartão que mostre: ${text}`,
  },
  {
    name: '/skin',
    usage: '/skin <estilo>',
    description: 'Mudar o visual dos cartões',
    kind: 'prompt',
    needsText: true,
    prompt: text => `Mude o tema visual (skin) dos cartões do dispositivo: ${text}`,
  },
  {
    name: '/organizar',
    usage: '/organizar <como>',
    description: 'Remover, trocar de lugar ou mudar as colunas',
    kind: 'prompt',
    needsText: true,
    prompt: text => `Organize o painel do dispositivo: ${text}`,
  },
  {
    name: '/plugin',
    usage: '/plugin <o que o LED deve fazer>',
    description: 'Criar um plugin do LED na tela de Plugins',
    kind: 'plugin',
    needsText: false,
  },
  {
    name: '/desfazer',
    usage: '/desfazer',
    description: 'Voltar a última mudança do painel, sem chamar a IA',
    kind: 'undo',
    needsText: false,
  },
  {
    name: '/limpar',
    usage: '/limpar',
    description: 'Apagar esta conversa',
    kind: 'clear',
    needsText: false,
  },
]

export interface ParsedSlash {
  command: SlashCommand
  text: string
}

/** O comando digitado e o texto depois dele; null quando não é um comando conhecido. */
export function parseSlashCommand(input: string): ParsedSlash | null {
  const match = /^(\/[a-zà-ú]+)(?:\s+([\s\S]*))?$/i.exec(input.trim())
  if (!match) return null
  const command = SLASH_COMMANDS.find(item => item.name === match[1].toLowerCase())
  return command ? { command, text: (match[2] ?? '').trim() } : null
}

/** O pedido depois de "/plugin" (pode ser vazio); null quando não é esse comando. */
export function parsePluginCommand(input: string): string | null {
  const parsed = parseSlashCommand(input)
  return parsed?.command.kind === 'plugin' ? parsed.text : null
}

/** Comandos que combinam com o que está sendo digitado, enquanto ainda é só "/palavra". */
export function slashSuggestions(input: string): SlashCommand[] {
  if (!input.startsWith('/') || /\s/.test(input)) return []
  const typed = input.toLowerCase()
  return SLASH_COMMANDS.filter(command => command.name.startsWith(typed))
}

/** O que vai acontecer ao apertar Enter; null quando falta o texto do comando. */
export function slashPreview(parsed: ParsedSlash): string | null {
  const { command, text } = parsed
  if (command.needsText && !text) return null
  switch (command.kind) {
    case 'prompt': return `Vai pedir à IA: “${command.prompt!(text)}”`
    case 'plugin': return text ? `Abre a tela de Plugins com o pedido: “${text}”` : 'Abre a tela de Plugins para criar um plugin'
    case 'undo': return 'Desfaz a última mudança do painel, sem chamar a IA'
    case 'clear': return 'Apaga esta conversa'
  }
}
