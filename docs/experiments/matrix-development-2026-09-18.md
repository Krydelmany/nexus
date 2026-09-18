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
5. **`rate-limit-factor-ten`**: **ambas passaram** — *false accept compartilhado*. Investigar
   se é lacuna do cenário/oráculo de rate limit antes de qualquer leitura causal.
6. **Fase de install funcionando**: `operation-renamed` e `binding-stage-swap` rejeitam no
   install (B1) / fail-closed (B2), sem manifesto fabricado e com códigos preservados.

## Próximos passos

- Investigar o falso aceite de `rate-limit-factor-ten` (cenário/oráculo), antes do piloto.
- Piloto físico no Pi quando houver DHT22/LED (runbook `thermal-guardian-pi-runbook.md`).
- Só então: fixar thresholds/repetições por emenda e abrir o holdout com artefatos congelados.
- Reexecutar esta matriz após qualquer mudança de código (o `pair_id`/`code_ref` permitem auditoria).
