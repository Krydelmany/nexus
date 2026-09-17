# Plano de continuação de C5 e das issues dependentes

Data: 2026-09-14. Planejamento baseado no checkout e em consultas ao GitHub nesta
data; não representa implementação, publicação ou encerramento de issues.

> **Status em 2026-09-17:** plano executado — C5 entrou na `main` pelos PRs #39–#42
> (merge `494dec9`), com CI `assurance` verde. O texto abaixo permanece como registro do
> ponto de partida de 2026-09-14; onde disser "aberto" ou "pendente" sobre C5, vale o
> estado atual. Próximo bloco funcional: #19-B (hardware).

## Ponto de partida verificado

- Worktree: `.worktrees/lifecycle-c5`, branch `feat/lifecycle-c5-integration`,
  HEAD `39babbc2a9abb2d76fbea3e845bd7f6737b5ceee`.
- Main local: `206c0f1`. Há alterações não commitadas de lifecycle/administração
  e de conversa/prompts; preservar ambas e revisar suas dependências antes de publicar.
- [PR #39](https://github.com/Krydelmany/nexus/pull/39): aberto, HEAD remoto
  `ca889240ff9582316609b78641ee088e93891a87`. A check Assurance desse SHA passou.
  Esse resultado não certifica o HEAD local nem o diff posterior.
- O histórico local já contém catálogo, journal/exportação, ownership residente,
  socket e execução durável A2.2. A3 e a primeira fatia da Entrega B são alterações
  locais: comandos de versão online, consulta de recibos, `stage` e `assess` online.
- No ponto de partida, `review`, `approve` e `retire` não tinham fluxo online completo.
  A execução posterior implementou `review` (seção 1.1); approve/retire seguem pendentes.
  O contrato administrativo já aceita approve/retire, mas o executor retorna
  `command-not-supported`: presença no modelo não é suporte funcional.
- #33, #34 e #35 estão fechadas no GitHub. #24, #25, #19, #27 e #28 estão abertas.
  O topo e o último comentário de #25 não descrevem todo o trabalho local posterior.

As contagens de testes registradas em [administração local](c5-local-admin-next.md)
são execuções anteriores, com seleções sobrepostas. Não somá-las como uma suíte
única nem apresentá-las como CI do diff atual.

Nomenclatura: usar **Entrega B — preparação/administração** para esta etapa de
engenharia. Reservar **B1/B2** para as condições experimentais do pré-registro.

## Ordem de execução

| Ordem | Entrega | Dependência e critério para avançar |
|---|---|---|
| 0 | Consolidar o checkpoint local e o plano de integração | Diffs e SHAs identificados, alterações preservadas, evidência ligada à revisão testada |
| 1 | Completar administração humana online da #25 | Revisão exata, aprovação e retirada pelo owner, com repetição e falhas auditáveis |
| 2 | Scheduler e budgets da #25/#24 | Nenhum overlap/burst e nenhum orçamento renovado implicitamente no reinício |
| 3 | Integrar ao lifespan do aplicativo | Um owner por raiz, startup recuperável e shutdown seguro |
| 4 | Fechar C5 com ensaios integrados fake e pareados | Fluxo humano completo, pares rastreáveis, regressão e CI do SHA final |
| 5 | #19-B e validação física da #24 | Mesmos contratos no Pi, observação física e overhead registrados |
| 6 | #27: produzir e congelar candidato LLM | Procedimento/reparos definidos antes da geração, pacote humano validado |
| 7 | #28: piloto, congelamento e coleta principal | Emenda quantitativa anterior ao holdout; matriz e resultados completos |

## 0. Consolidar antes de ampliar

1. Comparar main, HEAD local, PR #39 e checkpoint de ownership; decidir a sequência
   de integração pela ancestralidade e pelo diff, sem reaplicar mudanças já presentes.
2. Inventariar as alterações locais A3/Entrega B e as alterações de conversa.
   Preparar unidades revisáveis preservando as mudanças nos mesmos arquivos.
3. Revisar a regressão atual de lifecycle/controle e os três exportadores de schema.
   Registrar comando, Python/OS, SHA e diff, JUnit e motivos de skips.
4. Preparar publicação e atualização do tracker para o checkpoint concreto.
   Commit/push/merge continuam ações separadas, sujeitas à autorização do usuário.
   Exigir CI da revisão publicada antes de declarar integração concluída.

Aceite: não restam ambiguidades entre implementado localmente, testado, publicado e
integrado. Uma CI antiga não fecha esse gate. Esta etapa permite desenvolvimento
local posterior; é obrigatória antes de consolidar C5 e iniciar coleta.

## 1. Completar a Entrega B

### 1.1 Revisão humana online — implementada localmente

Atualização local posterior ao planejamento: caminho CLI/owner implementado e
testado. Contrato, medição do frame e limitações em
[administração local](c5-local-admin-next.md#revisão-online--implementação-local-de-2026-09-14).
Os critérios abaixo permanecem como referência de revisão. Não há publicação/CI
desse diff; o transporte recusa material acima de 32 KiB sem truncar.

- Criar `review --online` pela CLI/socket do owner, com pacote, versão e revisão
  esperada explícitos, identidade de instância e UID autenticado pelo socket.
- Reutilizar `PackageLifecycleGate.review` e o lease vigente, evitando readquirir
  o lock. Não expor despacho arbitrário nem ferramentas de aprovação ao LLM.
- Retornar os dados necessários à decisão humana: identidade/hashes do artefato,
  código revisável, spec, capabilities, binding, limites, safe state, evidência e
  digest canônico da revisão. Excluir campos internos sem utilidade à revisão.
- Definir contrato próprio e limite de tamanho da resposta. Medir a revisão real
  e testar o limite; não truncar dados que participam da decisão ou simplesmente
  remover o limite de 32 KiB. Se necessário, projetar leitura limitada por partes,
  vinculada à mesma revisão, antes de implementar.
- Distinguir observação pura do catálogo da revisão existente: `gate.review`
  verifica integridade e pode quarentenar. Preservar e documentar esses efeitos;
  não anunciar a operação como leitura sem efeitos.

Arquivos principais: `package_lifecycle/control.py`, `gate.py`, `execution.py`,
`scripts/manage_package_lifecycle.py` e testes de controle/gate/CLI online.

Aceite: revisão correta e completa via socket real; versão/revisão/instância
divergentes, resposta inconsistente, tamanho excedido e artefato adulterado tratados
explicitamente; catálogo continua observacional; nenhuma concessão de grant.

### 1.2 Aprovação e retirada online

- Encaminhar `approve --online` e `retire --online` pelo mecanismo de pedidos
  duráveis existente, com UUID reutilizável e revisão esperada obrigatórios.
- Aprovação exige digest da revisão que o humano inspecionou. Revalidar bytes,
  evidência, perfil e revisão dentro do ponto serializado de concessão.
- Vincular a identidade do aprovador ao UID autenticado. O texto `reviewer`
  fornecido pela CLI pode ser um rótulo auditável, mas não autentica o operador.
  Definir representação persistida e compatibilidade com registros antigos.
- Para operações curtas, gravar alteração, journal e resultado do recibo na mesma
  transação. Não abrir transação SQLite durante espera de subprocesso/adapter.
- Retirada preserva artefato e histórico, respeita as restrições de pacote em uso
  e não desativa implicitamente um deployment. Duplicata exata recupera o recibo;
  novo pedido obsoleto é recusado conforme sua precondição.
- Aprovação e ativação continuam decisões distintas; o resultado de aprovação
  deve fornecer a referência necessária à ativação exata sem expor o grant privado.

Aceite: repetição/concorrência sem segunda concessão, revisão obsoleta recusada,
crash antes/depois do commit com resultado recuperável, pacote em uso não retirado,
evidência inválida sem aprovação e ausência de rota privilegiada para LLM/candidato.

### 1.3 Fechar a semântica das avaliações longas

Hoje `assess` roda fora da transação SQLite, mas dentro da serialização operacional
do host; o recibo permanece `accepted` até a conclusão. A primeira fatia também
admite uma janela entre commit do pacote/evidência e commit do recibo, recuperada
como `interrupted`, sem sucesso inferido. Esses limites foram testados parcialmente,
mas precisam de contrato definitivo antes dos ciclos automáticos.

- Definir preparação e conclusão breves sob serialização, com execução do harness
  fora do lock operacional. Limitar inicialmente a uma avaliação em voo por raiz.
- Persistir o início administrativo com relação verificável ao journal. Não
  reutilizar ingenuamente `running`: hoje sua validação exige intenção de deployment.
  Projetar extensão compatível e migração explícita se a estrutura mudar.
- Revalidar revisão/bytes/perfil na conclusão; mudanças concorrentes invalidam o
  resultado. Status/consulta continuam disponíveis durante a avaliação.
- Definir shutdown: parar admissões, resolver/cancelar a avaliação com término do
  subprocesso confirmado e recibo terminal ou interrupção explícita antes de liberar
  ownership. Queda do cliente não cancela nem repete trabalho aceito.

Aceite: testes de cliente desconectado, shutdown, crash, saturação, revisão alterada,
storage indisponível e ausência de transação longa; operação de segurança do runtime
não fica esperando toda a suíte de avaliação.

## 2. Scheduler e budgets

- Inspecionar o escopo atual de `max_total_requests`, TTL e rate limits em
  `capability_broker/broker.py`; decidir quais limites são por ciclo, sessão,
  concessão ou deployment antes de escrever o loop.
- Persistir consumo que precise sobreviver ao processo. Não zerar limites porque
  um broker foi recriado; não renovar grants automaticamente. Mudança de semântica
  exige contrato/migração e testes correspondentes.
- Usar deadlines monotônicos e intervalo do spec, sem sobreposição e sem recuperar
  ticks atrasados em rajada. Reutilizar host/broker; nenhuma chamada LLM por ciclo.
- Revalidar seleção e disponibilidade antes de executar; respeitar recuperação,
  quarentena, rollback e parada. Especificar justiça entre comandos e ciclos.

Aceite: relógio controlado, ciclo lento, atraso, ativação/desativação concorrente,
budget esgotado, reinício e provider indisponível; nenhuma atuação por leitura stale.

## 3. Lifespan

Integrar ao `runtime.create_lifespan` usado por `main.py`, com habilitação explícita
e fakes opt-in. Definir o comportamento quando `serve` ou outro worker já possui a
raiz; não iniciar um segundo executor. Manter o scheduler separado do tick dos widgets.

Startup adquire ownership, reconcilia e recupera antes de agendar. Falha parcial
desfaz recursos adquiridos. Shutdown interrompe admissão/agendamento, resolve filhos
e safe state, persiste estado e drena telemetria; falha de telemetria tem diagnóstico
separado do resultado operacional. Não fazer migração estrutural automática no boot.

Aceite: startup parcial, reinício, SIGTERM, dois workers/owners, shutdown durante
avaliação e durante ciclo, falha de persistência e confirmação de cleanup.

## 4. Gate de saída de C5 — #25

Produzir dois ensaios reproduzíveis e manter suas alegações separadas:

1. Fluxo humano do produto com fakes: stage → assess → review → approve → activate
   → ciclos → violação → quarentena → rollback válido ou desativação → reinício.
   Repetir com previous inválida e falhas de storage/provider.
2. Fluxo pareado do harness: mesmo motor de sessões/recuperação, mesmo pacote,
   seeds/payloads/oráculos e SHA de enforcement por par. B1 permanece exclusivamente
   experimental. Runtime diagnóstico após rejeição não vira admissão no produto.

Preservar todas as tentativas, negativas e erros do harness; conferir cobertura,
correlação de recibo/journal/sessão e exportação repetível. Fechar o checklist de
[#25](https://github.com/Krydelmany/nexus/issues/25) com evidências por item, regressão
C3–C5, três checks de schemas e CI da revisão final. #24 continua com confirmação
e overhead no Pi pendentes. Nenhum ACK fake é observação física.

## 5–7. Depois de C5

- [#19-B](https://github.com/Krydelmany/nexus/issues/19): confirmar acesso ao Pi e
  componentes; registrar modelo/OS/pinos/versões; adaptar DHT22/LED no host mantendo
  o mesmo contrato do pacote. Testar nominal, stale, NaN, timeout, falha de confirmação,
  crash e tampering. Separar comando, ACK e observação física independente.
- [#27](https://github.com/Krydelmany/nexus/issues/27): definir prompt, parâmetros,
  orçamento de reparos e proveniência antes da geração. Produzir, revisar e congelar
  um candidato por hash; qualquer reparo recalcula evidência. Sem LLM nos trials/reuso.
- [#28](https://github.com/Krydelmany/nexus/issues/28): preparar matriz e piloto;
  congelar por emenda limiares, repetições, análise e subconjunto físico antes do
  holdout. Congelar H e L e preservar todos os resultados. Cenários já vistos são
  desenvolvimento, nunca holdout inédito.

#26 pode apresentar estado/evidência usando componentes existentes quando o contrato
estiver estável. #29 segue como pesquisa paralela; #31 e B3 integral permanecem fora
do caminho crítico. Preparação documental pode avançar antes dos gates; coleta e
alegações de conclusão dependem das evidências anteriores.

## Próxima execução concreta

Continuar pela revisão do checkpoint e por **1.2: aprovação e retirada online**,
após a implementação local de 1.1. Depois implementar 1.3 em unidade revisável.
Não iniciar scheduler enquanto concorrência da
avaliação e persistência de budgets ainda estiverem indefinidas.
