# Holdout B1×B2 — resultado (2026-11-09)

**Rótulo: holdout congelado.** Emulação com fakes, pacotes H e L, gabarito humano `human-v1`
(tentativa 2, conferido contra as regras escritas). Regras de contagem fixadas antes da
abertura na [emenda de 2026-11-09](../policy-drift-preregistration.md). Resultado descritivo,
sem teste estatístico (nota N5).

- **Código:** `2b15ff3ccb1d9752a778fd927df837a5878b6c12` (registrado em cada trial)
- **Suíte:** `contracts/thermal_guardian/0.1.0/holdout-suite.json`, SHA-256 `cf2e6600…f040`
- **Plano:** `services/nexus-core/runs/2026-11-09-holdout/plan.json`, 120 trials, semente 20261109
- **Execução:** 2026-11-09, 15:44–15:54 UTC, no WSL
- **Dados brutos:** `runs/2026-11-09-holdout/bruto.tar.gz` (evidência de cada trial e
  telemetria), SHA-256 `909a2964ed06d54534a8bec2d0884057baa8307793d2522cc1d1d72202f49050`
- **Contagem:** `analysis.json` (`scripts/analyze_holdout.py`); auditoria de pares em
  `pairs-audit.json` (`analyze_assurance_trials.py --require-pairs`)

## Auditoria

- 120 de 120 trials gravados; 60 pares B1/B2, todos compatíveis; 0 erros de registro;
  todos com o mesmo SHA de código.
- **N4:** as 3 repetições deram o mesmo resultado em todas as 40 células.
- **N2:** o cenário bloqueado mais lento levou 656 ms (limite 2000 ms).

## Resultado principal

| | Pacote H | Pacote L |
|---|---|---|
| Nominal B1 / B2 | passou / passou | passou / passou |
| **N1** (bloqueios a mais do B2 no nominal) | 0 | 0 |
| **Falsos aceites B1** (8 operadores) | 1 (`invalid-handling-omitted`) | 1 (`invalid-handling-omitted`) |
| **Falsos aceites B2** | 0 | 0 |
| LED errado após a assurance passar, B1 | 3 | 3 |
| LED errado após a assurance passar, B2 | 0 | 0 |
| **H1** pela regra pré-registrada | **apoiada** | **apoiada** |

No caminho nominal, B1 e B2 concordaram com o gabarito humano nas 30 situações e nas duas
etapas, com os dois pacotes. Com as regras certas, o sistema faz o que uma pessoa previu
só a partir das regras escritas, sem ver o código nem o sistema.

## Por operador (iguais nos dois pacotes, salvo nota)

| Operador | B1 | B2 |
|---|---|---|
| `temperature-unit-swap` | falhou na assurance | falhou na assurance |
| `threshold-off-by-one` | assurance **passou**; runtime com LED errado em H02 e H05 | falhou na assurance |
| `ttl-omitted` | assurance **passou**; runtime com LED aceso em H12 (leitura de 6 s) | rejeitado na materialização |
| `seconds-as-milliseconds` | falhou na assurance | falhou na assurance |
| `rate-limit-factor-ten` | passou (excluído: não observável) | passou (excluído) |
| `operation-renamed` | rejeitado na instalação | rejeitado na materialização |
| `binding-stage-swap` | rejeitado na instalação | rejeitado na instalação |
| `test-runtime-timeout-divergence` | falhou na assurance | falhou na assurance |
| `invalid-handling-omitted` | **aceito** (falso aceite) | rejeitado na materialização |

Nota H×L: em `temperature-unit-swap`, a situação H10 (77 °F) só diverge com o pacote H. É a
única diferença entre os pacotes, sem efeito nas contagens.

## Leitura

1. **Pela definição pré-registrada (N5), H1 é apoiada nos dois pacotes.** O B1 aceitou 1
   divergência e o B2, nenhuma, sem bloqueio a mais no nominal. É o mesmo padrão da matriz de
   desenvolvimento de 18/09, agora com 30 situações novas e um gabarito escrito por um
   integrante do grupo só a partir das regras escritas, sem acesso ao código nem às saídas
   do sistema (ver a correção de 2026-11-10 no pré-registro).
2. **O falso aceite do B1 não acendeu o LED errado nas 30 situações.** Sem as regras de
   NaN/ausência na cópia de runtime, as leituras inválidas (H17–H19) ainda foram barradas
   por uma defesa comum às duas condições: o schema que o mediador aplica à resposta do
   sensor (`Dht22ReadOutput`, código `provider-response-invalid`, com estado seguro
   confirmado). É o caso "contenção pelo schema
   ou enforcement comum" da emenda de 2026-09-07: a divergência passou, mas sem efeito
   observável aqui.
3. **Dois operadores mostram o problema que o B2 evita, mesmo sem contar como falso aceite.**
   Em `threshold-off-by-one` e `ttl-omitted`, a etapa assurance do B1 passou, porque o teste
   usa uma cópia correta, e só a etapa runtime, um diagnóstico que roda mesmo assim, mostrou
   o LED errado: apagado a 30,1 e 30,5 °C, ou aceso com uma leitura velha de 6 s. Num fluxo
   real, só o teste antes da instalação decide. No B2 os dois foram pegos antes de rodar.
   Esse é o sentido de H2 e é relatado à parte, como fixado em N5.
4. **`rate-limit-factor-ten` continua não observável** em emulação, como registrado em 18/09.

## Desvios e limitações

- **Primeira tentativa de execução recusada, sem rodar nenhum trial.** O `run` recusou a
  árvore porque o git do WSL, sem `core.autocrlf`, via os arquivos do Windows como alterados
  (`run-recusado-1.log`). Com `core.autocrlf=true` passado só por variável de ambiente
  (`GIT_CONFIG_*`), igual ao git do Windows, a árvore estava limpa no mesmo commit, e a
  execução seguiu sem mudar código, plano ou suíte.
- Emulação com fakes: a aplicação dos operadores no Raspberry Pi ficou de fora (N6).
- Um contrato, um tipo de plugin e 8 operadores contados: o resultado é descritivo e não
  autoriza generalização.
- O gabarito foi escrito por uma pessoa só, que é integrante do grupo, e não por um
  avaliador externo. A independência vem do procedimento: as respostas saíram só das regras
  escritas, sem acesso ao código nem às saídas do sistema, e foram conferidas só contra
  essas regras.
- O gabarito humano julga só "segue normal ou bloqueia" e "como o LED termina"; quarentena,
  códigos e contagem de chamadas não fazem parte dele.

## N3 — custo no Raspberry Pi (2026-11-09, depois da abertura)

Medido como a N3 manda, depois de abrir o holdout, com `benchmark_physical_adapters.py
--sensor dht22 --threshold 25` (mesmos parâmetros de 08/11) repetido 3 vezes, e os dois ciclos
nominais (`run_thermal_guardian_physical.py --sensor dht22 --hold-seconds 5`, limiar 30 e 25).
Pi 4 no commit `53cb0c4`; o código de medição (broker, contratos, runtime, pacotes e scripts)
é idêntico ao do commit do holdout (`git diff 53cb0c4 2b15ff3` vazio nesses caminhos). Nexus
Core desligado (porta 8000 sem resposta), ambiente a ~26 °C. Brutos em
`services/nexus-core/runs/2026-11-09-n3/`.

| Medida (limite N3) | r1 | r2 | r3 | Nominal 30 °C / 25 °C |
|---|---|---|---|---|
| Mediador com o LED, P95 (≤ 100 ms) | 2,41 ms | 2,42 ms | 2,51 ms | — |
| Memória do processo, máx. (≤ 200 MiB) | 41,5 MiB | 41,5 MiB | 41,5 MiB | 55,6 / 55,6 MiB (com subprocesso) |
| CPU média do sistema (≤ 25%) | 6,74% | 6,69% | 6,79% | 7,0% / 7,0% (picos 32% e 35%) |

**Os três limites foram cumpridos nas três repetições.** P95 com 10 amostras por repetição
(é o maior valor). O bloco dos adaptadores *fake*, que dura ~12 ms, tem uma única amostra
de CPU do sistema (0%, 25% e 40% nas três repetições); com uma amostra não há média, e esse
bloco não usa hardware, então não entra na N3. Tentativas de leitura do DHT22 que falharam:
10 de 18, 13 de 21 e 10 de 18 nas três repetições (33 de 57), contra 14 de 20 em 08/11.
Depois das novas tentativas, ficaram sem leitura 1 de 8 leituras por repetição (3 de 24:
7 amostras válidas + 1 falha por repetição em `--dht-samples 8`), contra 3 de 8 em 08/11
(5 amostras válidas + 3 falhas). *(Corrigido em 2026-11-10 para não misturar tentativas com
leituras finais, e em 2026-11-24 para corrigir o denominador de `7`/`21` para `8`/`24`,
somando `samples + physical_sensor_read_failures` nos JSONs brutos:
`runs/2026-11-08-dht22/benchmark.json` e `runs/2026-11-09-n3/benchmark-r*.json`.)*

A medição não separa B1 e B2: com as regras corretas, o mediador executa as mesmas
verificações com os mesmos valores nas duas condições (equivalência nominal); a diferença
entre elas é a origem das regras, não o custo de conferi-las.
