# Protocolo v0.2 — síntese e garantia de plugins IoT por LLM

> **Superado para interpretação metodológica pelo
> [`protocol-v0.3.md`](protocol-v0.3.md).** Este arquivo preserva o protocolo usado na
> segunda onda de 2026-08-20. Ele não deve ser citado como protocolo final nem como prova
> de que foi executado um SMS/RSL exaustivo.

**Versão:** `v0.2-draft`
**Última busca:** 2026-08-20
**Revisor primário:** 1
**Tipo:** mapeamento sistemático rápido orientado a engenharia de software, agentes e sistemas ciberfísicos.

## Objetivo

Testar as alegações de novidade associadas à issue #29 e identificar uma contribuição mensurável compatível com o sistema Nexus e com o prazo do TCC.

## Perguntas

- **MQ1 — Síntese:** quais artefatos LLMs já sintetizam em UI, ferramentas, IoT e sistemas embarcados?
- **MQ2 — Garantia:** quais mecanismos são usados antes da implantação e durante a execução?
- **MQ3 — Lifecycle:** quais trabalhos tratam pacote, versão, instalação, evidência, revogação, quarentena e rollback?
- **MQ4 — Continuidade:** um mesmo contrato executável já atravessa geração, validação, hardware e runtime?
- **MQ5 — Avaliação:** quais baselines, falhas e métricas devem ser herdados pelo Nexus?
- **MQ6 — Replicação:** que pergunta empírica relevante pode testar e estender os resultados dos vizinhos mais próximos no contexto físico do Nexus?

## Fontes e estratégia

Fontes previstas: ACM Digital Library, IEEE Xplore, ACL Anthology, PMLR, OpenReview, arXiv e páginas primárias de editoras. Documentação industrial entra apenas como contexto, não como estudo empírico equivalente.

A segunda onda combinou:

1. consultas reproduzíveis na API do arXiv;
2. busca dirigida em ACM, IEEE e páginas de editoras;
3. busca por frase/conceito para testar a lacuna residual;
4. snowballing dirigido a partir de AEROS, ECM Contracts, Governed Capability Evolution e ContractHIL-HLS;
5. busca de controle sem o vocabulário “LLM agent”, cobrindo Policy-as-Code, digital thread e runtime assurance;
6. auditoria do código, dos documentos canônicos e do tracker do Nexus.

## Janela

- 2023–2026 para literatura baseada em LLM;
- trabalhos anteriores apenas quando fundacionais;
- corte da segunda onda: **2026-08-20, America/Sao_Paulo**.

## Strings principais

As consultas exatas, totais e hashes estão em [`search-log.csv`](search-log.csv). As famílias semânticas foram:

1. `(LLM OR "large language model") AND (IoT OR "cyber-physical" OR embedded OR edge) AND (generation OR "code generation" OR agent)`;
2. `(LLM OR "large language model") AND (robot OR actuator OR instrumentation) AND ("code generation" OR programming OR "program synthesis")`;
3. `("LLM agent" OR "large language model agent") AND (capability OR skill OR plugin) AND (runtime OR rollback OR lifecycle OR governance)`;
4. termos de controle: `single source of truth`, `same contract`, `fault injection`, `hardware-in-the-loop`, `runtime enforcement`, `versioned capability`, `evidence chain` e `policy drift`.
5. termos de controle externo: `policy as code`, `CI/CD`, `admission control`, `runtime governance`, `smart building` e `closed-loop measurement`.

## Inclusão

- estudo primário, benchmark, protótipo avaliado ou artigo técnico com arquitetura verificável;
- cobre pelo menos duas dimensões entre síntese, UI, edge/hardware, contrato, capabilities, validação, runtime e lifecycle;
- método ou resultado descrito em detalhe suficiente para comparar com a #29;
- idioma inglês ou português;
- status de publicação registrado separadamente.

## Exclusão

- survey genérico, salvo como apoio ao snowballing;
- chat textual sem geração, ferramenta ou efeito externo;
- automação de GUI sem síntese de artefato;
- opinião sem mecanismo ou evidência, salvo como contexto explícito;
- duplicata entre preprint e versão publicada;
- trabalho cujo uso de “contract”, “embedded” ou “runtime” pertença a outro domínio sem relação operacional.

## Campos de extração

Identificador; ano; status editorial; profundidade de leitura; artefato gerado; UI; hardware real/simulado; contrato; fronteira de privilégios; validação pré-deploy; fault injection; enforcement em runtime; lifecycle; binding de evidência; benchmark; baselines; métricas; limitações; relação com o Nexus.

## Escala de veredito

- **Confirmado:** a evidência sustenta o problema, mecanismo ou decisão, sem implicar novidade.
- **Refutado como novidade:** trabalho anterior cobre diretamente a alegação.
- **Parcial:** os elementos existem, mas a interseção exata ou a avaliação proposta não foi observada.
- **Inconclusivo:** a busca atual não permite afirmar presença nem ausência.

“Não identificado” nunca deve ser reescrito como “não existe”.

## Controle de qualidade e regra de parada

- deduplicação primária por DOI ou arXiv ID;
- versões do mesmo programa de pesquisa são mantidas quando respondem a perguntas diferentes, mas não contadas como replicações independentes;
- números divergentes entre resumo e versão integral são registrados pela versão integral mais recente;
- parar o snowballing quando duas iterações consecutivas não adicionarem um vizinho que altere algum veredito;
- congelamento final exige segunda triagem independente de 20–30% e adjudicação das discordâncias.

## Limitações atuais

- um único revisor realizou esta onda;
- ACM/IEEE foram consultadas pela busca web e páginas primárias, sem exportação autenticada completa;
- parte dos estudos de agosto de 2026 foi avaliada por resumo por ser muito recente;
- a série AEROS é um conjunto de preprints do mesmo grupo, majoritariamente avaliado em simulação;
- a conclusão serve para decisão de escopo, não para alegar exaustividade bibliométrica.
