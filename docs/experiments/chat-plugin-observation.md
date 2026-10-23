# Desenho — chat consultando o plugin (somente leitura)

**Estado:** proposta para revisão (2026-10-17). Nada implementado. Encaixa nas etapas 3, 5 e 7
de [`plugin-next-steps.md`](plugin-next-steps.md) e no [plano de recuperação](../RECOVERY_PLAN.md).

## Objetivo

Tornar verdadeira, no recorte seguro, a afirmação do relatório de que o LLM "orquestra plugins
de sensores": o usuário pergunta no chat "qual a temperatura?" e o assistente responde com a
última leitura feita pelo Thermal Guardian, dizendo há quanto tempo ela foi feita.

Fora do recorte: o chat **não** aciona o LED, não muda o limiar e não roda ciclos. Mudança de
comportamento continua sendo nova versão do pacote, com avaliação e aprovação humana (etapa 7).

## O que existe e o que falta (verificado no código)

| Peça | Estado |
|---|---|
| Ciclo pelo lifecycle (`PackageExecutionHost.run_cycle`) | Existe, disparado por comando (CLI/owner residente). Não há ciclo periódico |
| O que um ciclo grava | `cycle_code` e `cycle_status` no evento de deployment. **Não grava leitura, decisão nem LED** |
| Última leitura validada | O broker guarda em memória (`CapabilityBroker._latest_reading`), já aprovada por schema, faixa, unidade, sequência e frescor |
| Endpoint para a interface | Só `/api/plugins` (catálogo, sem estado de execução) |
| Ferramenta de chat para plugin | Não existe |

Conclusão: hoje não há dado para o chat ler. Uma ferramenta que rodasse um ciclo para responder
acionaria o LED; isso não é leitura e fica proibido por este desenho.

## Decisões

1. **A observação vem do broker, não do plugin.** O estado devolvido pelo pacote é uma
   alegação do pacote; um candidato com defeito poderia relatar 22 °C com o sensor em 35 °C. A
   observação publicada usa só fatos do host: a leitura que o broker validou, o comando de LED
   que o broker autorizou e a confirmação do adaptador, além de status, código e estado seguro do
   ciclo. Isso também é argumento do TCC: o host relata o que viu, não o que o plugin disse.
2. **Registro de observação separado do journal.** Depois que `_finish` persiste a decisão do
   ciclo, o host grava uma linha de observação em um armazenamento próprio. Falha ao gravar a
   observação nunca altera o ciclo, o estado seguro nem o journal auditável; só deixa a
   observação mais antiga.
3. **A idade vem junto, sempre.** Cada observação carrega o instante UTC e o ambiente dos
   adaptadores (`fake` ou `physical`). Quem lê recebe `age_seconds` e `stale`: velha quando
   passar de 3 intervalos de ciclo ou não houver deployment ativo. O assistente é instruído a
   dizer a idade e a não apresentar leitura velha ou de fakes como medição atual.
4. **Ferramenta só de leitura.** `read_plugin_observation(package_id)`, Tier 1 de leitura: não
   aciona hardware, não roda ciclo e não recebe argumento livre além do pacote, validado contra
   o catálogo.
5. **Sem LLM por ciclo.** O chat lê o que já foi observado; a execução periódica não chama LLM
   (regra da etapa 3).

## Formato da observação (proposta)

```json
{
  "package_id": "thermal-guardian-human",
  "package_version": "0.1.0",
  "deployment_revision": 7,
  "cycle_id": "…",
  "finished_at": "2026-10-20T14:03:11Z",
  "adapters": "physical",
  "cycle": {"status": "ok", "code": "completed", "safe_state": "not-needed"},
  "reading": {"temperature": {"value": 27.4, "unit": "Cel"}, "humidity": {"value": 51.2, "unit": "%RH"}},
  "led": {"commanded_on": false, "confirmed": true}
}
```

`reading` e `led` ficam `null` quando o ciclo não chegou até eles (falha antes da leitura ou da
atuação). O LED reportado é o **comando confirmado pelo adaptador**, não observação física
independente (mesma separação do runbook §4).

## Entregas, em ordem

| # | Entrega | Roda no Windows? | Depende de |
|---|---|---|---|
| A | Captura no host: o broker expõe a última leitura validada e o último comando de LED confirmado; o executor grava a observação após cada ciclo | Testes unitários sim; ciclo real só em Linux | — |
| B | `GET /api/plugins/{package_id}/observation` com `age_seconds` e `stale` | Sim | A |
| C | Ferramenta `read_plugin_observation` no LLM, roteamento em `tool_selection.py`, instrução de prompt, `PROMPT_VERSION` novo | Sim (provider simulado nos testes) | B |
| D | Avaliação de prompt com casos novos ("qual a temperatura?", "liga o LED", leitura velha) | Chama LLM real; só com autorização | C |
| E | Execução periódica opt-in no owner residente (etapa 3) | Não (Linux/Pi) | A |
| F | Widget somente leitura no Device com o mesmo endpoint (etapa 5) | Sim | B |

A, B e C podem andar agora. Para a demonstração antes do scheduler (E), basta rodar ciclos pelo
CLI (`run-fake` ou o runner físico) e a observação aparece no chat.

## Comportamento esperado do assistente

- "Qual a temperatura?" → leitura, umidade e idade ("27,4 °C, 51 % de umidade, lida há 8 s pelo
  sensor físico").
- Observação velha → avisa a idade e que pode não refletir o momento atual.
- Só fakes → diz que é um ambiente simulado.
- Sem observação → explica que o plugin ainda não rodou nenhum ciclo.
- "Liga o LED" / "muda o limiar para 25 °C" → explica que o plugin decide pelo contrato aprovado e
  que mudar o comportamento exige nova versão aprovada por uma pessoa; não chama ferramenta de
  escrita (não existe).

## Testes de aceite

- A observação nunca contém campo vindo do estado do pacote.
- Ciclo com falha antes da leitura grava `reading: null` e o código do broker.
- Falha ao gravar a observação não muda o resultado do ciclo nem o journal.
- `stale` verdadeiro com observação antiga, deployment desativado ou em quarentena.
- A ferramenta não existe em nenhum caminho de escrita; pedidos de atuação não geram tool call
  de hardware (teste de roteamento + caso no golden set).

## Riscos

- **Tocar o executor do lifecycle**, que tem checkpoints e recuperação delicados. Mitigação:
  gravar a observação fora da transação, depois do `_finish`, e cobrir com os testes existentes
  de `test_package_execution*`, que só rodam em Linux.
- **Prompt:** nova ferramenta muda o comportamento do roteamento; exige `PROMPT_VERSION` novo e
  avaliação antes/depois (AGENTS.md).
