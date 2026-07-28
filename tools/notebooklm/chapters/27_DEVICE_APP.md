# 27 — Aplicativo do Device

## Em uma frase

O device React renderiza o layout recebido numa tela lógica fixa de 800×480, despacha widgets nativos/HTML e devolve ações de toque ao Socket.IO.

## Conceitos básicos necessários

O layout usa `gridColumn`/`gridRow`; Socket.IO entrega eventos; um iframe com `srcDoc` isola documento HTML em origem opaca; `requestAnimationFrame` atualiza animação sem re-render React por frame.

## Por que isso existe

O Raspberry Pi precisa de uma superfície estável e tocável mesmo que a orquestração LLM e o backend estejam em outra máquina.

## Onde aparece no Nexus

`apps/device/src/App.tsx` monta o estágio; `useDeviceController` conecta ao servidor; `DeviceScreen` cria a grade; `WidgetRenderer` escolhe widgets como timer, clima, controle, mídia e HTML.

## Entrada → processamento → saída

Na conexão, o controller emite `register { type: 'device' }`. `config_update` substitui layout e tema; `widget_pending` mostra skeleton até `config_update` ou `widget_pending_clear`; `action_feedback` cria feedback. Um toque envia o `ActionPayload` sem `source` em `button_press`; `socket_handlers.button_press` defaulta `source='touch'`, executa o plugin e pode publicar nova configuração.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Responsabilidade |
| --- | --- | --- |
| `apps/device/src/App.tsx` | `App` | estágio 800×480 e relay de mensagens |
| `apps/device/src/hooks/useDeviceController.ts` | `useDeviceController` | socket, layout, pendência e dispatch |
| `apps/device/src/components/layout/DeviceScreen.tsx` | `DeviceScreen` | grade e placeholders pendentes |
| `apps/device/src/components/widgets/WidgetRenderer.tsx` | `WidgetRenderer` | dispatch por `widget.type` |
| `apps/device/src/components/widgets/HtmlWidget.tsx` | `HtmlWidget` | iframe HTML e mensagens de configuração |
| `apps/device/src/components/widgets/ProgressBar.tsx` | `ProgressBar` | barra imperativa de mídia |

## Chamado por / chama

`App` consome `useDeviceController` e passa dados a `DeviceScreen`; a grade chama `WidgetRenderer`; cards nativos chamam `onAction`, que volta ao controller. `HtmlWidget` usa `postMessage` para enviar `nexus_config` ao iframe e recebe eventos conforme o contrato local.

## Estado e efeitos colaterais

Layout, conexão, namespace pendente e feedback de ação vivem no controller. O stage é 800×480 como coordenada de projeto, depois escalável pela apresentação. `MediaPlayerWidget` interpola posição com âncora de servidor e relógio local; `ProgressBar` expõe `setProgress` por `ref`, mutando DOM via rAF sem `setState` por frame.

## Erros e caminhos alternativos

O timer de segurança limpa um pending se não chegar update/clear. Um comando pode receber feedback `error`; widget desconhecido não deve ganhar comportamento arbitrário. Sem socket, o device não confirma a ação nem inventa sucesso.

## Fronteiras de confiança

`config_update`, HTML e mensagens de iframe cruzam fronteiras. HTML não recebe acesso direto ao React: `HtmlWidget` o coloca em iframe com `sandbox="allow-scripts"`. Isso reduz capacidades, mas não torna conteúdo não confiável seguro por si só.

## Como modificar com segurança

Adicione tipo em `WidgetRenderer` e contrato compartilhado juntos. Preserve os nomes/payloads dos eventos. Não troque a barra imperativa por estado por frame; teste pause→play para confirmar que a âncora não inclui tempo parado.

## Como provar que funciona

Conecte com backend, observe `config_update`, pressione ação global e confirme `action_feedback`; crie widget para observar skeleton. Rode `npx vitest run` em `apps/device`. **IMPLEMENTADO**: controller, grade, renderer, iframe e `ProgressBar` estão no código. **NÃO VERIFICADO EM RUNTIME**: não houve sessão Pi/touch/Socket real nesta tarefa.

## Limitações e partes não verificadas

A tela lógica não prova calibração física, performance do Pi ou entrega de eventos em rede. HTML pode degradar visualmente embora o iframe carregue.

## Perguntas de revisão

1. Qual evento remove o skeleton sem uma configuração nova?
2. Por que a mídia usa uma barra imperativa?
3. Onde um novo `WidgetType` precisa ser registrado?
