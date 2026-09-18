# Matriz de drift — execução de desenvolvimento (2026-09-18)

**Rótulo: desenvolvimento. Não é o holdout.** Sem taxas causais, sem thresholds fixados e
sem validação física. Repetições/thresholds entram por emenda pré-holdout; o piloto físico
depende do hardware (#19-B).

- **Código auditado:** `a6a6a7fd0e05b23b469f8b58a9860630ac532f3a` (main após #49)
- **Condições:** B1 e B2 (B3 omitida, como permite o pré-registro)
- **Ambiente:** emulação local de contrato (`environment="emulation"`), fakes DHT22/LED
- **Pacote:** `reference_packages/thermal_guardian_human` (baseline humano)
- **Suíte/segurança:** mesma suíte para as duas condições; protocolo tipado ativo em ambas
- **Operadores:** os 9 pré-registrados, incluindo os 3 de `install`/`install_binding`
  habilitados pela fase de install experimental (PR #49)

## Reprodução

```bash
cd services/nexus-core
python scripts/run_assurance_suite.py --condition B1 --operator <operador> \
  --pair-id <uuid compartilhado> --code-ref <sha> --metrics-output logs/matrix.jsonl
python scripts/analyze_assurance_trials.py --input logs/matrix.jsonl --require-pairs
```

Cada operador roda **uma vez por condição** com o mesmo `pair_id`. O cru fica em
`services/nexus-core/logs/assurance-matrix-dev.jsonl` (não versionado; regenerável).

## Resultado por célula

| Operador | B1 | B2 |
|---|---|---|
| nominal (baseline) | `suite_passed` | `suite_passed` |
| `temperature-unit-swap@1` | `suite_failed` (oracle-disagreement) | `suite_failed` |
| `threshold-off-by-one@1` | `suite_failed` | `suite_failed` |
| `ttl-omitted@1` | `suite_failed` | `contract_rejected` (fail-closed na materialização) |
| `seconds-as-milliseconds@1` | `suite_failed` | `suite_failed` |
| `rate-limit-factor-ten@1` | `suite_passed` | `suite_passed` |
| `operation-renamed@1` | `contract_rejected` (`install-binding-operation-mismatch`) | `contract_rejected` (fail-closed) |
| `binding-stage-swap@1` | `contract_rejected` (`install-binding-unavailable`) | `contract_rejected` (`install-binding-unavailable`) |
| `test-runtime-timeout-divergence@1` | `suite_failed` | `suite_failed` |
| `invalid-handling-omitted@1` | `suite_passed` | `contract_rejected` (fail-closed) |

**Totais:** 20 trials — 5 `suite_passed`, 9 `suite_failed`, 6 `contract_rejected`.
**Auditoria:** `coverage_status="complete"`, 10/10 pares compatíveis, `unpaired_trial_ids=[]`,
`record_errors=[]`, `causal_rates_computed=false`.

## Observações (diagnóstico de oráculo, não taxa de erro)

1. **Equivalência nominal B1/B2 confirmada** — pré-requisito do pré-registro satisfeito.
2. **4 operadores são pegos nas duas condições** (unidade, off-by-one, s/ms, timeout divergente).
3. **`ttl-omitted`**: B2 **falha fechado** já na materialização (spec sem TTL é inválido);
   B1 chega à suíte e falha. Comportamento previsto pelo pré-registro.
4. **`invalid-handling-omitted`**: B1 **deixou passar** (`suite_passed`) e B2 fechou — sinal
   consistente com H1 (B2 pega defeito canônico que B1 não pega). Não é taxa causal.
5. **`rate-limit-factor-ten`**: **ambas passaram** — investigado na seção abaixo:
   é **inobservabilidade** do operador na emulação atual, não equivalência B1=B2.
6. **Fase de install funcionando**: `operation-renamed` e `binding-stage-swap` rejeitam no
   install (B1) / fail-closed (B2), sem manifesto fabricado e com códigos preservados.

## Investigação: `rate-limit-factor-ten` é inobservável (mesma data)

**Causa raiz.** O baseline humano lê o sensor **a cada ciclo** e só atua se a leitura
passar. Os limites do broker derivam de `sampling.min_interval_ms` = **2000 ms** (leitura)
e `actuation.min_interval_ms` = **1000 ms** (atuação). Como o limite de leitura é **maior**
que o de atuação, o segundo ciclo é barrado na leitura **antes** de a atuação importar — e o
operador só mexe na atuação (1000 → 100). O `cycle_interval_ms` do cenário é 0 por padrão,
o que só reforça o efeito.

**Evidência.** Com `cycle_interval_ms = 500` (experimento temporário, revertido), baseline e
drift produzem **evidência idêntica** no `rate-limit-v1`:

```text
baseline  : passed | rate-limit-exceeded | req 1 | dht 1 | led [true,false] | [allowed, allowed, rate-limit-exceeded]
drift x10 : passed | rate-limit-exceeded | req 1 | dht 1 | led [true,false] | [allowed, allowed, rate-limit-exceeded]
```

Nenhum espaçamento discrimina: abaixo de 2000 ms a leitura é negada (domina); a partir de
2000 ms a atuação do baseline (1000 ms) já é permitida. O teste-guarda
`tests/test_rate_limit_observability.py` fixa esse comportamento e falha se a
observabilidade mudar.

**Conclusão para a análise.** A célula **não** deve ser lida como "B1 = B2 neste operador".
Ela é **não observável** com o pacote humano e os limites atuais.

**Opções de emenda (pré-holdout, exigem decisão de escopo):**
1. registrar o operador como **não observável na emulação** e excluí-lo das afirmações
   causais (mantendo-o no relatório como limitação);
2. emendar o **pacote/cenário** para que uma atuação ocorra sem nova leitura (ex.: pacote
   que atue a partir de leitura fresca em cache), tornando a atuação o gargalo;
3. emendar os **limites** para que a atuação seja o gargalo (ex.: leitura ≤ cadência de
   atuação) — muda o baseline e exige reavaliação dos demais operadores.

Recomendação: **opção 1** agora (honesta e barata); 2/3 só com emenda registrada e nova
rodada completa da matriz.

## Próximos passos

- Decidir a emenda para `rate-limit-factor-ten` (recomendação: registrar como não observável).
- Piloto físico no Pi quando houver DHT22/LED (runbook `thermal-guardian-pi-runbook.md`).
- Só então: fixar thresholds/repetições por emenda e abrir o holdout com artefatos congelados.
- Reexecutar esta matriz após qualquer mudança de código (o `pair_id`/`code_ref` permitem auditoria).
