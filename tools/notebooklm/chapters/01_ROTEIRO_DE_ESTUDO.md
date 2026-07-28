# Nexus — Roteiro de estudo

## Em uma frase

Estude o Nexus do vocabulário básico até a defesa do TCC, sempre ligando uma pergunta a uma fonte, um caminho de código e um artefato observável.

## Conceitos básicos necessários

| Etapa | Primeira pergunta | Grupo de fontes | Caminho de código | Artefato observável |
|---|---|---|---|---|
| 1. Fundamentos | O que React, TypeScript, Python e async fazem aqui? | Capítulos 10–12 | `packages/shared-types/src/index.ts` | Tipos aceitos no build e eventos explicados |
| 2. Mapa do sistema | Quais processos e pastas formam o Nexus? | Capítulos 02, 20 | `services/nexus-core/main.py` | Backend, desktop e device identificados |
| 3. Chat até widget | Como uma frase vira alteração de layout? | Capítulos 20, 22, 23 | `services/nexus-core/chat_service.py` | Payload final de chat e layout resultante |
| 4. Backend e plugins | Como uma capacidade é registrada e executada? | Capítulos 23–25, 80–81 | `services/nexus-core/plugins/base.py` | Namespace, schema e resultado de plugin |
| 5. Desktop e device | Quem solicita, aprova, recebe e renderiza? | Capítulos 26–27, 82–83 | `apps/device/src/components/widgets/WidgetRenderer.tsx` | Widget visível e estado de conexão |
| 6. Segurança | O que pode executar uma ação real? | Capítulos 28–29 | `services/nexus-core/risk.py` | Nível de risco ou feedback de erro |
| 7. Testes e manutenção | Como detectar regressão e documento obsoleto? | Capítulos 03, 30, 84, 99 | `tools/notebooklm/build.py` | Testes e relatório de geração |
| 8. Tradução para o TCC | Qual evidência sustenta cada contribuição? | Capítulo 90 | `services/nexus-core/metrics.py` | Argumento da banca ligado a evidência |

## Por que isso existe

Ler o monorepo em ordem alfabética mistura conceitos, implementação e detalhes. A progressão cria uma base mínima e depois percorre um fluxo real de ponta a ponta.

## Onde aparece no Nexus

As etapas seguem as camadas efetivas: contratos compartilhados, inicialização do backend, orquestração, plugins, clientes React, segurança, qualidade e tradução acadêmica.

## Entrada → processamento → saída

Entrada: uma dúvida concreta. Processamento: escolher a etapa, consultar o grupo de fontes e seguir o caminho indicado. Saída: uma explicação que termina em algo observável, não apenas em terminologia.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Uso no estudo |
|---|---|---|
| `packages/shared-types/src/index.ts` | `Widget` | Começar pelos contratos. |
| `services/nexus-core/main.py` | `socket_app` | Localizar a composição do backend. |
| `tools/notebooklm/build.py` | `run_build` | Entender como o pacote é atualizado. |

## Chamado por / chama

O roteiro começa nos capítulos de fundamentos, chama os mapas e capítulos técnicos, usa os dossiês para aprofundar o código e termina no capítulo do TCC.

## Estado e efeitos colaterais

O progresso de estudo não altera o Nexus. Executar comandos sugeridos por outros capítulos pode iniciar serviços, gravar estado local ou chamar integrações; confira a fronteira de segurança antes.

## Erros e caminhos alternativos

Se uma etapa exigir conceitos ainda desconhecidos, volte uma etapa. Se a dúvida atravessar várias camadas, trace primeiro uma única entrada até uma única saída e só depois abra ramificações.

## Fronteiras de confiança

Exemplos explicam intenção; código mostra implementação; testes mostram cenários exercitados; apenas observação de runtime comprova integrações externas e hardware.

## Como modificar com segurança

Ao mudar o projeto, identifique qual etapa do roteiro foi afetada, atualize a fonte técnica e preserve o vínculo pergunta → código → artefato.

## Como provar que funciona

Após cada etapa, responda a primeira pergunta sem extrapolar e localize no repositório o caminho indicado. Na etapa 7, confira os resultados de build, lint e testes registrados para o mesmo snapshot.

## Limitações e partes não verificadas

O roteiro orienta a ordem, mas não substitui evidência de execução. Recursos dependentes de Gemini, Windows, rede ou Raspberry Pi permanecem **NÃO VERIFICADO EM RUNTIME** até um teste real documentado.

## Perguntas de revisão

1. Qual etapa deve ser concluída antes de estudar Function Calling?
2. Em qual etapa se compara desktop e device?
3. Qual artefato observável ajuda a estudar plugins?
4. Como transformar uma afirmação do TCC em evidência verificável?
