# Fundamentos de React e TypeScript no Nexus

## Em uma frase

React mantém e renderiza a interface enquanto ela executa no navegador; TypeScript verifica, antes da execução, se componentes e mensagens usam formas de dados compatíveis.

## Conceitos básicos necessários

- **Componente:** função que recebe dados e retorna interface. `App`, `DeviceScreen` e `WidgetRenderer` compõem a tela do device em `apps/device/src/App.tsx`, `apps/device/src/components/layout/DeviceScreen.tsx` e `apps/device/src/components/widgets/WidgetRenderer.tsx`.
- **Props:** entradas fornecidas pelo componente pai. `DeviceScreenProps` descreve layout, conexão e callbacks; mudar uma prop pode provocar nova renderização.
- **Estado:** memória que afeta a tela. `useState` guarda layout, conexão, feedback e modais.
- **Hook:** função React que reutiliza estado e efeitos. `useDeviceController` e `useDesktopController` concentram coordenação sem serem componentes visuais.
- **Effect:** `useEffect` sincroniza React com recursos externos, como listeners e sockets, e devolve limpeza quando necessário.
- **Ref:** `useRef` conserva uma referência entre renderizações sem exigir nova renderização; o device guarda o socket e timers. No desktop, `useSocketConnection` guarda callbacks atuais em refs para os listeners chamarem a versão mais recente sem recriar a conexão.
- **Union type:** restringe um valor a alternativas conhecidas. `Widget` é a união dos widgets e `WidgetType` lista seus discriminadores.
- **Interface:** contrato de campos. `DeviceLayout`, `ActionPayload` e cada interface de widget documentam formatos compartilhados.
- **Tipagem estrita:** erros de tipo são rejeitados pelo compilador; ainda é necessária validação para dados recebidos da rede.

React e TypeScript atuam em momentos diferentes. React executa no runtime: conecta handlers, atualiza estado e produz DOM. TypeScript atua no build/checagem: ajuda a impedir que um componente seja chamado com props incompatíveis, mas seus tipos não validam automaticamente um JSON recebido em runtime.

## Por que isso existe

O Nexus recebe layouts mutáveis e precisa escolher um componente nativo para cada widget. A união discriminada permite que `WidgetRenderer` estreite o tipo por `widget.type`; React transforma o layout atual em uma grade interativa. [Evidência: `packages/shared-types/src/index.ts:Widget`; `apps/device/src/components/widgets/WidgetRenderer.tsx:WidgetRenderer`.]

## Onde aparece no Nexus

`apps/device/src/App.tsx:App` obtém estado do controller e passa props para a tela. `apps/device/src/components/layout/DeviceScreen.tsx:DeviceScreen` percorre `layout.widgets`. `apps/device/src/components/widgets/WidgetRenderer.tsx:WidgetRenderer` usa um `switch` para selecionar o widget. No desktop, `apps/desktop/src/hooks/useDesktopController.ts:useDesktopController` reúne socket, chat, perfil e ações rápidas.

## Entrada → processamento → saída

1. `apps/device/src/hooks/useDeviceController.ts:useDeviceController` recebe `config_update` e chama `setLayout`.
2. React agenda nova renderização de `App` e `DeviceScreen`.
3. `DeviceScreen` transforma cada item em uma chamada a `WidgetRenderer`.
4. `WidgetRenderer` calcula o span e seleciona o componente pelo discriminador `type`.
5. A saída é a grade visível; uma ação de toque retorna pelo callback `onAction` e pode emitir `button_press`.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Tipo | Status |
|---|---|---|---|
| `apps/device/src/App.tsx` | `App` | code | PASS |
| `apps/device/src/components/layout/DeviceScreen.tsx` | `DeviceScreen` | code | PASS |
| `apps/device/src/components/widgets/WidgetRenderer.tsx` | `WidgetRenderer` | code | PASS |
| `apps/device/src/hooks/useDeviceController.ts` | `useDeviceController` | code | PASS |
| `apps/desktop/src/hooks/useDesktopController.ts` | `useDesktopController` | code | PASS |
| `packages/shared-types/src/index.ts` | `Widget` | code | PASS |
| `packages/shared-types/src/index.ts` | `DeviceLayout` | code | PASS |

## Chamado por / chama

`App` chama `useDeviceController` e `DeviceScreen`; `DeviceScreen` chama `WidgetRenderer`; o renderer chama um componente específico. `useDesktopController` chama hooks de socket, chat e perfil e devolve estado e ações para a UI desktop.

## Estado e efeitos colaterais

`useState` torna mudanças visíveis. `useEffect` abre e fecha a conexão Socket.IO e registra listeners. No device, `useRef` conserva o socket e timers; no desktop, conserva os callbacks recebidos por `useSocketConnection`, permitindo que listeners estáveis chamem as versões atuais. Fetches, emissões de eventos, timers e listeners são efeitos colaterais; as funções de limpeza evitam conexões e timers órfãos. [Evidência: `apps/device/src/hooks/useDeviceController.ts:useDeviceController`; `apps/desktop/src/hooks/useSocketConnection.ts:useSocketConnection`.]

## Erros e caminhos alternativos

Sem layout, `DeviceScreen` mostra estado vazio; durante uma criação lenta, mostra skeleton; desconectado, mostra status offline. Um tipo desconhecido cai no bloco padrão do renderer. `handleAction` só emite se o socket estiver conectado. Tipos corretos no build não impedem payload malformado vindo da rede.

## Fronteiras de confiança

Props internas tipadas são uma fronteira de desenvolvimento. Socket.IO, HTTP, mensagens de iframe e objetos persistidos são entradas de runtime e precisam de validação defensiva. O `sandbox` do iframe em `apps/device/src/App.tsx:App` é uma restrição de runtime, não uma função do TypeScript.

## Como modificar com segurança

Ao adicionar um widget, atualize primeiro a união e a interface em `packages/shared-types/src/index.ts`, depois o caso correspondente em `WidgetRenderer` e o componente. Preserve tipos específicos nas props; não substitua `Widget` por um tipo genérico. Em effects, mantenha dependências e limpeza coerentes.

## Como provar que funciona

Execute a checagem TypeScript e o build dos workspaces para provar compatibilidade estática. Execute testes do device para os caminhos cobertos e observe, com backend e cliente ativos, `config_update` alterando a grade e `button_press` chegando ao servidor. O código citado está **IMPLEMENTADO**; a integração navegador–backend–Pi é **NÃO VERIFICADO EM RUNTIME** neste capítulo.

## Limitações e partes não verificadas

TypeScript não existe como validador automático depois da compilação. O capítulo não comprova comportamento em touchscreen, Raspberry Pi, rede real, reconexão prolongada nem integração com iframe; esses pontos permanecem **NÃO VERIFICADO EM RUNTIME** até evidência de execução.

## Perguntas de revisão

1. Qual é a diferença entre estado e ref?
2. Por que `useEffect` devolve uma função de limpeza?
3. Como `WidgetRenderer` usa uma union discriminada?
4. O que TypeScript consegue provar e o que exige validação em runtime?
