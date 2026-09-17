# Próximas etapas: do catálogo ao plugin de temperatura no Raspberry Pi

Plano de 2026-09-14, baseado na revisão `e0f20c5` e em consulta ao GitHub.
Este documento planeja trabalho futuro; não autoriza automaticamente publicação,
merge ou execução de experimentos. Complementa os critérios técnicos do
[plano C5](c5-execution-plan-2026-09-14.md) e respeita o
[escopo do TCC](../TCC_NORTH_STAR.md).

Atualização posterior: a primeira fatia, aprovação e retirada online, foi
implementada localmente na branch `feat/lifecycle-online-approval`. Consulte
[comportamento e verificação](c5-online-decisions.md). Os itens de base abaixo
descrevem o checkpoint anterior à implementação; as etapas seguintes continuam
pendentes e o passo 5 ainda não está concluído.

Atualização de 2026-09-15: a etapa 2 também foi implementada localmente, com
recibos `running`, conclusão atômica, concorrência e recuperação. Veja
[avaliações longas e compatibilidade do schema 6](c5-long-assessments.md).
O próximo bloco é a persistência dos limites antes do scheduler.

## Objetivo

Concluir primeiro o lifecycle seguro do `thermal-guardian` e sua execução física.
Depois, permitir que o usuário solicite uma nova versão pelo chat, revise as
mudanças e decida quando aprovar e selecionar essa versão pelo Desktop.

O caminho acadêmico tem um aceite adicional: comparar as condições B1/B2 com
pacotes e protocolo congelados, coletar resultados e analisar os limites. Uma
demonstração funcionando não encerra o estudo nem a monografia.

## Base verificada e correções de entendimento

- `feat/desktop-plugin-catalog`, commit `e0f20c5`, publicada e sem alterações locais
  antes deste planejamento. Não há PR dessa branch na consulta realizada.
- PR #39 aberto, sem conflitos, head `0140993`; Assurance aprovada com 615 testes
  e dois skips. A C5 ainda não foi integrada na main.
- Catálogo HTTP/Desktop implementado, com avaliações referenciadas e seleção
  persistida. Consulta não inicia nem confirma execução.
- Ownership residente, journal, recibos duráveis, stage/assess/review online e
  activate/deactivate/rollback online já existem.
- Approve/retire online ainda não são funcionais; sua presença no contrato não
  implica suporte no executor. Scheduler e integração ao lifespan estão pendentes.
- O catálogo mostra pacotes do novo lifecycle. Timer, Pomodoro e outros plugins
  legados não entram automaticamente nesse inventário. Migrá-los não é requisito
  deste plano.
- O DHT22/LED real depende de adapters do host. O candidato usa capacidades
  autorizadas pelo broker; não recebe acesso arbitrário a GPIO.
- A CLI registra, avalia e administra um pacote já preparado. A geração desse
  pacote pela IA ainda precisa de integração própria.

O início do plano C5 anterior e o parágrafo de estado histórico do North Star
estão desatualizados quanto à publicação de review online e à entrega do catálogo.
Os cortes de escopo e a sequência experimental continuam válidos.

## Ordem de entrega

Cada etapa deve resultar em uma unidade pequena de implementação/revisão, com
testes e evidência associados à revisão correspondente.

| Etapa | Entrega | Dependências | Critério para avançar |
|---|---|---|---|
| 0 | Integrar as entregas publicadas | C5 e catálogo revisáveis | PR #39 integrado, PR do catálogo revisado contra a base atual e CI da revisão final aprovada |
| 1 | Aprovação e retirada online | Base C5 | Decisão humana exata, repetição segura e recibo recuperável |
| 2 | Avaliações longas e concorrência | Contratos administrativos definidos | Avaliar sem bloquear operações de segurança e recuperar interrupções explicitamente |
| 3 | Scheduler e limites persistentes | Etapas 1–2 | Ciclos sem sobreposição e limites não renovados pelo reinício |
| 4 | Startup, shutdown e ensaio C5 completo | Etapa 3 | Um owner por raiz; reinício, falha e encerramento seguros, com evidência integrada |
| 5 | DHT22 e LED no Raspberry Pi | C5 validada com fakes | Contratos preservados, falhas exercitadas e medições físicas documentadas |
| 6 | Candidato LLM e experimento do TCC | Etapa 5; protocolo experimental | Candidatos congelados, pares rastreáveis e coleta/análise reproduzíveis |
| 7 | Administração no Desktop e geração pelo chat | Core estável; geração compatível com o contrato | Pedido → nova versão → revisão → aprovação → seleção → atualização/retorno demonstrados |

A preparação de componentes e conexões do Pi pode ocorrer desde já. O desenho
das telas pode avançar após a etapa 1. A etapa 7 é evolução de produto/apresentação;
não deve atrasar os gates acadêmicos das etapas 5–6.

### 0. Integração

Revisar e integrar #39. Abrir o PR do catálogo, conferir a base resultante e evitar
reaplicar mudanças C5 já incorporadas. Se necessário abrir antes, usar a branch C5
como base para manter o diff focado e retargetear após a integração. Preservar o
histórico publicado. Executar CI na revisão final e revisar regressões de conversa
e branding se houver novos conflitos. Esta etapa é planejada, não executada aqui.

### 1. Approve e retire online — próxima implementação

- Acrescentar as opções CLI e encaminhar pelo owner com UUID do pedido e revisão
  esperada; duplicatas exatas recuperam o mesmo resultado.
- Aprovação usa o digest da revisão inspecionada, revalida artefato/evidência/perfil
  e vincula a identidade do operador ao UID autenticado. Um rótulo textual não
  autentica o aprovador. Alterações de persistência exigem compatibilidade explícita.
- Gravar decisão, journal e resultado do recibo atomicamente para operações curtas.
- Retirada preserva histórico e recusa pacote em uso; aprovação não ativa nada.

Aceite: testes de digest/revisão obsoletos, duplicata, disputa, crash antes/depois
do commit, evidência inválida e tentativa de retirar versão em uso. A IA não tem
ferramenta para conceder aprovação ou ampliar capacidades.

Arquivos iniciais: `package_lifecycle/execution.py`, `commands.py`, `control.py`,
`gate.py`, `authorization.py` e `scripts/manage_package_lifecycle.py`; reaproveitar
os testes administrativos/online existentes antes de introduzir abstrações.

### 2. Avaliações longas

Separar preparação/conclusão serializadas da execução do avaliador. Começar com
uma avaliação em voo por raiz. Definir estado durável de progresso e recuperação:
hoje `running` tem vínculos específicos com deployment e não pode ser reutilizado
sem revisar os invariantes. Evitar transações longas; revalidar identidades ao
concluir. Cliente desconectado não duplica nem cancela implicitamente trabalho.

Aceite: consulta e parada de segurança disponíveis durante a avaliação; mudanças
concorrentes invalidam resultados antigos; shutdown confirma término dos filhos
antes de liberar ownership. Testar saturação, storage indisponível e reinício.

### 3. Execução periódica

Definir quais limites são por ciclo, sessão ou autorização antes de implementar
o loop. Persistir o consumo que precise sobreviver ao processo, sem renovar grants
ou orçamentos implicitamente. Respeitar intervalo do spec, relógio monotônico,
quarentena, desativação e recuperação. Ticks atrasados não geram rajadas; comandos
e ciclos precisam de uma regra explícita de atendimento. Não chamar LLM por ciclo.

Aceite: relógio controlado, ciclo lento, orçamento esgotado, restart, provider
indisponível e ativação/desativação concorrente, sem atuação a partir de seleção antiga.

### 4. Ciclo de vida do aplicativo e fechamento C5

Integrar ao `runtime.create_lifespan` com habilitação explícita e fakes opt-in.
Startup recupera antes de agendar; outro worker ou `serve` não pode obter um segundo
owner. Shutdown interrompe admissões, resolve avaliações/ciclos, confirma safe
state e drena telemetria. Migração estrutural permanece uma operação explícita.

Executar o fluxo humano completo com fakes: stage → assess → review → approve →
activate → ciclos → falha/quarentena → rollback válido ou desativação → restart.
Exercitar também versão anterior inválida e falha de armazenamento. Validar o
fluxo pareado experimental separadamente, mantendo B1 restrito ao harness.

Aceite: regressões C3–C5, checks de schemas, exportação repetível, correlação entre
pedidos/journal/sessões e CI da revisão final. Só então declarar C5 encerrada.

### 5. Sensor e atuador físicos

Confirmar disponibilidade do Pi, DHT22, LED e montagem; registrar modelo, OS,
componentes e ligações antes dos ensaios. Implementar os adapters no host sob os
contratos já usados pelos fakes. Verificar nominal, leitura inválida/stale, timeout,
sensor desconectado, queda de processo e LED desligado como estado seguro.

Definir como temperatura/umidade chegam a um widget existente: payload mínimo e
validado com unidade, instante e validade da leitura. Não encaminhar dados arbitrários
do candidato à interface. A leitura deve indicar quando ficou antiga; o catálogo
continua mostrando seleção persistida, não liveness.

Aceite: demonstração e medições no Pi, com comando, confirmação do adapter e
observação física distinguidos. Sem observação independente, não afirmar medição
direta do efeito físico. Nenhum ACK fake substitui esta etapa.

### 6. Fechamento experimental

Seguir #19-B → #27 → #28 e o pré-registro. Definir prompt, parâmetros e orçamento
de reparos antes de gerar o candidato LLM. Congelar artefatos por hash; usar o mesmo
pacote em cada par B1/B2. Mudanças no candidato invalidam evidências anteriores.
Concluir piloto e emenda quantitativa antes do holdout; preservar rejeições e falhas.

Aceite: dados rastreáveis, cobertura e pareamento auditados, análise de false
accepts/blocks, recuperação e overhead, limitações e material reprodutível para a
monografia. A redação pode avançar em paralelo; prazo de coleta depende do piloto.

### 7. Fluxo pelo Desktop e pela IA

Primeiro implementar revisão humana e ações administrativas no Desktop sobre os
comandos estáveis do owner. Antes de expor escrita via HTTP, definir autenticação,
autorização e identidade auditável: o token compartilhado atual não identifica um
operador individual. Reavaliar a ameaça de requisições originadas de outras páginas.
Manter digest/revisão, idempotência, acompanhamento de recibos e tratamento de falhas.

Depois conectar a geração de um candidato versionado, inicialmente apenas para
o caso `thermal-guardian` e suas capacidades conhecidas. A IA explica o que pode
ser feito, prepara código/spec e solicita avaliação; um humano revisa e aprova.
Pedidos que dependem de hardware/capacidades ausentes devem explicar a limitação.

Exemplo futuro: “Crie um monitor do DHT22 que sinalize acima de 30 °C”. O sistema
deve apresentar comportamento, capacidades e estado seguro antes da aprovação.
Para “Adicione um alerta de umidade”, distinguir configuração já suportada de
mudança de código/spec. Configuração só usa um caminho validado explicitamente;
mudança de artefato cria nova versão e repete avaliação/revisão/aprovação.

A versão atual permanece selecionada durante a preparação da candidata quando
for elegível para continuar. A troca ocorre apenas após decisão explícita;
rollback só reutiliza versão anterior ainda válida, senão desativa com estado
seguro. Durante coleta, nenhuma edição pelo chat altera os candidatos congelados.

Aceite: demonstrar versão 1.0.0 selecionada, preparação da 1.1.0, rejeição de uma
candidata inválida, aprovação humana, troca de versão e recuperação. Publicar
distintamente o estado da versão, o deployment e eventual observação do executor.

## Prioridades, riscos e prazo

A próxima unidade é a etapa 1; não começar pela geração no chat. O maior risco
imediato é a combinação de concorrência, recuperação e consumo persistente. O
segundo é a disponibilidade e estabilidade do hardware. Administração web exige
desenho de autorização, não apenas adicionar botões.

A estimativa anterior de 2–3 semanas foi preliminar: não deve ser tratada como
prazo confirmado para produto completo, coleta experimental e monografia. Reestimar
após a etapa 2, confirmar hardware antes de calendarizar a etapa 5 e dimensionar
a coleta após o piloto. Para planejar entregas, priorizar estes marcos verificáveis:

1. Lifecycle autônomo e recuperável com fakes (etapas 0–4).
2. Demonstração física do pacote humano (etapa 5).
3. Experimento reproduzível e resultados para o TCC (etapa 6).
4. Criação e atualização assistidas pela interface (etapa 7).

## Verificação deste planejamento

Conferidos o checkout, os caminhos CLI/executor, o lifespan atual, os limites do
broker e o estado dos PRs. Apenas documentação foi alterada. Não executar testes
de runtime nem chamadas LLM para validar este planejamento; conferir o diff e os
links locais. Nenhuma issue, PR ou branch remota é alterada nesta etapa.
