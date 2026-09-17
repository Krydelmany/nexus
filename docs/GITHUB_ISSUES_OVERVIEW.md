# Issues do Nexus — mapa do recorte experimental

**Atualizado em 2026-09-08.** Snapshot do checkpoint C4, construído sobre o C3/PR #37 e o
refinamento #33–#35/PR #36. Código e contratos executáveis determinam o que funciona; os status no GitHub
podem mudar depois desta data. O histórico anterior permanece no Git.

**Adendo local de 2026-09-13 (#25):** A1/A2.1/A2.2 chegaram ao checkpoint `39babbc`,
com [Assurance Linux aprovada](https://github.com/Krydelmany/nexus/actions/runs/34657715433).
A3 acrescenta comandos de versão online e consulta durável; esse diff ainda exige
revisão/publicação e CI próprias. Não representa merge, fechamento de issue ou C5
completo. Próximo bloco após A3: administração humana online (Entrega B), depois
scheduler/budgets, lifespan e ensaio integrado. Contrato e limites:
[administração local C5](experiments/c5-local-admin-next.md).

**Adendo de 2026-09-17 (C5 integrado):** o catálogo/API (observacional) e a
aprovação/retirada online entraram na `main` pelos PRs #39–#42 (merge `494dec9`), com a
CI `assurance` verde em cada revisão. Isso conclui o bloco C5 da #25. O próximo bloco
funcional é **#19-B** (adapters físicos DHT22/LED no Pi); #26 (apresentação) e a
preparação do #27 (procedimento/lacunas) podem andar em paralelo.

## Sequência ativa

**Planejamento conferido em 2026-09-14:** A3 e `stage`/`assess` online têm implementação
local posterior ao checkpoint acima. O PR #39 continua aberto e sua CI cobre outro
SHA. `review --online` foi acrescentado e validado localmente; próxima unidade:
aprovação/retirada e conclusão da concorrência das avaliações. Sequência, gates e critérios completos no
[plano de continuação C5](experiments/c5-execution-plan-2026-09-14.md).

`#32 → #23 → #24/#30/#19-A → #25 → #19-B → #27 → #28`

O bloco C5 da #25 **foi concluído** (PRs #39–#42). O próximo passo funcional é a
**confirmação física do #19-B**; enquanto os sensores não chegam, #26 (apresentação) e a
preparação do #27 seguem em paralelo. #33/#34 apoiam a reprodução e devem estar
verificadas antes da coleta. #31 é trabalho futuro e #29 é pesquisa paralela.

| Issue | Estado observado / entrega | Próximo passo e dependência |
|---|---|---|
| [#32](https://github.com/Krydelmany/nexus/issues/32) | Fechada: telemetria v1 | Preservar taxonomia e auditabilidade; #33 complementa os trials |
| [#23](https://github.com/Krydelmany/nexus/issues/23) | Fechada: PluginSpec, B1/B2 e operadores | Manter equivalência nominal e contratos versionados |
| [#24](https://github.com/Krydelmany/nexus/issues/24) | Aberta: broker já integrado aos grants/estados C3–C5; falta a medição no Pi | Validar recuperação idempotente e medir overhead p50/p95 no Pi (#19-B/#28); provider remoto fica fora |
| [#30](https://github.com/Krydelmany/nexus/issues/30) | Fechada: runner assurance/runtime, oráculos e manifesto | #33 registra também rejeições pré-suíte; instalação ainda depende de #25 |
| [#19](https://github.com/Krydelmany/nexus/issues/19) | Aberta: pacote humano e base fake existem (A); hardware (B) pendente (sem sensores à mão) | Gate integrado #25 concluído; falta ligar DHT22/LED e validar safe state, timing e overhead no Pi quando os sensores chegarem |
| [#25](https://github.com/Krydelmany/nexus/issues/25) | C1–C5 concluídos: armazenamento, aprovação, execução/recuperação, catálogo/API e online (PRs #39–#42, `494dec9`) | Rodar o fluxo completo no ensaio físico; não reabrir escopo de C5 |
| [#27](https://github.com/Krydelmany/nexus/issues/27) | Bloqueada pelo fluxo manual validado | Gerar uma vez, revisar e congelar um candidato; registrar origem/custo; reusar sem LLM |
| [#28](https://github.com/Krydelmany/nexus/issues/28) | Protocolo existe; coleta principal pendente | Matriz pareada, piloto, emenda quantitativa e holdout congelado; separar erros do harness |
| [#33](https://github.com/Krydelmany/nexus/issues/33) | Fechada; conferido em 2026-09-14 | Preservar rejeições, proveniência e auditoria de cobertura/pares na integração C5 |
| [#34](https://github.com/Krydelmany/nexus/issues/34) | Fechada; conferido em 2026-09-14 | Exigir schemas/testes e resultado real do Actions para cada nova revisão |
| [#35](https://github.com/Krydelmany/nexus/issues/35) | Fechada; conferido em 2026-09-14 | Manter mapa, documentação e tracker alinhados aos próximos checkpoints |
| [#26](https://github.com/Krydelmany/nexus/issues/26) | Apresentação, fora do caminho crítico | #25 concluído; usar componentes existentes para versão/evidência/estado; sem novo renderer genérico |
| [#29](https://github.com/Krydelmany/nexus/issues/29) | Pesquisa paralela | Autor/orientação definem profundidade final; mapeamento dirigido não é RSL exaustiva |
| [#31](https://github.com/Krydelmany/nexus/issues/31) | Trabalho futuro | PC Agent, rede e providers remotos não são dependências do experimento local |

## O que não pode ser confundido

- `draft` em C2 significa armazenamento, não aprovação ou instalação ativa.
- Passar assurance produz evidência; C3 exige uma decisão explícita sobre a revisão exata para emitir grants.
- C4 separa a aprovação do pacote da seleção ativa; apenas o host de execução revalida e abre sessões. `recovering` bloqueia execução.
- As 44 observações da suíte local não são 44 unidades experimentais independentes.
- A etapa runtime fake também roda após falha de assurance para diagnóstico; não prova
  efeito após admissão real no produto.
- ACK do adapter não prova observação física independente do LED.
- B3 é opcional. Ausência de binding completo deve limitar as alegações de tampering.

## Fontes de decisão

- [North Star](TCC_NORTH_STAR.md): pergunta e cortes de escopo.
- [Pré-registro](experiments/policy-drift-preregistration.md): hipóteses, unidade
  experimental, emendas e critérios antes do holdout.
- [Runner](experiments/assurance-runner-v0.1.md): comportamento executável e limitações.
- [Lifecycle](experiments/package-lifecycle-v0.1.md): C1–C5 integrados (PRs #36–#42).
- [Refinamento #25](https://github.com/Krydelmany/nexus/issues/25#issuecomment-5576724562):
  como integrar evidência, grants, execução e recuperação.
- [Refinamento #28](https://github.com/Krydelmany/nexus/issues/28#issuecomment-5576724410):
  denominadores, classificação, cobertura e congelamento.

As propostas amplas nos corpos antigos das issues foram preservadas para contexto.
O bloco de escopo atual no topo e o pré-registro indicam o que vale para o TCC.
