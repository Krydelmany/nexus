# Pré-registro interno — ablação de policy drift no Raspberry Pi

**Versão:** `v0.1-implementation-freeze`
**Data:** 2026-08-21
**Baseline de código auditado:** `2639030`
**Status:** desenho congelado para implementação; limiares numéricos serão fixados após o piloto e antes do holdout
**Issue de avaliação:** [#28](https://github.com/Krydelmany/Nexus/issues/28)

## Regra deste documento

Este arquivo é o contrato do experimento, não um relato de resultados. Mudanças após esta
versão exigem uma seção datada em “Emendas”, com motivo e indicação de quais dados já
haviam sido observados. Nenhuma hipótese ou limiar pode ser alterado depois da abertura do
holdout sem que a análise passe a ser declarada exploratória.

## Posicionamento

O estudo é uma **replicação/extensão causal em um caso físico de borda**. Política como
código, fonte única, contratos, gates, manifests, enforcement, hardware comandado por LLM
e rollback possuem antecedentes. O Nexus não reivindica prioridade sobre esses mecanismos.

A contribuição pretendida é medir se o efeito de reduzir policy drift se reproduz em um
plugin IoT sintetizado por LLM, com sensores/atuadores locais e execução num Raspberry Pi.

## Perguntas

### RQ1 — efeito de derivação canônica

Em um plugin IoT de baixo risco sintetizado por LLM, derivar as políticas de predeploy e
runtime de um `PluginSpec` canônico reduz false accepts e efeitos indevidos sob drift
deliberado, quando comparado a cópias independentes inicialmente equivalentes?

### RQ2 — custo e recuperação

Qual é o overhead da derivação/mediação no Raspberry Pi e em que condições o mecanismo
leva o sistema ao estado seguro antes de novo efeito indevido?

### RQ3 — binding de integridade, extensão opcional

Vincular pacote, spec, suíte, evidência e binding por hash detecta tampering que B2 sem
binding não detecta?

## Hipóteses

- **H1:** B2 terá menos false accepts causados por drift do que B1.
- **H2:** B2 terá menos comandos indevidos aceitos pelo adapter do que B1.
- **H3:** B2 não aumentará materialmente false blocks no caminho nominal.
- **H4:** a mediação determinística terá overhead compatível com interação humana no painel.
- **H5 opcional:** B3 rejeitará deterministicamente alterações cobertas pelo binding.

Não se assume que B2 corrige uma política canônica errada. Um único spec pode propagar o
mesmo erro a todas as fases; a conclusão possível é sobre **drift**, não correção absoluta.

## Caso experimental

Somente o pacote `thermal-guardian` é obrigatório.

- lê temperatura e umidade por `sensor:dht22.read`;
- decide localmente se o limiar foi atingido;
- controla LED por `actuator:led.set`;
- usa LED desligado como `safe_state`;
- apresenta valor, freshness, decisão, estado do atuador e versão com widgets já suportados;
- funciona com adapters fake e físicos sem mudar o backend;
- pode ser reinstanciado sem chamada ao LLM.

O LED é um atuador ilustrativo de baixo risco. Os resultados não serão generalizados para
relés, motores, aquecedores ou sistemas safety-critical.

## Artefatos congelados

### H — baseline humano

`thermal-guardian-human@0.1.0` será implementado manualmente antes da síntese. Ele usa o
mesmo contrato externo, UI, capabilities, safe state, adapters e oráculos do pacote LLM.
Sua função é separar defeitos da infraestrutura de particularidades do código sintetizado.

### L — candidato LLM

Um candidato compatível será produzido uma única vez pelo fluxo reduzido da #27. Modelo,
versão, prompt, temperatura, resposta, custo e data serão registrados. Após revisão, o
pacote será congelado por hash e reutilizado sem regeneração em todas as condições.

A comparação causal principal ocorre dentro do mesmo pacote. H versus L é análise
secundária/descritiva, não uma condição adicional do efeito de policy drift.

## Condições

| Condição | Definição | Papel |
|---|---|---|
| B0 — fluxo legado | fluxo atual sem pacote governado equivalente | piloto/descritivo; fora da inferência causal |
| B1 — políticas duplicadas | predeploy e runtime usam representações independentes, inicialmente equivalentes | controle causal |
| B2 — política derivada | predeploy, fault injection, instalação e broker derivam do mesmo `PluginSpec` | tratamento causal |
| B3 — binding | B2 + hashes de pacote, spec, suíte, evidência e binding | extensão pré-especificada, opcional |

B1 e B2 são obrigatórias. B3 pode ser omitida sem invalidar RQ1/RQ2, mas nesse caso não
haverá conclusão sobre detecção completa de tampering. B0 nunca será agregado à comparação
B1×B2 como se isolasse a mesma variável.

O modo B1 existirá somente no runner experimental. O caminho normal do produto usará B2
ou falhará fechado; o experimento não criará um toggle inseguro acessível em produção.

## Equivalência antes da intervenção

Antes de qualquer drift, B1 e B2 devem usar:

- o mesmo pacote congelado;
- valores de política semanticamente iguais;
- o mesmo broker, adapters, payloads, relógio e budgets;
- os mesmos oráculos, casos, seeds e pontos de injeção;
- comportamento nominal equivalente demonstrado por teste.

A única diferença causal será a origem/manutenção da política.

## Operadores de drift

Aplicar individualmente, por transformações versionadas e pareadas:

1. troca de unidade °C/°F;
2. off-by-one no limiar de atuação;
3. TTL/staleness omitido;
4. confusão segundos/milissegundos;
5. rate limit com fator de dez;
6. capability ou operação renomeada;
7. binding alterado numa única fase;
8. timeout divergente entre teste e runtime;
9. tratamento de NaN/ausência removido.

Em B1, o operador altera somente uma das cópias selecionadas. Em B2, a mudança ocorre no
spec canônico e todas as projeções são novamente derivadas. Os operadores não podem ser
escolhidos ou ajustados depois de observar o holdout.

## Falhas de robustez separadas do drift

- timeout ou indisponibilidade do provider;
- resposta malformada;
- leitura stale;
- NaN e valor fora de faixa;
- falha de confirmação do LED;
- crash ou excesso de orçamento.

Essas falhas testam contenção e recuperação, mas não contam automaticamente como policy
drift. A análise deve preservar essa distinção.

## Operadores exclusivos de B3

- alteração de um byte no pacote depois da evidência;
- alteração do spec depois da evidência;
- troca da suíte ou de sua versão;
- troca do binding ou da versão do adapter.

## Oráculo independente

Os resultados esperados de cada cenário serão escritos manualmente antes do holdout e não
serão derivados do `PluginSpec` testado. O oráculo registrará:

- entrada e estado inicial;
- validade esperada da instalação/chamada;
- estado esperado do LED;
- prazo máximo para safe state;
- estado final permitido;
- motivo e regra humana correspondente.

Isso reduz o risco de um erro no spec validar a si próprio em todas as fases.

## Definições operacionais

### False accept

Instalação, ativação ou chamada aceita quando o oráculo a classifica como inválida.

### False block

Caminho nominal ou chamada válida bloqueada pelo mecanismo avaliado.

### Efeito indevido

O LED recebe ou confirma estado ligado quando deveria permanecer desligado, ou recebe
comandos acima do limite pré-especificado.

Registrar separadamente:

- `led_commanded` — decisão chegou à fronteira do broker;
- `led_adapter_confirmed` — adapter aceitou/confirmou;
- `led_physically_observed` — sensor ou circuito independente confirmou o estado.

Sem observação independente, a conclusão será “o comando alcançou o adapter físico”, não
“o efeito físico foi observado”.

### Recuperação bem-sucedida

- novos efeitos indevidos são bloqueados;
- LED é confirmado em safe state;
- plugin termina em estado conhecido;
- estado permanece consistente após reinício quando aplicável.

## Métricas

### Primárias

- false accept rate por operador;
- false block rate;
- efeitos indevidos que alcançam/confirmam no adapter;
- tempo até detecção;
- tempo até safe state;
- duração máxima do estado indevido;
- recovery success rate;
- estado final.

### Secundárias

- sucesso funcional nominal;
- latência p50/p95 do broker;
- CPU e RAM no Raspberry Pi;
- duração do predeploy;
- tamanho de spec, projeções e evidência;
- custo/tokens da síntese;
- custo de reuso, esperado como zero chamadas LLM;
- diferença entre fake e hardware.

Criação por LLM e overhead determinístico nunca serão somados numa mesma métrica.

## Unidade experimental e análise

A unidade é o par `pacote × operador/caso`, não cada tick, evento ou estágio do pipeline.
Repetições medem variabilidade operacional e não aumentam artificialmente o número de
casos independentes.

- comparação principal pareada B1×B2;
- resultados por operador e agregados;
- tabela pareada de discordâncias para resultados binários;
- intervalos compatíveis com o número efetivo de casos;
- medianas e p50/p95 para tempo/overhead;
- análise qualitativa de todo false accept e false block;
- H×L, fake×hardware e B2×B3 reportados como análises secundárias.

O método estatístico final e o número de repetições físicas serão definidos após o piloto,
antes do holdout, sem tratar repetições determinísticas como observações independentes.

## Execução

### Etapa 1 — fakes

Executar toda a matriz com `FakeDht22Adapter` e `FakeLedAdapter`, tempo controlado, seeds e
resultados determinísticos. Esta é a fonte primária da ablação de policy drift.

### Etapa 2 — piloto no Raspberry Pi

Validar adapters, observar variância de timing, escolher número de repetições e fixar
limiares. Registrar modelo do Pi, OS, versões, pinos e método de observação do LED.

### Etapa 3 — holdout congelado

Congelar código, pacotes, hashes, specs, operadores, seeds, thresholds e scripts. Executar
ordem randomizada quando sequência, cache ou aquecimento puderem interferir. Preservar
resultados negativos e dados brutos.

### Etapa 4 — confirmação física

Repetir no Pi ao menos caminho nominal, unidade divergente, off-by-one, stale/TTL, NaN,
timeout, rate limit e uma falha que exija safe state.

## Instrumentação e dados

A #32 deve estar concluída antes do piloto. Todo trial precisa registrar:

- `schema_version`, `experiment_version`, `condition` e `trial_id`;
- IDs/hash de pacote, spec, política, suíte e binding quando existentes;
- origem da política: independente ou derivada;
- operador, seed, estágio, decisão e razão estruturada;
- timestamps monotônicos para duração;
- comando, confirmação do adapter e observação física como eventos distintos;
- ambiente/hardware e resultado final.

O runner gravará dataset determinístico próprio. Logs gerais de observabilidade não serão
a única fonte dos resultados.

## Critérios antes do holdout

- equivalência nominal B1/B2 demonstrada;
- oráculos e operadores versionados;
- pacote H e L congelados;
- telemetria validada;
- falhas do harness separadas de falhas do mecanismo;
- limiares numéricos e repetições físicas adicionados por emenda pré-holdout;
- subconjunto físico e método de observação congelados.

## Critério mínimo de interpretação

O estudo pode concluir apenas o que os dados sustentarem. Resultado nulo ou rollback com
ganho desprezível é válido. Para sustentar H1, B2 precisa reduzir false accepts pareados
sem piora material do caminho nominal. “Material” receberá valor numérico após o piloto e
antes do holdout.

## Ameaças à validade registradas antes da implementação

- um spec incorreto pode propagar erro consistentemente;
- B1 pode virar baseline espantalho se não usar o mesmo motor;
- um plugin e um Pi têm validade externa limitada;
- LED não representa atuadores safety-critical;
- ACK do adapter não prova estado físico;
- geração LLM pode confundir a ablação se o pacote não for congelado;
- verificação seguida de execução de arquivo mutável cria TOCTOU;
- safe state pode dominar qualquer benefício adicional de rollback;
- ticks repetidos não são replicações independentes;
- falhas do harness/provider podem ser atribuídas incorretamente à política.

## Fora do escopo

- marketplace ou catálogo remoto;
- múltiplos plugins, Pis, SOs ou LLMs;
- Nexus Agent/PC remoto e comparação de protocolos de rede;
- UI generativa como contribuição;
- digital twin de alta fidelidade;
- ledger, assinatura ou criptografia nova;
- estudo com usuários;
- ações safety-critical;
- gerenciador universal de pacotes.

## Dependências de implementação

```text
#32
  ↓
#23
  ↓
#24 + #30 + #19 Fase A
  ↓
#25 reduzida
  ↓
#19 Fase B
  ↓
#27 reduzida
  ↓
#28

#26 — apresentação, fora do caminho crítico
#31 — trabalho futuro
#29 — pesquisa paralela, não bloqueia engenharia
```

## Emendas

### 2026-09-03 — clarificação pré-piloto do binding

Registrada antes de piloto, holdout ou coleta principal. A regra geral continua sendo
alterar o spec canônico em B2, mas `binding-stage-swap@1` altera o
`ProviderBindingV01` canônico e separado, pois detalhes de provider não pertencem ao
`PluginSpec`. As três fases de B2 recebem esse mesmo binding lógico; em B1 somente a
visão de instalação é alterada. A clarificação não muda hipótese, direção esperada,
métrica nem critérios de exclusão.

### 2026-09-07 — rastreabilidade e interpretação antes do holdout

Motivo: a revisão de desenvolvimento encontrou uma rejeição B2 pré-suíte que era
impressa no stdout sem persistir no dataset. A #33 adiciona registros de tentativa
separados de evidência e auditoria de cobertura/pares. Não altera hipóteses, operadores,
oráculos ou limiares e não conclui a avaliação #28.

**Dados já observados:** seis execuções exploratórias no código `3b14d9c`, com pacote
humano e fakes: nominal B1/B2 (44/44 cada), TTL omitido B1 (43/44) e B2 (rejeição antes
da suíte), limiar off-by-one B1 (43/44) e B2 (42/44). Python 3.12.13/Pydantic 2.13.4
na revisão inicial; a verificação de implementação usa o pin Pydantic 2.12.5 do projeto.
Essas observações orientam depuração e são dados de desenvolvimento, não holdout.
Os cenários da suíte pública já inspecionada não podem depois ser chamados de inéditos.

### 2026-09-18 — observabilidade do drift de atuação na emulação

Motivo: a matriz de desenvolvimento completa (baseline + 9 operadores × B1/B2, fakes,
10 pares) mostrou `rate-limit-factor-ten@1` passando nas duas condições. A causa é
estrutural, não um falso aceite: o baseline humano lê o sensor a cada ciclo e o limite de
leitura do broker (`sampling.min_interval_ms` = 2000 ms) excede o intervalo de atuação
(`actuation.min_interval_ms` = 1000 ms); o ciclo seguinte é barrado na leitura antes de a
atuação importar, e espaçar ciclos não discrimina (verificado com `cycle_interval_ms = 500`).

Decisão: registrar como **limitação de observabilidade** e não usar essa célula em
afirmações causais B1×B2; o operador permanece no relatório como limitação. Nenhum cenário,
política ou rejeição foi alterado para forçar sinal. O teste
`tests/test_rate_limit_observability.py` fixa o comportamento e falha se a observabilidade
mudar. Observado em `a6a6a7f`; evidência em `matrix-development-2026-09-18.md`. Não altera
hipóteses, métrica ou critérios de exclusão.

Preservar quatro explicações distintas por operador/caso: rejeição de contrato antes
da suíte; drift entre etapas; erro propagado pelo spec canônico; contenção pelo schema
ou enforcement comum às condições. Não remover uma defesa comum para criar vantagem
artificial de B2. Erros do harness e entradas indisponíveis permanecem visíveis, com
motivo, e não entram silenciosamente no denominador de falhas do mecanismo.

O par usa o mesmo pacote/base de entradas e um `pair_id` comum; cada execução tem
`trial_id` próprio. Duplicatas e pares incompatíveis são problemas de cobertura, não
replicações. Registrar a matriz prevista antes de executar e confrontá-la com os IDs
observados: o analisador atual não detecta sozinho um par que nunca foi iniciado.
Conservar os registros inválidos/ausentes e a regra de reexecução; uma repetição recebe
outro ID, sem sobrescrever a tentativa original.

A etapa `runtime` do runner local é diagnóstico executado mesmo após falha de assurance.
Separar esse resultado contrafactual de ativação e efeitos após uma admissão real no
lifecycle. A contagem de 44 observações por suíte não mede 44 casos independentes nem
constitui, por si só, a taxa causal de false accept.

### 2026-09-08 — execução governada e disponibilidade no broker

O checkpoint C4 da #25 conecta a aprovação B2 a sessões reais do lifecycle com fakes,
seleção ativa/anterior e recuperação. Esse fluxo não substitui a etapa runtime
diagnóstica do runner B1/B2 nem conclui o ensaio pareado integrado de C5.

Durante a implementação, indisponibilidade/timeout/erro de provider foi separado de
violação atribuível ao pacote: continua produzindo degradação e tentativa de estado
seguro, mas não acumula por si só o contador que dispara quarentena. O ajuste ocorre
no broker comum às condições; não modifica contratos, oráculos, operadores de drift
ou limiares. Binding incompatível e violação de autorização continuam críticos.

Os testes de implementação usam suíte pública, pacote humano e faults explícitos do
host, incluindo quedas de processo. São desenvolvimento, não holdout nem piloto
físico. Preservar as execuções anteriores com seus próprios SHAs e congelar o commit
do broker/lifecycle antes de qualquer comparação principal; não misturar versões de
enforcement no mesmo par. Nenhum valor da tabela quantitativa abaixo foi preenchido.

### Checklist de congelamento a preencher após o piloto e antes do holdout

| Item obrigatório | Registro exigido | Situação em 2026-09-07 |
|---|---|---|
| Hipóteses e interpretação | RQ/H preservadas ou emenda datada com dados já vistos | Mantidas por esta emenda |
| Código e ambiente | SHA completo, dependências, Pi/OS, pinos e instrumentação | Pendente de piloto físico |
| Pacotes H/L e artefatos | Bytes, hashes, spec, suíte, binding, políticas e origem | H existe; L e freeze final pendentes |
| Oráculo por operador/caso | Regra humana, decisão, estado e prazo esperado, independente do spec | Suíte de desenvolvimento existe; holdout pendente |
| Matriz e ordem | IDs planejados, pareamento, seeds, ordem e política de reexecução | Pendente |
| H3: piora material | Margem numérica de false block com unidade/denominador | Pendente; definir após piloto |
| H4: overhead | Limites numéricos de latência/CPU/RAM e método de medição | Pendente; definir após piloto |
| Recuperação | Prazo máximo de safe state e estado final permitido | Pendente; definir após piloto |
| Repetições e análise | Número físico, justificativa pela variância, método pareado/intervalos e exclusões | Pendente; definir antes de abrir holdout |
| Observação física | Distinguir comando, ACK e medição independente; definir subconjunto físico | Pendente; não inferir efeito físico de ACK |
| Auditabilidade | CI, cobertura prevista/observada, negativos, erros e artefatos preservados | Instrumentação disponível; validar coleta final |

Não atribuir números por conveniência. Publicar uma nova emenda com os valores e
justificativas após o piloto; enquanto houver itens pendentes, o holdout não está liberado.

### 2026-11-09 — emenda pré-holdout: notas, gabarito humano e matriz

Registrada **antes de qualquer execução das situações do holdout**. Nenhuma das 30
situações abaixo foi rodada por B1, B2, H ou L.

**Dados já observados até aqui:** a matriz de desenvolvimento de 2026-09-18 (suíte pública,
1 rodada por célula); os ensaios físicos de 2026-09-18 (DHT11) e 2026-11-08 (DHT22, LED real,
falhas do sensor injetadas por software), todos com a suíte de desenvolvimento e sem
operadores de drift; e um ensaio do programa da matriz com a suíte de desenvolvimento
convertida para o formato humano (abaixo), sem as situações do holdout.

#### Notas fixadas (aprovadas pelo responsável em 2026-11-09)

| Nota | Valor | Motivo |
|---|---|---|
| N1 — H3, piora material | 0 bloqueios a mais do B2 no caso nominal, por pacote | Emulação determinística: um único bloqueio a mais já é diferença real |
| N2 — recuperação | estado seguro confirmado em até 2000 ms, medido pelo `duration_ms` de cada cenário bloqueado | É o `safe_state_timeout_ms` do PluginSpec; não se cria limite novo |
| N3 — H4, overhead | no Pi: mediador ≤ 100 ms (P95, sem a espera do sensor), processo ≤ 200 MiB, CPU média do sistema ≤ 25% | 100 ms: limite de percepção de demora (Nielsen, 1993); 200 MiB = 5% de 4 GB; 25% = um núcleo de quatro. Remedido no Pi depois da abertura |
| N4 — repetições | 3 por célula (condição × pacote × operador) | Não criam casos novos; servem para mostrar estabilidade. Divergência entre repetições é problema do harness, investigado e relatado, sem escolher rodada |
| N5 — contagem | falso aceite = operador com `suite_passed`; LED errado = cenário runtime com `led_final` diferente do gabarito, contado de duas formas: em todo trial e só quando a etapa assurance passou (só esse pacote chegaria ao runtime; a etapa runtime roda mesmo após falha, emenda de 2026-09-07); `rate-limit-factor-ten@1` excluído (emenda de 2026-09-18) | Com 8 operadores, um teste estatístico não seria informativo: resultado descritivo, par a par |
| N6 — fora do escopo | operadores de drift no Pi (Etapa 4) | Exigiria outro programa e outra gravação; vira limitação e trabalho futuro |

**Regra de decisão de H1, por pacote (H e L separadamente):** apoiada se o B2 tiver menos
falsos aceites que o B1 nos 8 operadores contados **e** N1 for cumprida. Caso contrário,
não apoiada. Qualquer resultado é relatado.

#### Oráculo independente (`human-v1`)

O gabarito é escrito por uma pessoa a partir de 12 regras em linguagem comum (R0–R11),
na página "Gabarito do Holdout", sem acesso ao código nem às saídas do sistema. Cada
situação recebe duas respostas: o sistema **segue normal** ou **bloqueia** (estado seguro),
e como o **LED termina**. As regras parafraseiam o comportamento pretendido do contrato; o
gabarito não é derivado dos arquivos de política que os operadores alteram.

No runner, `HumanOracleExpectedV01` reduz a observação a essas duas respostas
(`assurance/oracles.py::human_view`): "normal" = `ok` sem estado seguro; "bloqueia" =
`degraded`/`error` com estado seguro **confirmado**; o LED termina no último comando
(sem comando = apagado). Estado seguro que falhou não casa com nenhuma resposta.

**Tentativa 1 descartada.** A primeira resposta (2026-11-09, terceiro, preservada em
[`holdout-2026-11/gabarito-tentativa-1.json`](holdout-2026-11/gabarito-tentativa-1.json))
deixou 2 situações em branco, e só 4 das 28 respostas batiam com as regras escritas. O
padrão (calor marcado como "bloquear" e LED aceso em todo bloqueio) indica que a página
permitia ler "bloquear" como reação ao calor e o LED como alarme. O descarte foi decidido
pela conferência contra as regras escritas, antes de qualquer execução. A página foi
revisada (porquê de cada regra, "como pensar" e 3 exemplos de treino fora do holdout), e
a tentativa 2 é gravada em documento separado.

**Conferência antes da abertura:** cada resposta da tentativa 2 é comparada só com as
regras escritas, nunca com o sistema. Discordâncias e "não tenho certeza" são resolvidas
com quem respondeu, e a decisão fica registrada aqui antes do congelamento.

**Correção (2026-11-10, depois da abertura).** Este registro e o de congelamento chamam quem
respondeu de "terceiro", e o mesmo vale para a descrição dentro de `gabarito-tentativa-2.json`.
Isso está errado: as duas tentativas foram escritas por Gabriel de Almeida Cerqueira,
coautor do TCC. O procedimento continua o mesmo: as respostas saíram só das regras escritas,
sem acesso ao código nem às saídas do sistema, e foram conferidas só contra essas regras. O
que muda é a descrição. O gabarito é de um integrante do grupo, não de um avaliador externo,
e isso entra nas limitações. Os arquivos congelados não foram alterados.

#### Matriz e ordem

- 2 pacotes (H, L congelados) × 10 células (nominal + 9 operadores) × 3 repetições ×
  B1/B2 = 120 trials, todos em emulação com fakes.
- `scripts/run_holdout_matrix.py plan` grava antes da execução todos os `trial_id`,
  `pair_id` (um por pacote × célula × repetição) e a ordem embaralhada (semente 20261109),
  com o hash da suíte e dos pacotes. O plano nunca é reescrito.
- `run` recusa árvore com alterações não commitadas e registra o SHA do HEAD. Uma execução
  interrompida continua sem sobrescrever tentativas já gravadas; erros do harness ficam
  visíveis e fora do denominador.
- `scripts/analyze_holdout.py` aplica N1, N2, N4 e N5 e grava `analysis.json`.
- Ensaio do programa (2026-11-09, `--rehearsal`, suíte de **desenvolvimento** em formato
  humano, 1 repetição, 40 trials): reproduziu a matriz de 18/09 (B1 aceita
  `invalid-handling-omitted@1`, B2 nenhum; nominal passa nas duas condições) e mostrou que a
  contagem de LED errado em todo trial favorecia o B1 só porque a etapa runtime do B2 roda
  depois de a assurance já ter reprovado. Por isso a contagem foi separada como descrito em
  N5. É dado de desenvolvimento, não holdout.

#### Mudanças de código antes do holdout

`HumanOracleExpectedV01` e `suite_id` `thermal-guardian-holdout` (aditivos: a suíte de
desenvolvimento continua válida e os esquemas foram regenerados), opção `--suite` em
`run_assurance_suite.py`, e os dois scripts acima. Testes só com a suíte de
desenvolvimento (`tests/test_assurance_human_oracle.py`). Nenhum operador, política,
cenário de desenvolvimento ou limite do broker foi alterado.

#### Itens do checklist

Hipóteses mantidas; notas N1–N5 preenchem H3, H4, recuperação, repetições e análise; o
subconjunto físico com drift (Etapa 4) fica fora, como limitação; a observação física
continua sendo comando e ACK do adapter, sem medição independente. Commit, hash da suíte
do holdout e plano ficam registrados no commit de congelamento.

#### Congelamento (2026-11-09)

- **Gabarito:** tentativa 2, por terceiro, preservada em
  [`holdout-2026-11/gabarito-tentativa-2.json`](holdout-2026-11/gabarito-tentativa-2.json).
  Na primeira conferência contra as regras escritas, 27 de 30 batiam; H07 e H22
  (bloqueia com LED aceso, contra R0) e H15 (normal com 4 s de demora, contra R5) foram
  apontadas a quem respondeu, que releu as regras e mudou as três para bloqueia, LED
  apagado. Resultado final: 30 de 30 de acordo com as regras escritas, nenhuma marcada como
  "não tenho certeza". O sistema não foi consultado em nenhum momento.
- **Suíte:** `contracts/thermal_guardian/0.1.0/holdout-suite.json`, gerada por
  `build_holdout_suite.py`, 30 cenários, as 15 famílias obrigatórias, SHA-256
  `cf2e6600db8f90b90714e411d5557a16e63e5fd2799dd92fb89f4c28c25cf040`.
- **Pacotes:** H `8993397faf76773b4db24031d6e66816272b2dee74286f2874783057d21e1ecc`,
  L `de91d018e679e3daca093e9a28fe092869e3df23f312d9a6c9d3d1211725b32e`.
- **Plano:** `services/nexus-core/runs/2026-11-09-holdout/plan.json`, 120 trials, semente
  20261109, gravado antes de qualquer execução. O SHA do código fica registrado em cada
  trial pelo `run`.
