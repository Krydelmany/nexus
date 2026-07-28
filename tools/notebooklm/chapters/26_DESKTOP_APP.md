# 26 — Aplicativo Desktop

## Em uma frase

O desktop é a superfície de controle React: mantém a conversa, mostra o layout recebido e pede a persistência/aprovação; ele não é a fonte de verdade do layout no backend.

## Conceitos básicos necessários

React separa composição visual e hooks de estado; Socket.IO mantém eventos de configuração; SSE entrega progresso do chat; `Widget` vem de `packages/shared-types`.

## Por que isso existe

Separar chat, conexão e perfis reduz acoplamento: a interface pode mostrar uma alteração pendente sem aplicar uma operação de risco antes da decisão humana.

## Onde aparece no Nexus

`apps/desktop/src/App.tsx` compõe `DesktopNavbar`, `Sidebar`, `ChatPanel`, `RightPanel`, `MetricsPanel` e `SkinsGallery`. Componentes grandes como `ChatPanel` e `RightPanel` são apresentacionais/orquestram interação local; não são donos do estado persistido do backend.

## Entrada → processamento → saída

O usuário envia texto a `useChatService`; ele chama `/api/chat/stream`, consome `thinking`, `text`, `tool_call`, `complete` e atualiza o histórico. O `complete` pode produzir widget/layout ou `pendingActions`; aprovação chama a rota de configuração. Em paralelo, `useSocketConnection` recebe `config_update` e repassa o layout a `useDesktopController`.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Responsabilidade |
| --- | --- | --- |
| `apps/desktop/src/App.tsx` | `App` | composição de painéis e modais |
| `apps/desktop/src/hooks/useDesktopController.ts` | `useDesktopController` | controlador fino que une hooks |
| `apps/desktop/src/hooks/useChatService.ts` | `useChatService` | SSE, histórico, pendências e envio |
| `apps/desktop/src/hooks/useSocketConnection.ts` | `useSocketConnection` | ciclo Socket.IO e `config_update` |
| `apps/desktop/src/hooks/useUserProfile.ts` | `useUserProfile` | CRUD e evento de perfil |
| `apps/desktop/src/components/skins/SkinsGallery.tsx` | `SkinsGallery` | consulta, preview e aplicação de skins |

## Chamado por / chama

`App` chama `useDesktopController`; este chama `useUserProfile`, `useSocketConnection` e `useChatService`. O socket emite `register { type: 'desktop' }`; o chat chama HTTP/SSE; `RightPanel` invoca aprovar/rejeitar e o backend volta a emitir `config_update`.

## Estado e efeitos colaterais

O controlador guarda `deviceWidgets`; o chat guarda mensagens, campo, geração e `pendingActions`; o hook de perfil busca e altera `/api/user_profile`. A restauração elimina turnos órfãos antes de reenviar: uma mensagem de usuário sem resposta/modelo não deve reaparecer como conversa válida. Salvar/aplicar skins e consultar métricas são requisições HTTP; o layout efetivo volta pelo socket.

## Erros e caminhos alternativos

Falha de SSE encerra geração com mensagem de erro; envio é bloqueado sem conexão, texto ou com pendência. Duplicatas imediatas de resposta de modelo são evitadas no histórico. Preview de skin/configuração pode falhar sem que isso prove execução no device.

## Fronteiras de confiança

Texto, HTML de preview e resposta LLM são não confiáveis. O desktop exibe uma proposta; a decisão de risco e a persistência são do backend. `VITE_NEXUS_TOKEN`, quando configurado, é somente o token entregue ao cliente e não substitui autorização no servidor.

## Como modificar com segurança

Mantenha `useDesktopController` fino: acrescente estado especializado no hook responsável. Preserve o protocolo SSE e não faça o preview atualizar layout local como se fosse confirmação. Ao alterar restauração, cubra a sequência usuário sem modelo, pendência e reconexão.

## Como provar que funciona

Inspecione Network: `/api/chat/stream` deve terminar em `complete`; aceite uma alteração e confirme `/api/update_config` seguido de `config_update`. Exercite trocar perfil, abrir `MetricsPanel` e aplicar/remover uma skin. **IMPLEMENTADO**: os hooks e componentes citados existem no snapshot. **NÃO VERIFICADO EM RUNTIME**: esta documentação não executou Gemini, Socket.IO ou navegador.

## Limitações e partes não verificadas

O desktop não garante que um evento remoto chegou nem que o device renderizou o HTML. Métricas e previews dependem do backend acessível; a aparência responsiva precisa de verificação visual separada.

## Perguntas de revisão

1. Qual hook pode alterar `pendingActions`?
2. Por que `config_update` é preferível a assumir sucesso apenas pela resposta HTTP?
3. O que deve ser removido na restauração de uma sessão incompleta?

