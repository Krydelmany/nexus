# Plano de recuperação — alinhar experimento e Relatório Técnico

**Criado em 2026-10-17.** Plano vivo: marcar os itens conforme forem concluídos e registrar
decisões na seção própria, com data. Ele organiza o trabalho e não substitui o
[pré-registro](experiments/policy-drift-preregistration.md), que continua sendo o contrato do
experimento. Em caso de conflito, o pré-registro e o código vencem.

## Por que este plano existe

O Relatório Técnico v2.3 (`Relatório Técnico_EGC-2026-09-20_v2.3.docx`, entregue) apresenta como
pergunta de pesquisa a ablação de policy drift B1×B2 no Raspberry Pi. O texto promete
resultados que ainda não existem e, ao mesmo tempo, não descreve boa parte do que já foi
implementado. Os dois lados precisam convergir: terminar o mínimo do experimento e corrigir o
relatório para refletir o estado real.

### Diagnóstico (2026-10-17)

| Promessa do relatório | Estado no repositório |
|---|---|
| Contrato canônico (PluginSpec) | Feito: `plugin_contracts/`, #23 fechada |
| Mediador de capacidades | Feito: `capability_broker/`. A #24 segue aberta só pela medição no Pi |
| Thermal Guardian no Pi com DHT22 + LED | Parcial: bancada de 2026-09-18 com **DHT11 stand-in** e LED real ([runbook §8](experiments/thermal-guardian-pi-runbook.md)); DHT22 montado e lido em 2026-11-08 (§9.1); no mesmo dia, nominal e benchmark com o DHT22 real e safe state/falhas de pacote de novo (sensor injetado por software, LED real) (§9.2) |
| Testes com divergências planejadas | Parcial: 9 operadores e [matriz de desenvolvimento](experiments/matrix-development-2026-09-18.md) em emulação, que não é o holdout |
| Comparar B1×B2 (false accepts, efeitos indevidos, recuperação, latência, CPU/RAM) | Não feito: sem piloto, limiares, holdout nem taxas causais. CPU/RAM não são medidos por nenhum script |
| "Plugins criados por LLM" (problema de pesquisa) | Só o pacote humano existe. O candidato LLM (#27) tem apenas o [procedimento](experiments/llm-candidate-procedure.md) |
| LLM "orquestra plugins de sensores" (objetivo geral) | Não existe caminho chat → pacote. O pacote roda por scripts/CLI e o Desktop só exibe o catálogo |
| Cap. 5.1: 35 cenários, 99,0%, 1.480→945 tokens, Tabela 2 | Origem não encontrada no repo. O `golden_set.json` tem 80 casos e não tem divisão calibração/cego |

O relatório **não descreve**, e deveria descrever: o lifecycle de pacotes (C1–C5), o broker, as
matrizes físicas de safe-state (10/10) e de falhas de pacote (5/5), o overhead medido no Pi, o
roteador TypeSafe, o failover de providers e o modelo/versão de prompt atuais.

## Regras durante a recuperação

- Nada de número por conveniência: todo valor do relatório aponta para um artefato versionado.
- Resultados negativos e nulos entram no relatório. Resultado nulo é válido pelo pré-registro.
- Qualquer mudança de protocolo vira emenda datada no pré-registro **antes** do holdout.
- Dados de desenvolvimento ou bancada são rotulados como tal e nunca apresentados como holdout.
- Recurso de produto novo (scheduler, chat → plugin, gadget mode) fica fora do caminho crítico.

## Decisões

| ID | Decisão | Estado |
|---|---|---|
| D1 | Candidato LLM (#27): gerar um candidato congelado ou cortar por emenda | **Gerar** (2026-10-17), via OpenCode Go. O L recebe o PluginSpec congelado e gera só o backend ([emenda no procedimento](experiments/llm-candidate-procedure.md)). Se reprovar após 2 reparos, o resultado negativo entra no relatório; RQ1 não depende de L |
| D2 | Sensor do estudo | **DHT22 de 4 pernas, sem módulo**, com pull-up externo de 10 kΩ. Montado e lido no Pi em 2026-11-08 ([runbook §9.1](experiments/thermal-guardian-pi-runbook.md)) |
| D3 | Prazo da versão corrigida do relatório e da defesa | Aberta (o relatório cita banca em dezembro de 2026) |
| D4 | Origem dos números do Cap. 5.1 | **Regenerados** (2026-10-21): os números vêm de [`conversation-eval.md`](experiments/conversation-eval.md). O teste cego do relatório é o da 4.0.0 (77,8%); a 4.1.0 (97,1%) entra como desempenho após ajuste. Aplicado na v2.5 do relatório; 15 cegos novos ficam como melhoria |
| D5 | Divisão do trabalho (hardware/experimento × texto) | Aberta |

## Fases

Ordem pensada para não ficar parado esperando o sensor: o relatório e o software avançam
enquanto o DHT22 não chega.

### Fase 0 — Organização (agora)

- [x] Diagnóstico código × relatório (este documento)
- [ ] Pedir de volta a versão atual do relatório (orientadora/coordenação) e confirmar qual arquivo vale
- [ ] Ativar o Controle de Alterações no Word antes de qualquer correção
- [ ] Fechar D1, D3, D4 e D5

### Fase 1 — Relatório: correções que não dependem de dados novos

Executada com o Claude do Word (prompts em duas partes). Aceite: alterações revisadas
uma a uma no Controle de Alterações.

- [ ] **Forma:** referência "Capítulo 3" → 4 (2.2.3.2), título vazio da 3.6, "Sintática" na lista de siglas, folha de rosto, citações ABNT, campos de sumário e listas
- [ ] **Atualizações factuais:** modelo padrão `gemini-3.8-flash` (fallback 3.5), multi-provider com failover, System Prompt 3.19.2, ambiente do Pi (Debian 13, kernel 6.18, Python 3.13.5)
- [ ] **Cap. 1:** problema e objetivos alinhados ao recorte real (pacote humano como baseline, L como candidato congelado conforme D1, LLM não orquestra o pacote físico)
- [ ] **3.6:** 9 operadores, B3 opcional, etapas fakes → piloto → holdout → confirmação física
- [ ] **Cap. 4:** nova seção sobre PluginSpec, broker, lifecycle e execução isolada
- [ ] **5.2:** resultados preliminares (matriz de desenvolvimento e bancada física), rotulados
- [ ] **5.3, Conclusão e Resumo:** limitações e afirmações compatíveis com o estado atual
- [ ] **5.1:** comentários nos números sem origem (resolver por D4)

### Fase 2 — Software antes do sensor chegar

- [x] Leitor DHT22 pelo driver IIO do kernel (`dtoverlay=dht11`), selecionado por `--sensor dht11|dht22` nos dois scripts físicos; DHT11 mantido como bancada (`scripts/physical_backends.py`, [runbook §9](experiments/thermal-guardian-pi-runbook.md))
- [x] Medição de **CPU e RAM** com `psutil` (`scripts/resource_usage.py`), gravada em `resource_usage` no JSON do runner físico e do benchmark
- [x] Testes determinísticos sem hardware (`tests/test_physical_backends.py`, `tests/test_synthesize_llm_candidate.py`)
- [x] Gerador do candidato L com no máximo 2 reparos e proveniência (`scripts/synthesize_llm_candidate.py`)
- [x] Rodar a síntese do L com a chave do OpenCode Go, revisar e congelar (D1 = gerar). Feito no WSL em 2026-10-18; L congelado com hash `de91d018…` ([registro](experiments/llm-candidate-procedure.md))
- [x] Validar o leitor DHT22 no Pi (2026-11-08): `dht11@4` no boot, ~30 °C / 68 %RH, cerca de metade das tentativas em `EIO` ([runbook §9.1](experiments/thermal-guardian-pi-runbook.md))

### Fase 3 — Hardware com DHT22 (quando o sensor chegar)

Montagem feita em 2026-11-08 ([runbook §9.1](experiments/thermal-guardian-pi-runbook.md)): DATA em GPIO4 (pino 7), 3,3 V no pino 1, GND pelo trilho − (pinos 9 e 20), 10 kΩ entre VCC e DATA, e LED em GPIO17 (pino 11).
Passo a passo, preparação antes do sensor e Fases 4 a 6: [plano do DHT22](experiments/dht22-phase-plan.md).
O Core do Pi também usa o GPIO17 (plugins do LED): desligá-lo antes de cada ensaio.

- [x] Registrar Pi, OS, kernel, Python, libs, pinos e hashes (runbook §2; feito em 2026-11-08, [§9.2](experiments/thermal-guardian-pi-runbook.md))
- [x] Repetir o runbook §8.2 (nominal), §8.3 (safe-state), §8.4 (falhas de pacote) e §8.5 (benchmark fake × físico) com o **DHT22** (2026-11-08: nominal ok nas duas decisões, 10/10, 5/5; o sensor falha em ~70 % das tentativas no benchmark). Nos §8.3 e §8.4 o sensor é injetado por software; o DHT22 real só entra no §8.2 e no §8.5
- [x] Observação independente do LED com **foto ou vídeo** (`led_physically_observed`): um vídeo por bloco em 2026-11-08, fora do repositório
- [x] Registrar resultados no runbook com data e SHA (`53cb0c4`, §9.2)

### Fase 4 — Piloto e emenda pré-holdout

- [ ] Piloto no Pi: variância de timing, overhead e CPU/RAM
- [ ] Preencher o checklist de congelamento do pré-registro: limiares de H3 (false block material), H4 (overhead), prazo de safe state, repetições físicas, subconjunto físico e método de observação
- [ ] Publicar a emenda datada com valores e justificativas

### Fase 5 — Holdout e análise

- [ ] Congelar SHA, pacotes (H e, se houver, L), specs, operadores, seeds e scripts
- [ ] Matriz B1×B2 completa com fakes (fonte primária, Etapa 1/3 do pré-registro), com pares auditados
- [ ] Confirmação física no Pi (Etapa 4): nominal, unidade, off-by-one, stale/TTL, NaN, timeout, rate limit e uma falha com safe state
- [ ] `analyze_assurance_trials.py --require-pairs`: tabelas por operador, discordâncias pareadas, análise qualitativa de cada false accept/block
- [ ] Documento de resultados em `docs/experiments/` com dados brutos preservados

### Fase 6 — Relatório final

- [ ] Substituir os resultados preliminares do 5.2 pelos do holdout
- [ ] Conclusão sobre H1–H4 limitada ao que os dados sustentam
- [ ] Revisar o Resumo, o 5.3, os trabalhos futuros, o sumário e as listas
- [ ] Conferir cada número do relatório contra seu artefato

## Fora do caminho crítico

Vira trabalho futuro ou entra só se sobrar tempo, sem atrasar as fases 2 a 6:

- scheduler de pacotes no lifespan do app e leitura do DHT22 em widget do Device;
- geração e atualização de plugins pelo chat (etapa 7 do [plano de plugins](experiments/plugin-next-steps.md));
- USB Gadget Mode com CDC-NCM (o ensaio usa SSH pela rede local);
- novas features de UI no Desktop e no Device.

## Registro de progresso

| Data | O que mudou |
|---|---|
| 2026-10-17 | Plano criado; DHT22 em compra; prompts de correção do relatório (Fase 1) preparados |
| 2026-10-17 | Relatório v2.4 gerado (reparo do sumário e padronização pelo modelo da instituição). D1 = gerar via OpenCode Go. Fase 2 em software: leitor DHT22 (IIO), CPU/RAM, gerador do L e testes; falta executar no Pi |
| 2026-10-18 | Ambiente Linux no PC (WSL2, Ubuntu, Python 3.14.4). Testes do runtime de pacotes passam no Linux (88/88). Ensaio da matriz de desenvolvimento (B1×B2, 9 operadores + nominal, fakes, `3597586` + mudanças locais) reproduziu a de 2026-09-18 célula por célula: 5 `suite_passed`, 9 `suite_failed`, 6 `contract_rejected`, 10/10 pares. LF fixado para `reference_packages/` no `.gitattributes` (CRLF do Windows mudava o SHA-256 do pacote). Suíte completa no Linux: 1569 ok, 2 falhas em `test_package_control.py`, causadas pelo Python ≥ 3.13 (o Pi usa 3.13.5): o `asyncio` apagava o `control.sock` ao fechar, contra o desenho de `close_endpoint`. Corrigido com `cleanup_socket=False`; testes `test_package_*` passam (517 ok). Gerador do L: limite de espera de 600 s por chamada e registro de `aborted-provider-error` |
| 2026-10-18 | Síntese de L: a 1ª execução (`runs/2026-10-18`) foi descartada porque o redutor de fatos deixava os reparos às cegas (corrigido e testado). A 2ª (`runs/2026-10-18b`, `deepseek-v4.1-flash`) passou com 1 reparo, 44/44 em B1 e B2. Revisada e **congelada** por aprovação humana: `de91d018…` |
| 2026-10-18 | Ensaio da matriz de desenvolvimento com L, rodado depois do congelamento: resultado **idêntico ao de H em todas as 20 células** (5/9/6, 10/10 pares). É ensaio, não holdout |
| 2026-10-19 | D4 (números do 5.1): avaliação nova de 35 cenários (20 calibração + 15 cegos, Tabela 1) congelada por hash antes de mudar o chat. Antes 82,9% (cegos 66,7%); Conversa Principal 4.0.0 90,5% (cegos 77,8%, medida cega); final 97,1% com cegos já vistos. Tokens e tempo reais em [`experiments/conversation-eval.md`](experiments/conversation-eval.md); os 945 tokens e ~1,1 s do relatório não se reproduzem. Falta decidir: usar a 4.0.0 ou um conjunto cego novo da dupla |
| 2026-11-08 | Relatório v2.6 auditado contra o repositório: números dos Caps. 5.1 e 5.2 conferem. v2.7 gerada com 25 correções no Controle de Alterações: CSP do iframe (4.1.1 e 5.1.4), ensaio da matriz com L (5.2.2), exemplo do `http_monitor_create`, aprovações automáticas no método do 3.4, frases que afirmavam demais e forma. Numeração dos Tiers do `SECURITY_TIERS.md` alinhada à do relatório (1 nativo, 2 curado, 3 código da IA) |
| 2026-11-08 | DHT22 de 4 pernas montado na protoboard e lido no Pi pelo driver IIO (`dht11@4`, overlay fixo no `config.txt`): ~30 °C / 68 %RH, cerca de metade das tentativas em `EIO`. Os ensaios do §8 com o DHT22 continuam pendentes |
| 2026-11-08 | Relatório v2.8 e v2.9 (`~/Desktop/Relatorio/`): resultados do DHT22 no 5.2.3, Tabela 6, CPU/RAM descritivos; a v2.9 corrige a v2.8, que dizia que os 15 casos de falha usaram o DHT22 (o sensor é injetado por software). 5.2 = exploratório; holdout como trabalho futuro até decidir |
