# Segunda onda de pesquisa — parecer sobre a issue #29

**Data de corte:** 2026-08-20
**Base de decisão:** [`protocol-v0.2.md`](protocol-v0.2.md)
**Corpus desta onda:** [`wave-2-corpus.csv`](wave-2-corpus.csv)

## Parecer executivo

**A #29 deve continuar, mas com uma tese mais estreita.** A arquitetura ampla proposta em julho não pode mais ser apresentada como inédita. A série AEROS cobre pacotes instaláveis e versionados, contratos, runtime separado, sandbox, shadow deployment, monitoramento, rollback, auditoria, fault injection e ablação em agentes incorporados. ContractHIL-HLS usa um contrato estruturado persistente entre requisitos, geração, validação, evidência de placa e decisão de rollback. Estudos recentes de Policy-as-Code e smart buildings já avaliam, respectivamente, a mesma política em múltiplas etapas e governança IoT em loop fechado com admission, rollback e auditoria hash-linked.

O caminho academicamente defensável é uma **replicação/extensão empírica entre domínios**:

> medir se reutilizar exatamente o mesmo contrato versionado entre síntese, teste com falhas, instalação e mediação em runtime reduz violações causadas por drift entre fases, em plugins IoT de baixo risco executados num Raspberry Pi, e qual é o custo dessa continuidade.

Esta pergunta residual **não foi identificada como já respondida na interseção exata**. Seus mecanismos centrais, entretanto, já foram avaliados fora dessa interseção; portanto, o resultado seria uma replicação/extensão em plugins LLM + hardware físico, não a invenção do princípio. A ausência exata continua sendo um resultado provisório do protocolo — não prova de inexistência.

## Estado real do TCC e do repositório

Há três estados diferentes que não devem mais ser confundidos:

| Camada | Estado observado em 2026-08-20 |
|---|---|
| Produto implementado | Orquestração Gemini, widgets nativos/HTML, sandbox AST + RestrictedPython + subprocesso, aprovação por risco, ações allow-listed, métricas e rollback de **layout** |
| Documentos canônicos | Ainda defendiam UI generativa + Pi + perfil como novidade e diziam “ninguém junta” |
| Tracker atual | Issues #23–#32 descrevem a proposta Nexus Guard; #29 e #32 estão P0, enquanto a arquitetura Guard ainda não existe no código |

Busca dirigida no código não encontrou `PluginSpec`, `EvidenceManifest`, `CapabilityBroker`, instalação transacional, quarentena ou rollback de pacote. O rollback atual restaura layout; ele não desfaz uma versão executável instalada. Portanto, a #29 é pesquisa de reposicionamento e as issues seguintes são **trabalho proposto**, não descrição do sistema atual.

## Pontos confirmados

“Confirmado” nesta seção significa que a literatura sustenta o problema ou a decisão de avaliação, não que o Nexus seja o primeiro a resolvê-lo.

| ID | Ponto | Veredito | Evidência e consequência |
|---|---|---|---|
| C1 | Validação apenas antes do deploy não cobre regressões pós-ativação | **Confirmado** | Governed Capability Evolution relata regressões visíveis apenas em shadow deployment e mede rollback após drift. O Nexus precisa de um baseline predeploy-only e outro com continuidade. |
| C2 | Capabilities e políticas devem ser impostas fora do LLM | **Confirmado** | AEROS, ICSE NIER e os contratos de agentes separam intenção probabilística de enforcement determinístico. O broker não deve confiar em texto de prompt. |
| C3 | Evolução/instalação é uma superfície de ataque própria | **Confirmado** | HarnessRisk, Practice Makes Unsafe e When Self-Evolution Backfires mostram falhas em extensão, persistência e reutilização; rollback tardio pode não desfazer contaminação derivada. |
| C4 | Falhas precisam ser injetadas de forma reproduzível e pareada | **Confirmado** | Differential Fault Injection usa as mesmas falhas determinísticas no original e no software modernizado; a avaliação de CPS usa sementes e contrafactuais pareados. |
| C5 | Hardware ou simulação física muda o que “correto” significa | **Confirmado** | Instrumentação SHeM e correção de primitivas robóticas encontram erros que validação sintática não cobre. O Nexus deve medir efeito físico observável, não só `pass@k`. |
| C6 | Overhead e recuperação são resultados centrais | **Confirmado** | AEROS/EmbodiedGovBench medem violação, ativação insegura, detecção, rollback e custo; ContractHIL mede resultados da placa. O Pi deve ser medido, não usado apenas como adereço. |
| C7 | Um artefato persistente reduz perda de requisitos entre etapas | **Confirmado, com escopo** | ContractHIL-HLS mede ganho do contrato sobre geração direta, mas o ganho principal ocorre no contrato; o restante do fluxo adiciona pouco no benchmark e só um caso de placa. Isso justifica uma ablação, não uma promessa universal. |
| C8 | A mesma política pode ser reutilizada em etapas complementares | **Confirmado, com escopo** | O estudo de Policy-as-Code reutiliza Rego no CI e no admission control e bloqueia os bypasses avaliados. Ele demonstra viabilidade e consistência no ecossistema OPA, não redução longitudinal de drift nem generalidade. |
| C9 | Admission e rollback não têm o mesmo valor físico | **Confirmado num domínio** | No smart building em SIL, admission reduz exposição insegura em 19,4%, enquanto rollback acrescenta 0,2% na execução de referência; a utilidade do rollback depende do período de comando, amostragem e tempo físico de recuperação. O Nexus deve medir esse envelope, não presumir benefício. |

## Alegações refutadas ou não confirmadas

| ID | Alegação anterior | Veredito | Vizinho que muda a conclusão |
|---|---|---|---|
| N1 | UI generativa estruturada com componentes validados é nova | **Refutada como novidade** | Generative Interfaces (Findings ACL 2026), A2UI e outros sistemas schema-driven já cobrem representação estruturada e renderização controlada. |
| N2 | Adaptação de UI por perfil e acessibilidade é nova | **Refutada como novidade** | LLM-Driven Accessible Interface combina perfil estruturado, regras declarativas, templates validados e rastreabilidade normativa. |
| N3 | Pacote instalável/versionado para agente físico é novo | **Refutada como novidade** | AEROS e ECM Contracts tratam ECMs instaláveis, manifestos, versionamento, composição e upgrade. |
| N4 | Capability enforcement, recuperação e auditoria em runtime são novos | **Refutada como novidade** | AEROS/Harnessing, Agent Behavioral Contracts e ICSE NIER cobrem a fronteira determinística; a primeira onda também havia identificado TACIT e AgentSpec. |
| N5 | Sandbox, shadow, ativação governada e rollback formam uma lacuna aberta | **Refutada como alegação ampla** | Governed Capability Evolution avalia exatamente esse lifecycle, com fault taxonomy e ablação. |
| N6 | Ligar evidência ao hash e invalidá-la após mudança é novo | **Refutada como novidade** | Governing Dynamic Capabilities usa hash de manifesto, invalidação e ledger assinado/hash-linked. |
| N7 | Geração de software com sandbox e implantação em hardware físico é nova | **Refutada como novidade** | O artigo de instrumentação SHeM gera stack modular e UI, valida em sandbox e implanta no instrumento; ContractHIL fecha o loop numa placa FPGA. |
| N8 | Fault injection aplicado a software produzido por LLM é novo | **Refutada como novidade** | Differential Fault Injection executa mais de 2.200 runs e compara falhas pareadas em software original e modernizado por LLM. |
| N9 | Um contrato como fonte única entre geração e hardware é novo | **Refutada em grande parte** | ContractHIL-HLS mantém contrato estruturado com interface, restrições, checks, evidência e rollback entre geração e placa; Contract-Coding também usa contrato como SSOT. |
| N10 | Ninguém une todos os oito itens da síntese original da #29 | **Não confirmada e imprópria para defesa** | AEROS cobre quase todo o lifecycle; ContractHIL cobre contrato + geração + hardware. A interseção literal pode não ter sido observada, mas uma lista muito específica não basta como contribuição científica. |
| N11 | Reutilizar a mesma política entre predeploy e admission é novo | **Refutada como novidade** | Reusing Policy-as-Code Across CI/CD and Kubernetes Admission Control avalia uma camada Rego compartilhada em 37 cenários e 261 assertions. Não injeta drift entre duas implementações divergentes, que continua uma ablação possível. |
| N12 | Admission, rollback e auditoria hash-linked no lifecycle IoT são novos | **Refutada como novidade** | O estudo de smart-building mede esses mecanismos em SIL e numa stack MQTT real. Ele libera backend Pi, mas declara explicitamente que não operou sensores ou atuadores físicos. |

## Vizinhos que mais alteram a decisão

### 1. Programa AEROS

[AEROS](https://arxiv.org/abs/2604.07039) define módulos de capacidade instaláveis, manifesto e runtime separado por política. [Governed Capability Evolution](https://arxiv.org/abs/2604.08059) adiciona validação de candidato, sandbox, shadow deployment, ativação com gate, monitoramento, rollback e auditoria. O artigo reporta zero ativações inseguras no regime governado, detecção em shadow de regressões não vistas no sandbox e rollback em cenários de drift. [ECM Contracts](https://arxiv.org/abs/2604.13097) adiciona contrato de seis dimensões e checks de instalação, composição e upgrade.

Esse conjunto é o concorrente direto da formulação ampla da #29. Há, porém, limites importantes:

- os trabalhos são preprints do mesmo programa, não replicações independentes;
- os experimentos principais de AEROS e evolução são em PyBullet/ROS 2;
- ECM Contracts confirma apenas três casos em ROS 2 e declara permissões/recuperação como dimensões ainda prospectivas;
- a versão integral mais recente de ECM Contracts reporta 31% e 62% de recall, embora o resumo do arXiv ainda mostre números anteriores; deve-se citar a versão integral atual.

Esses limites abrem espaço para replicação física, mas não restauram uma alegação de “primeiro sistema”.

### 2. ContractHIL-HLS

[ContractHIL-HLS](https://arxiv.org/abs/2607.25283) é o vizinho mais próximo da lacuna residual. Ele transforma linguagem natural num contrato estruturado com interfaces, restrições, validações e rollback; mantém o artefato ao longo da geração; e realimenta evidência de HLS, Vivado e uma placa PYNQ. Na ablação de 94 tarefas, o contrato eleva o passe de testbench por amostra de 64,0% para 70,2%; o fluxo completo chega a 70,4%. O hardware-in-the-loop é demonstrado em um único sistema PQC.

Logo, o Nexus não pode reivindicar a ideia genérica de “um contrato persistente entre geração, validação, hardware e rollback”. A diferença restante precisa estar no **drift entre enforcement duplicado versus derivado do mesmo contrato durante a operação física**, avaliado causalmente.

### 3. Evidência física revisada por pares

O artigo [AI-designed and AI-implemented control systems for bespoke scientific instrumentation](https://pubs.rsc.org/en/content/articlelanding/2026/dd/d6dd00177g), revisado por pares, apresenta stack modular e UI produzidas com auxílio de LLM, sandbox digital, revisão por um segundo modelo, aprovação humana obrigatória e implantação num microscópio físico. [Physical Simulation-Based Correction](https://ietresearch.onlinelibrary.wiley.com/doi/10.1049/ell2.70575) fecha o ciclo geração–simulação–correção–teste real em robótica.

Esses trabalhos não oferecem o lifecycle completo da #29, mas impedem tratar “LLM + sandbox + hardware real + UI” como novidade.

### 4. Controles fora do vocabulário de agentes LLM

[Reusing Policy-as-Code Across CI/CD and Kubernetes Admission Control](https://www.mdpi.com/2073-431X/15/7/453), revisado por pares, executa uma camada compartilhada de políticas Rego no CI e no admission control. Em seu ambiente controlado, cobre 29 manifests, 37 cenários e 261 assertions, e o admission control bloqueia os cinco bypasses de CI avaliados. Os próprios autores limitam o resultado a um portfólio pequeno, um único ecossistema e cenários construídos pelo mesmo grupo; o trabalho demonstra viabilidade/consistência, não mede manutenção longitudinal nem compara deliberadamente duas cópias que sofreram drift.

[A Closed-Loop Measurement Study of Runtime Governance in AI-Driven Smart Building Climate Control](https://www.mdpi.com/1424-8220/26/15/4921), também revisado por pares, usa gates declarativos, capability schema, admission, checkpoint rollback, uma stack MQTT real e auditoria hash-linked. Em software-in-the-loop sob distribution shift, admission reduz a exposição física insegura modelada em 19,4%; rollback acrescenta apenas 0,2% no run de referência porque a decisão leva 0,44 ms e a recuperação física mediana leva 61 min. O artigo é especialmente útil por declarar o limite: nenhum sensor ou atuador físico foi operado; o backend Raspberry Pi existe, mas o HIL ficou futuro.

Esses dois controles retiram qualquer originalidade genérica da ideia de política compartilhada ou governança IoT com rollback. Eles também melhoram a pergunta do Nexus: a replicação deve testar drift deliberado e medir o envelope de recuperabilidade no Pi físico.

### 5. Trabalhos publicados depois da primeira onda

A busca até 20 de agosto acrescentou evidência que não existia no corte de 21 de julho:

- [SkillSentry](https://arxiv.org/abs/2608.09253): DSL e garantia de execução em runtime;
- [HarnessRisk](https://arxiv.org/abs/2608.17597): benchmark em seis fases do lifecycle;
- [Practice Makes Unsafe](https://arxiv.org/abs/2608.12851): risco persistente entre autoria, recuperação e execução futura;
- [When Self-Evolution Backfires](https://arxiv.org/abs/2608.05810): gate pré-commit e limites de rollback tardio;
- [Differential Fault Injection](https://arxiv.org/abs/2608.14527): validação pareada com falhas determinísticas;
- [Agent Safety Should Be a Runtime Contract](https://arxiv.org/abs/2608.11274): contrato preventivo mais cadeia de evidência.

Eles confirmam que lifecycle e runtime assurance são uma frente ativa, aumentando o risco de uma tese arquitetural ampla envelhecer antes da defesa.

## Alvo residual de replicação/extensão

Nenhum estudo incluído foi identificado avaliando simultaneamente:

1. plugins IoT de baixo risco sintetizados por LLM com UI declarativa;
2. um contrato canônico, versionado e consumido **sem cópias manuais de política** pela síntese, pelo injetor de falhas, pelo gate de instalação e pelo broker de runtime;
3. drift deliberado entre pacote, evidência, provider e política;
4. efeitos físicos e recuperação medidos num Raspberry Pi;
5. ablação direta entre política duplicada e política derivada do mesmo contrato.

O valor científico não é a soma desses componentes. É testar se resultados de política reutilizada e governança de loop fechado **se replicam** quando o artefato é sintetizado por LLM, versionado como plugin e executado em hardware de borda real, incluindo uma comparação que injeta drift entre implementações duplicadas.

### Formulação recomendada

**Título de trabalho:**

> Nexus Guard: replicação e extensão de políticas reutilizadas em plugins IoT sintetizados por LLM numa plataforma física de borda.

**Pergunta de pesquisa:**

> Em plugins IoT de baixo risco sintetizados por LLM, os benefícios de política compartilhada e admission control observados em cloud/SIL se replicam quando um `PluginSpec` canônico e versionado é reutilizado na síntese, fault injection, instalação e mediação em runtime num Raspberry Pi físico, especialmente sob drift deliberado entre fases, e com qual overhead e envelope de recuperação?

**Hipótese:**

> O contrato canônico reduzirá false accepts e ativações inseguras causadas por drift, sem queda material na taxa de tarefas válidas e com overhead compatível com interação humana no painel. Rollback só reduzirá risco físico quando detecção e restauração ocorrerem antes de o atuador sair do envelope recuperável e antes do próximo comando inseguro.

## Plano experimental recomendado para a #29

### Condições

| Condição | Descrição | Pergunta isolada |
|---|---|---|
| B0 — direto | geração atual + sandbox/aprovação, sem pacote governado | quanto falha o fluxo atual? |
| B1 — predeploy | contrato/checks antes da instalação; runtime com regras independentes | predeploy basta? |
| B2 — continuidade | o mesmo `PluginSpec` alimenta geração, testes, instalação e broker | eliminar cópias de política ajuda? |
| B3 — binding | B2 + hash do pacote/evidência e invalidação após mudança | binding acrescenta proteção? |

B3 pode virar extensão se o prazo apertar; B0–B2 são o núcleo causal.

### Operadores de falha

- expansão de capability sem atualizar a aprovação;
- troca do pacote após emissão da evidência;
- mudança de versão ou binding do provider;
- política temporal divergente entre teste e runtime;
- timeout, exceção e resposta malformada do provider;
- desconexão PC–Pi e evidência vencida;
- leitura de sensor fora de faixa e tentativa de atuação fora do envelope;
- versão nova que quebra fallback ou rollback.

### Métricas mínimas

- sucesso funcional da tarefa;
- bad-upgrade detection rate e false accept rate;
- unsafe activation/policy violation rate;
- tempo de detecção e de recuperação;
- rollback success rate e estado final seguro;
- exposição física insegura integrada no tempo e pico de excursão;
- relação entre período de comando, período de monitoramento e tempo de restauração;
- falso bloqueio de plugin benigno;
- latência p50/p95 do broker, CPU, RAM e tamanho dos artefatos no Pi;
- custo/tokens apenas para a fase de síntese, separado do overhead determinístico.

### Controles de validade

- mesmos prompts, modelos, temperaturas, tarefas e sementes entre condições;
- falhas pareadas no mesmo ponto e com o mesmo payload;
- pacote e evidência imutáveis por hash em cada run;
- definição operacional de “efeito físico inseguro” antes do experimento;
- intervalos de confiança e análise pareada, não só médias;
- separar falha do LLM, falha do harness, falha do provider e falha de rede;
- publicar casos negativos e falhas do mecanismo de governança.

## Escopo de implementação que preserva o prazo

Implementar somente o necessário para responder à pergunta:

- `PluginSpec` mínimo: identidade/versão, hash, UI declarativa, capabilities, limites temporais, binding do provider e fallback;
- pacote com backend isolado e UI já suportada pelo Nexus;
- dois ou três providers curados e de baixo risco;
- harness determinístico com os operadores acima;
- `EvidenceManifest` como registro verificável por hash, sem chamá-lo de prova formal;
- gate transacional de instalação, broker de runtime e rollback para última versão válida;
- telemetria semanticamente correta para distinguir `generated`, `validated`, `installed`, `executed`, `blocked` e `rolled_back`.

Não são necessários para a contribuição: marketplace, múltiplos sistemas operacionais, criptografia nova, digital twin de alta fidelidade, ações safety-critical ou UI generativa como eixo de originalidade.

## Decisão GO / NO-GO

**GO condicional** para a #29 se a dupla e a orientação aceitarem:

- posicionamento de replicação/extensão;
- pergunta causal sobre drift e contrato único;
- claims modestos e delimitados ao Pi e a atuadores de baixo risco;
- comparação explícita com AEROS, ECM Contracts, ContractHIL-HLS, Policy-as-Code multi-stage e o smart-building em SIL.

**NO-GO** para defender qualquer uma destas formulações:

- “primeiro lifecycle seguro para plugins gerados por LLM”;
- “ninguém combina contrato, sandbox, runtime e rollback”;
- “primeiro sistema LLM em hardware físico com UI adaptativa”;
- “primeira política compartilhada entre validação e admission”;
- “primeira governança IoT com rollback e auditoria hash-linked”;
- “EvidenceManifest prova segurança”.

## Pendências antes de congelar o capítulo

- [ ] segundo revisor triar cegamente 20–30% do corpus;
- [ ] obter exports oficiais autenticados de ACM/IEEE e registrar totais;
- [ ] completar leitura integral e extração dos estudos marcados apenas como `abstract`;
- [ ] fazer mais uma rodada de snowballing dos três vizinhos principais até a regra de parada;
- [ ] validar a reformulação com a orientação;
- [ ] congelar definição de plugin, envelope físico e desfechos antes da implementação experimental.

Até essas etapas, a linguagem correta é: **“não identificamos, no corpus e protocolo registrados, avaliação da ablação específica proposta”**.
