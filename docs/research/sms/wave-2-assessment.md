# Parecer consolidado da issue #29

**Data de corte:** 2026-08-21
**Protocolo ativo:** [`protocol-v0.3.md`](protocol-v0.3.md)
**Corpus:** [`wave-2-corpus.csv`](wave-2-corpus.csv)
**Extração decisiva:** [`decisive-evidence.csv`](decisive-evidence.csv)
**Experimento:** [`../../experiments/policy-drift-preregistration.md`](../../experiments/policy-drift-preregistration.md)

## Parecer executivo

**GO para implementação reduzida.** A novidade arquitetural ampla foi refutada. O Nexus
não deve reivindicar primeiro lifecycle seguro, primeira política compartilhada, primeiro
contrato persistente, primeiro plugin/skill governado, primeira governança IoT com
rollback ou primeira integração LLM + hardware físico.

Também já existe um análogo causal de implementações duplicadas versus fonte
compartilhada: Metric Aggregation Divergence mede divergência entre caminhos de métrica e
um callable único em outro domínio. Portanto, nem a ideia genérica da ablação B1×B2 é
nova.

A contribuição defensável é uma **replicação/extensão causal e física**:

> avaliar, no mesmo plugin IoT sintetizado por LLM, se políticas derivadas de um
> `PluginSpec` canônico reduzem false accepts e efeitos indevidos sob policy drift,
> comparadas a cópias independentes inicialmente equivalentes, e medir overhead e
> recuperação num Raspberry Pi com DHT22 e LED.

Não foi identificada, neste protocolo não exaustivo, avaliação dessa ablação específica
em enforcement de plugins IoT sintetizados por LLM com runtime no Raspberry Pi e desfecho
físico. Isso não prova inexistência.

## Status metodológico

O material é um **mapeamento rápido dirigido, estruturado e não exaustivo**. Não é SMS ou
RSL completa porque não preserva o universo integral de candidatos/exclusões de todas as
bases, não possui exports equivalentes de ACM/IEEE e não recebeu dupla triagem humana.

As auditorias por agentes servem como crítica adversarial e verificação dirigida. Elas
não equivalem a um segundo revisor humano independente.

O corpus gerou a hipótese de policy drift de forma exploratória. A evidência científica
principal virá do experimento pré-especificado, não da alegação de uma lacuna bibliográfica
exaustiva.

## Estado do Nexus no baseline auditado

Baseline: commit `2639030`.

| Camada | Estado |
|---|---|
| Produto atual | Gemini, plugins estáticos, widgets nativos/HTML, AST + RestrictedPython + subprocesso, aprovação humana, ações allow-listed, métricas e rollback de layout |
| Nexus Guard | Não implementado |
| Ausências centrais | `PluginSpec`, projeções B1/B2, broker, pacote instalável, `EvidenceManifest`, rollback executável e adapters DHT22/LED |

O rollback atual restaura layout; não restaura pacote, grants, provider ou versão de
executável. As issues #23–#30 descrevem trabalho proposto.

## Pontos confirmados

“Confirmado” significa que a literatura sustenta o problema ou o desenho, não novidade.

| ID | Ponto | Consequência para o Nexus |
|---|---|---|
| C1 | Regressões podem aparecer somente após ativação | predeploy e runtime precisam ser observados separadamente |
| C2 | Capabilities devem ser impostas fora do LLM | broker e adapters permanecem Tier 2 determinísticos |
| C3 | Evolução/instalação cria superfície própria | alteração, binding e recuperação exigem cenários explícitos |
| C4 | Falhas pareadas são necessárias para inferência causal | B1/B2 recebem mesmo pacote, payload, seed e ponto de injeção |
| C5 | Hardware altera o significado de correção | comando, confirmação do adapter e efeito físico são eventos distintos |
| C6 | Overhead e recuperação são resultados, não detalhes | medir p50/p95, CPU/RAM, detecção, safe state e estado final |
| C7 | Contrato persistente pode reduzir perda entre etapas | ContractHIL justifica ablação, mas não promessa universal |
| C8 | Política pode ser reutilizada em múltiplas etapas | Policy-as-Code demonstra viabilidade, não redução longitudinal de drift |
| C9 | Admission e rollback podem contribuir de forma muito diferente | medir envelope temporal; resultado nulo de rollback é válido |
| C10 | Implementações duplicadas podem alterar decisões | Metric Aggregation Divergence fornece o análogo causal mais próximo de B1×B2 |

## Alegações abandonadas

| ID | Alegação | Veredito e controle principal |
|---|---|---|
| N1 | UI generativa estruturada é nova | refutada por Generative Interfaces, A2UI e trabalhos schema-driven |
| N2 | adaptação por perfil/acessibilidade é nova | refutada por interfaces adaptativas baseadas em modelos/LLM |
| N3 | pacote instalável/versionado é novo | refutada por AEROS e ECM Contracts |
| N4 | manifesto + capability enforcement em skills é novo | refutada por AEROS, SkillGuard e Skills as Verifiable Artifacts |
| N5 | sandbox + shadow + gate + rollback é lacuna ampla | refutada por Governed Capability Evolution |
| N6 | binding de evidência por hash é novo | refutada por Governing Dynamic Capabilities e artefatos verificáveis |
| N7 | geração LLM + hardware físico é nova | refutada por instrumentação física, ContractHIL, Skilled AI Agents e TaskSense |
| N8 | fault injection de software LLM é novo | refutada por Differential Fault Injection |
| N9 | contrato persistente entre geração e hardware é novo | refutada em grande parte por ContractHIL-HLS |
| N10 | a interseção literal de oito itens prova novidade | imprópria; lista específica não constitui contribuição científica |
| N11 | política compartilhada entre predeploy/admission é nova | refutada pelo estudo Policy-as-Code |
| N12 | governança IoT com admission/rollback/audit é nova | refutada pelo estudo de smart building em SIL/MQTT |
| N13 | uma fonte declarativa compilada para várias camadas LLM é nova | refutada conceitualmente por Declarative Policy Compilation |
| N14 | primeira comparação causal duplicado×compartilhado | refutada genericamente por Metric Aggregation Divergence |
| N15 | LLM + capabilities estruturadas + sensores reais é novo | refutada por TaskSense |

## Vizinhos que determinam o recorte

### Programa AEROS

AEROS, Governed Capability Evolution e ECM Contracts cobrem package manifest, contrato,
runtime separado por política, sandbox, shadow, ativação, monitoramento, rollback e upgrade.
São preprints do mesmo programa, majoritariamente avaliados em PyBullet/ROS 2, e não três
replicações independentes. ECM Contracts v3 deve ser citado pelos valores integrais de 31%
e 62%; permissões e recuperação não foram validadas como as demais dimensões.

### ContractHIL-HLS

Em 94 tarefas, geração direta obtém 64,0% de testbench pass@1, contrato 70,2% e fluxo
completo 70,4%. O ganho principal está no contrato; o hardware real é um único caso PYNQ e
rollback significa aceitar/reverter revisão de design, não recuperar plugin operacional.

### Policy-as-Code e smart building

O estudo Policy-as-Code reutiliza Rego em CI e admission sobre 29 manifests, 37 cenários e
261 assertions, mas não injeta drift longitudinal. O estudo de smart building reduz
exposição insegura modelada em 19,4% com admission; rollback acrescenta cerca de 0,168%
no run de referência. Sensores/atuadores físicos não foram operados, apesar da stack MQTT
e do backend Pi disponibilizado.

### Análogo causal B1×B2

Metric Aggregation Divergence encontra 64,2% de discordância na escolha em 500 runs e 83%
de flips em 300 replicações quando etapas reimplementam a métrica. Um callable compartilhado
produz 0/100 divergências no teste correspondente, com aproximadamente 3% de overhead.
O domínio é otimização/simulação, não enforcement IoT. Ele fortalece a hipótese e elimina
qualquer prioridade genérica da ablação.

### Política multi-target e skills

Declarative Policy Compilation propõe uma DSL única compilada para gateway, orquestração,
Kubernetes e gates MCP/A2A, mas é position paper sem workload de drift. SkillGuard e Skills
as Verifiable Artifacts cobrem manifests, permissões, gates, binding e trade-offs de
utilidade/overhead em agentes software. Esses trabalhos tornam false blocks e custo
resultados obrigatórios.

### Hardware LLM

Instrumentação científica opera um microscópio físico com desenvolvimento assistido por
LLMs, sandbox e revisão humana, mas sem benchmark causal. Skilled AI Agents executa 378
instâncias tarefa×plataforma×condição em três plataformas embarcadas e mostra que skills
geradas podem ficar abaixo de skills de especialista. TaskSense avalia linguagem
estruturada e planejamento LLM sobre sensores reais, mas não cobre lifecycle de pacote,
segurança, drift ou rollback.

Resultados, versões, limitações e localizadores estão em
[`decisive-evidence.csv`](decisive-evidence.csv).

## Alvo residual

O estudo não tenta criar uma nova arquitetura universal. Ele testa, no caso
`thermal-guardian`, a transferência de resultados anteriores para esta combinação:

1. pacote IoT produzido por LLM e congelado;
2. política de permissões/limites aplicada em predeploy e runtime;
3. B1 com cópias independentes versus B2 com projeções do mesmo spec;
4. drift deliberado e pareado;
5. adapters fake determinísticos e confirmação no Raspberry Pi;
6. DHT22 + LED de baixo risco;
7. false accepts, false blocks, efeito no adapter, safe state, recuperação e overhead.

Um pacote humano equivalente separa qualidade da síntese de efeito da política.

## Formulação adotada

**Título de trabalho:**

> Avaliação causal de policy drift no ciclo de plugins IoT gerados por LLM em hardware físico.

**Pergunta:**

> Em um plugin IoT de baixo risco sintetizado por LLM, derivar as políticas de validação,
> instalação e mediação em runtime de um `PluginSpec` canônico reduz false accepts e
> efeitos indevidos sob policy drift deliberado, quando comparado a cópias independentes
> inicialmente equivalentes, e qual é o custo em overhead e recuperação no Raspberry Pi?

**Hipótese:** B2 reduzirá false accepts de drift em relação a B1 sem piora material do
caminho nominal. Resultado nulo é válido. B3 testa binding/tampering somente se couber.

## Condições

| Condição | Papel |
|---|---|
| B0 — legado | piloto/descritivo; fora da inferência causal |
| B1 — políticas duplicadas | controle causal |
| B2 — política derivada | tratamento causal |
| B3 — binding por hashes | extensão opcional pré-especificada |

B1 e B2 usam o mesmo pacote, broker, adapters, oráculos, payloads e seeds. B1 existe
somente no runner experimental; o produto normal não recebe um modo inseguro configurável.

O desenho normativo completo está no
[`pré-registro`](../../experiments/policy-drift-preregistration.md).

## Escopo de implementação

- um `PluginSpec` mínimo para `thermal-guardian`;
- um pacote humano e um candidato LLM congelado;
- `FakeDht22Adapter`/`FakeLedAdapter`, depois DHT22/LED físico;
- broker local e runner determinístico;
- policies independentes B1 e derivadores B2;
- lifecycle mínimo e B3 somente se necessário/couber;
- dataset experimental próprio e telemetria semanticamente correta da #32.

Ficam fora: marketplace, PC Agent, múltiplos SOs/LLMs/plugins, provider registry genérico,
digital twin, criptografia nova, UI generativa como claim, user study e atuação safety-critical.

## Sequência

```text
#32 → #23 → #24/#30/#19-A → #25 → #19-B → #27 → #28
```

#26 é apresentação. #31 é trabalho futuro. #29 não bloqueia a engenharia.

## Decisão GO / NO-GO

**GO para implementar o estudo reduzido**, com claims de replicação/extensão e limites ao
caso físico avaliado.

**NO-GO** para qualquer formulação de prioridade arquitetural, segurança universal,
EvidenceManifest como prova formal ou generalização do LED para sistemas safety-critical.

## Pendências metodológicas paralelas

Sob decisão do autor/orientação:

- exports completos de ACM/IEEE e outras bases;
- universo de candidatos, exclusões e duplicatas;
- leitura integral de todos os registros provisórios;
- snowballing adicional;
- segunda triagem humana e adjudicação;
- validação final do enquadramento pela orientação.

Esses itens seriam necessários para elevar o trabalho a SMS/RSL mais forte. Eles não
bloqueiam a implementação. Antes do piloto, os únicos gates são #32, oráculos/falhas
versionados e preenchimento dos detalhes de hardware/limiares no pré-registro.

Linguagem obrigatória:

> Não identificamos, no corpus e protocolo registrados, avaliação da ablação específica proposta.
