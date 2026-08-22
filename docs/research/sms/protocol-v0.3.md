# Protocolo v0.3 — mapeamento rápido dirigido da issue #29

**Versão:** `v0.3-scope-freeze`
**Data de corte:** 2026-08-21
**Status:** congelado para orientar a implementação; corpus ainda atualizável para o texto final
**Tipo:** mapeamento rápido dirigido, estruturado e não exaustivo

## Declaração metodológica

Este trabalho apoia uma decisão de escopo do TCC. Ele **não constitui uma revisão
sistemática da literatura nem um systematic mapping study completo**. Em particular, não
há universo integral de candidatos e exclusões preservado para todas as bases, dupla
triagem humana ou exports reproduzíveis de ACM e IEEE.

O protocolo v0.2 registra como a segunda onda foi executada. Esta versão v0.3 congela a
interpretação permitida após as auditorias metodológica, adversarial e técnica. A mudança
de pergunta é exploratória e pós-busca: a literatura ajudou a gerar a hipótese de policy
drift; somente o experimento poderá testá-la.

## Objetivo

1. testar alegações amplas de novidade associadas à issue #29;
2. identificar antecedentes que limitem essas alegações;
3. derivar uma pergunta empírica pequena e falsificável para o Nexus;
4. herdar baselines, falhas, métricas e ameaças à validade dos vizinhos mais próximos.

## Perguntas do mapeamento

- **MQ1 — Artefato:** quais UIs, ferramentas, skills ou programas IoT são sintetizados por LLM?
- **MQ2 — Garantia:** quais controles são aplicados antes e durante a execução?
- **MQ3 — Lifecycle:** quais trabalhos tratam pacote, versão, instalação, binding, revogação ou rollback?
- **MQ4 — Fonte única:** onde uma política ou contrato é reutilizado entre etapas, e com qual evidência?
- **MQ5 — Hardware:** o estudo executa sensores/atuadores físicos, apenas backend de borda ou simulação?
- **MQ6 — Avaliação:** quais comparações causais, operadores de falha e métricas são transferíveis ao Nexus?

MQ6 originou a pergunta experimental registrada em
[`../../experiments/policy-drift-preregistration.md`](../../experiments/policy-drift-preregistration.md).
Ela não é tratada como uma lacuna confirmada de forma exaustiva.

## Busca efetivamente realizada

A evidência combina:

1. três consultas reproduzíveis na API do arXiv, incluindo dois conjuntos completos ou
   limitados aos primeiros 100 resultados;
2. descoberta web dirigida por título, frase e conceito;
3. snowballing dirigido a partir dos vizinhos mais próximos;
4. busca de controles fora do vocabulário de agentes LLM, incluindo Policy-as-Code,
   contratos compartilhados, runtime governance e policy drift;
5. verificação dos estudos decisivos em páginas oficiais do arXiv, editoras ou proceedings.

As consultas e seus limites estão em [`search-log.csv`](search-log.csv). ACM, IEEE, ACL,
PMLR e OpenReview foram fontes de descoberta ou verificação, mas **não foram pesquisadas
como bases completas com exports auditáveis equivalentes**. Não se deve inferir recall ou
cobertura bibliométrica a partir deste corpus.

## Janela e recorte

- 2023–2026 para trabalhos centrados em LLM;
- trabalhos anteriores apenas como fundamento ou controle por snowballing;
- inglês ou português;
- corte operacional em 2026-08-21, America/Sao_Paulo.

## Critérios de inclusão

- estudo primário, benchmark, protótipo avaliado ou proposta arquitetural diretamente relevante;
- cobre ao menos duas dimensões entre síntese, UI, edge/hardware, contrato, capabilities,
  validação, runtime e lifecycle;
- possui informação suficiente para limitar uma alegação ou orientar o experimento;
- status editorial e profundidade de leitura registrados separadamente.

Propostas sem avaliação podem entrar como `context`, nunca como confirmação empírica.

## Critérios de exclusão

- chat textual sem artefato, ferramenta ou efeito externo;
- automação de GUI sem relação operacional com a pergunta;
- uso de “contract”, “embedded” ou “runtime” em outro sentido;
- duplicata de uma versão já representada;
- opinião sem mecanismo verificável, salvo quando explicitamente classificada como contexto.

## Níveis de evidência

- **Texto integral dirigido:** seções de método, avaliação e limitações verificadas.
- **Resumo + trecho dirigido:** resumo verificado e partes específicas do texto consultadas.
- **Resumo:** candidato provisório; não sustenta sozinho números ou conclusões detalhadas.
- **Documentação:** controle industrial/conceitual; não equivale a estudo empírico.

Os trabalhos que sustentam a decisão devem constar em
[`decisive-evidence.csv`](decisive-evidence.csv), com versão, resultados, limitações e
localizador verificável. O [`wave-2-corpus.csv`](wave-2-corpus.csv) continua sendo um
catálogo de descoberta/triagem, não a matriz completa de extração.

## Regra de interpretação

- **Confirmado:** a evidência sustenta um problema, mecanismo ou escolha de avaliação.
- **Refutado como novidade:** existe antecedente direto suficiente para proibir alegação de prioridade.
- **Parcial:** há sobreposição, mas o contexto ou a avaliação diferem.
- **Não identificado:** nenhuma correspondência foi localizada neste protocolo; não significa inexistência.

A interseção de uma lista muito específica de componentes não constitui, por si só,
novidade científica.

## Conclusões permitidas

- a novidade arquitetural ampla do Nexus Guard foi refutada;
- política compartilhada, contratos, gates, skills versionadas, hardware LLM, rollback e
  auditoria têm antecedentes;
- não foi identificado neste corpus um experimento com a mesma combinação operacional da
  ablação B1/B2 do Nexus em Raspberry Pi físico;
- a contribuição proposta é uma replicação/extensão causal e física, não a invenção dos mecanismos.

Formulação obrigatória para ausência:

> Não identificamos, no corpus e protocolo registrados, avaliação da ablação específica proposta.

## Controle de qualidade

- DOI, arXiv ID, versão e status devem ser registrados;
- números decisivos exigem texto integral e localizador de seção/tabela/página;
- artigos do mesmo programa de pesquisa não contam como replicações independentes;
- proposta, simulação, backend de borda e atuação física devem permanecer separados;
- divergências entre resumo e versão integral são resolvidas pela versão integral citada;
- auditorias por agentes são apoio adversarial, não segunda revisão humana independente.

## Gates distintos

### Para iniciar a implementação

- pergunta causal e escopo congelados;
- trabalhos decisivos extraídos;
- condições, falhas, oráculos e métricas pré-especificados;
- #32 concluída antes do piloto.

### Para chamar o capítulo de SMS/RSL

Seriam ainda necessários exports por base, universo de candidatos e exclusões,
deduplicação rastreável, segunda triagem humana e adjudicação. Esses itens permanecem sob
decisão do autor e da orientação e **não bloqueiam a implementação**.

## Artefatos normativos

- [`wave-2-assessment.md`](wave-2-assessment.md): síntese e limites das alegações;
- [`decisive-evidence.csv`](decisive-evidence.csv): evidência que sustenta a decisão;
- [`../../experiments/policy-drift-preregistration.md`](../../experiments/policy-drift-preregistration.md): desenho experimental;
- [`../../TCC_NORTH_STAR.md`](../../TCC_NORTH_STAR.md): fonte ativa do escopo do TCC.
