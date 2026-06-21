> ⚠️ **DOCUMENTO DE IDEIAS / EXPLORAÇÃO** — gerado em sessão de brainstorm (2026-03-24).
> NÃO reflete o estado atual do código nem decisões batidas pela dupla. Este roadmap
> **não está sendo seguido** — é um plano explorado em uma sessão, mantido só como referência.
> Fonte de verdade: `docs/TCC_OVERVIEW.md` e `CLAUDE.md` (ver `docs/README.md`).

# Nexus — Roadmap Acadêmico e Sprint Plan
> TCC Engenharia da Computação · Defesa: 2026 (a definir) · Tempo disponível: ~8 meses

---

## 1. Diagnóstico Honesto da Stack Atual

### Python vs Node.js — Veredito Final

Esta seção responde diretamente a questão levantada após comparação com o ecossistema Elgato/Corsair.

**A crítica recebida continha erros factuais sobre o código existente:**

| Afirmação | Realidade no código |
|---|---|
| "hot reload via importlib é gambiarra" | Falso — uvicorn `--reload` funciona nativamente, sem hack |
| "mistura LLM com runtime" | Falso — `llm.py`, `runtime.py`, `chat_service.py` e `plugins/` já são layers independentes |
| "Python ruim para I/O concorrente" | Irrelevante na escala do projeto — asyncio + uvicorn não têm gargalo real |
| "ninguém quer escrever plugins em Python" | Irrelevante — vocês escrevem todos os plugins, não há ecossistema externo |

**Por que Node.js híbrido seria um erro para este projeto:**

1. **Hardware no Pi exige Python de qualquer forma.** RPi.GPIO, adafruit-circuitpython-dht (DHT22), e SMTC polling são Python-first. Se o backend roda no Pi, Python estará lá inevitavelmente.

2. **IPC entre processos Python + Node adiciona latência e complexidade sem ganho visível.** O usuário final não percebe a diferença. A banca não pergunta "por que não usou Node?". Pergunta "por que usou LLM?" — e isso Python responde melhor.

3. **Gemini Python SDK é o mais maduro.** Function Calling, streaming, grounding — tudo documentado e testado em Python primeiro.

4. **O que você realmente ganharia com Node.js** (TypeScript end-to-end, npm ecosystem de plugins) pode ser obtido sem migrar: JSON manifest por plugin resolve a narrativa de extensibilidade, e `shared-types` já compartilha os tipos TypeScript entre frontend e backend via contrato.

**Conclusão:** Manter Python. Melhorar o design interno. Isso será documentado como decisão arquitetural consciente na monografia — o que é mais maduro academicamente do que migrar sem justificativa técnica.

---

### O que está sólido e não deve ser tocado

- Separação em layers: `llm.py` → `chat_service.py` → `plugins/` → `runtime.py`
- Sistema de métricas com JSON Lines (`metrics.jsonl`) — já acumulando dados
- `layout_store.py` com atomic write + backup automático
- `layout_ops.py` com `register_plugins()` dinâmico (a crítica de "hardcoded" era sobre versão antiga)
- `working_layout` como buffer two-phase antes do auto-approve

### O que tem design ruim (não limitação do Python, escolha ruim)

**Problema 1 — Global dicts em `layout_ops.py`**
```python
# Populados em startup, lidos em qualquer lugar — dificulta testes
SINGLETON_NAMESPACES: set[str] = set()
WIDGET_TYPE_TO_PLUGIN: dict[str, str] = {}
```
Fix: mover para `NexusContext.singleton_namespaces` e `NexusContext.widget_type_map`.

**Problema 2 — Identity check para change detection em `runtime.py`**
```python
if new_state is not widget:  # Verifica identidade Python, não valor
    changed = True
```
Plugin precisa retornar exatamente o mesmo objeto para sinalizar "sem mudança". Fácil de quebrar acidentalmente. Fix: comparação de valor `new_state != widget`.

**Problema 3 — Sem rollback em multi-function-call**
Se o LLM gera 3 function calls e a segunda falha, a primeira já modificou `working_layout`. Para o `AiDynamicPlugin` isso será crítico. Fix: snapshot antes de cada FC, restaurar em erro.

**Problema 4 — Validação de widget depois da execução**
`validate_widget()` é chamado após `plugin.execute()`. Plugin pode retornar widget inválido que passa pelo layout. Fix: validar antes de inserir.

---

## 2. Features — Análise Completa e Priorização

### Tier 1 — Diferencial Acadêmico (definem o TCC)

#### AiDynamicPlugin (Issue #6) ⭐ Principal diferencial
**O que é:** Quando nenhum plugin existente resolve o pedido do usuário, o LLM gera código Python em runtime. O código passa por validação AST, revisão humana obrigatória no desktop, e executa em sandbox com timeout de 3s.

**Por que é o diferencial:** Nenhum Stream Deck, Xeneon Edge, ou produto existente faz isso. É o único sistema de widget configurável por linguagem natural que também se auto-estende via metaprogramação. Vira capítulo inteiro na monografia.

**Dependência:** Issue #13 (layout capacity) precisa estar pronto antes.

**Stack necessária:**
- `ast_sandbox.py`: AST parser com whitelist de imports, blacklist de calls, limite de linhas
- `AiDynamicPlugin`: plugin padrão com `ai_dynamic_create` tool schema
- `PluginReviewModal`: componente React no desktop com syntax highlighting + análise AST
- `on_tick` com `asyncio.wait_for(timeout=3)`
- Fase 2 (após aprovação básica): catálogo em `dynamic_plugins/catalog.json`

**Segurança (3 camadas, já planejadas):**
1. AST análise estática (rejeita padrões perigosos em tempo de compilação)
2. Timeout de 3s via `asyncio.wait_for` (rejeita loops infinitos)
3. Modal de revisão humana obrigatória (AI propõe, humano aprova)

---

#### Sensores físicos no Pi (Issues #18, #19, #20) ⭐ Argumento de hardware real

**Por que são essenciais:** Sem sensores físicos, o Pi é apenas uma tela bonita. Com sensores, o sistema justifica o argumento de edge computing com dados reais.

| Sensor | Issue | Custo | Impacto |
|---|---|---|---|
| Botões GPIO + potenciômetro | #20 | ~R$30 | Input físico sem LLM (Fast Path <300ms) |
| DHT22 (temp/umidade) | #19 | ~R$15 | Dado local vs. API remota (comparação na monografia) |
| PIR (presença) | #18 | ~R$8 | Tela inteligente + contexto ambiental no prompt |

**Argumento para a banca:**
> "O Pi detecta presença via PIR e injeta `user_present=true` no contexto do LLM antes de cada call. O LLM toma decisões diferentes quando sabe que o usuário está presente. Isso é IoT com raciocínio contextual real — não apenas exibição de widgets."

**Ação imediata:** Comprar hardware. Total estimado: ~R$55 em componentes. **Sem hardware em mãos, as sprints de sensor ficam bloqueadas.**

---

#### Offline Fallback no Pi (Issue #21) — Edge computing comprovado

**O que resolve:** Hoje, se o backend cai, o Pi vira tela preta. Com fallback:
- Último layout carregado do `localStorage` ou JSON local
- Timers continuam decrementando no frontend quando `connected === false`
- Widgets de API mostram "Último dado: HH:MM" em vez de tentar atualizar
- Reconnect sincroniza estado (backend é source of truth)

**Argumento para a banca:** "O dispositivo é autônomo. Não depende de conectividade contínua para funcionar."

---

### Tier 2 — Features com valor real para a demo

#### Smart Profiles — detecta app em foco, troca layout
Não está em issue, mas vale implementar. O Stream Deck faz isso e é apontado como feature valiosa nas reviews.

**Implementação:**
```python
# plugins/app_watcher.py — usa psutil (já na stack)
# Monitora processo de janela ativa via psutil.process_iter()
# Quando app muda → emite 'profile_switch' com nome do app
# Backend troca current_layout para o perfil associado ao app
```
**Por que fazer:** "O sistema detecta que o usuário abriu o VS Code e automaticamente reconfigurou o layout para o perfil de desenvolvimento." Isso é automação contextual real. Nenhum produto Corsair/Elgato usa LLM para isso.

**Custo:** 3-4 dias. Impacto na demo: alto.

---

#### Multi-step planning + sugestões proativas (Issue #17)
O backend **já suporta** múltiplas function calls num único request. O que falta é ativar isso no prompt e documentar.

**O que adicionar ao system prompt:**
```
MULTI-STEP PLANNING: Para pedidos complexos, você PODE chamar várias tools numa única
resposta. Exemplo: "Monta dashboard de crypto" → cria Bitcoin + Ethereum + reorganiza grid.
Quando fizer, explique o plano no text_response antes de executar.

PROACTIVE SUGGESTIONS: Após executar uma ação, analise o layout atual. Se identificar
uma combinação genuinamente útil que o usuário não pediu, sugira em uma frase.
Não sugira sempre. Apenas quando for realmente relevante.
```

**Custo:** 1 dia de trabalho. Multi-step já funciona, só precisa ativar e testar.

---

#### SSE Streaming (Issue #10)
Resposta progressiva caractere por caractere. Faz o sistema parecer mais vivo na demo.

Implementação: endpoint `/api/chat/stream` com FastAPI `StreamingResponse` + `generate_content_stream()` do Gemini. Frontend usa `EventSource`.

**Custo:** 2-3 dias. Impacto visual na demo: alto.

---

#### Comparação Multi-LLM — dado acadêmico valioso (não está nas issues)
Vocês já têm o sistema de métricas coletando `t_llm_ms`, `tokens_in`, `tokens_out`. Adicionar suporte a um segundo LLM (Ollama local, gratuito) permite rodar o mesmo conjunto de prompts nos dois e produzir:

- Tabela de latência: Gemini Cloud (1.5–4s) vs Ollama local (0.3–2s dependendo do modelo)
- Taxa de sucesso de Function Calling por LLM
- Custo de tokens por operação

**Por que Ollama e não OpenAI/Claude:** Gratuito, roda localmente no Pi ou no PC, sem quota, sem custo. Modelos como `llama3.1` ou `qwen2.5` suportam Function Calling.

**Impacto na monografia:** Transforma o TCC de "implementamos um sistema" para "avaliamos comparativamente múltiplos LLMs em IoT". Rigor acadêmico com dados reais.

**Custo:** 3-4 dias para adapter + 1 semana para coleta de dados.

---

### Tier 3 — Bom ter, não crítico

| Feature | Issue | Custo | Observação |
|---|---|---|---|
| Animações de entrada de widgets | #9 | 1 dia | Impacto visual na demo |
| NotificationPlugin com TTL | #12 | 2 dias | Útil para alertas de threshold |
| Chart widget com histórico | #11 | 3 dias | Complementa HttpMonitor |
| Tauri migration | #14 | 1 semana | Decidido: só se sobrar tempo |
| Layout capacity decisions | #13 | 2 dias | **Bloqueador do AiDynamic** — fazer antes |

---

### O que não fazer

| Item | Por quê não |
|---|---|
| Migrar backend para Node.js | Ganho teórico, custo real de meses. Hardware do Pi exige Python de qualquer forma |
| Process isolation com Docker/seccomp para AiDynamic | Over-engineering. AST + timeout + revisão humana é suficiente para TCC |
| Google Search Grounding como principal fonte de APIs | Latência, custo de quota, não-determinismo. APIs verificadas no prompt são mais confiáveis para demo |
| Múltiplos backends (separar LLM process de runtime) | Adiciona IPC sem ganho perceptível na escala do projeto |

---

## 3. Sprint Plan

**Formato:** Sprints de 2 semanas. Início: Abril 2026. Defesa: 2026 (a definir).
**Total disponível:** ~36 semanas → 18 sprints possíveis. Usando 10 sprints (~20 semanas), deixando 16 semanas de buffer para imprevistos, monografia e preparação da defesa.

---

### Sprint 1 (Semanas 1-2) — Fundação e Bloqueadores
**Objetivo:** Resolver os design problems internos e desbloquear o AiDynamicPlugin.

| Tarefa | Prioridade | Arquivo(s) |
|---|---|---|
| Global dicts → NexusContext | Alta | `nexus_context.py`, `layout_ops.py`, `runtime.py` |
| Identity check → comparação de valor | Alta | `runtime.py` |
| Rollback em multi-FC | Alta | `chat_service.py` |
| Validação de widget antes de inserir | Média | `chat_service.py`, `widget_models.py` |
| Issue #13: layout capacity no system prompt | **Bloqueador #6** | `prompts/system_prompt.py`, `chat_service.py` |
| Verificar métricas coletando todos os event types | Crítico | `metrics.py`, `api_routes.py` |

**Critério de saída:** Layout capacity no prompt testado em 3 cenários, métricas ativas, testes passando.

---

### Sprint 2 (Semanas 3-4) — AutomationPlugin
**Objetivo:** Feature com maior impacto imediato na demo. "Cria um botão que abre o VSCode" precisa funcionar — é a primeira coisa que qualquer pessoa vai pedir ao ver o sistema.

| Tarefa | Arquivo(s) |
|---|---|
| `SystemScanner`: descobre apps instalados via `winreg`/`/usr/share/applications` | `plugins/automation/scanner.py` |
| `AutomationPlugin` com actions `launch_app`, `open_url`, `run_script` | `plugins/automation/plugin.py` |
| Allowlist editável via LLM: `automation_allowlist.json` | `services/nexus-core/automation_allowlist.json` |
| Tool schema: LLM pode criar botão com `automation.launch_app` | `plugins/automation/plugin.py` |
| Meta-tool `automation_scan_apps` injeta apps descobertos no prompt | `llm.py` |
| Métricas: `user_action` com `source: "automation"` | `plugins/automation/plugin.py` |
| Testes: 3 cenários (abrir app, abrir URL, script simples) | `tests/test_automation.py` |

**Critério de saída:** "Cria um botão que abre o VS Code" → LLM cria widget botão → usuário aperta → VS Code abre.

---

### Sprint 3 (Semanas 5-6) — AiDynamicPlugin Core
**Objetivo:** Construir o coração do diferencial acadêmico.

| Tarefa | Arquivo(s) |
|---|---|
| `ast_sandbox.py` completo com todos os checks | `services/nexus-core/ast_sandbox.py` |
| 10 testes unitários do sandbox (5 safe, 5 malicious) | `tests/test_ast_sandbox.py` |
| `AiDynamicPlugin` com tool schema `ai_dynamic_create` | `plugins/ai_dynamic.py` |
| Execução com `asyncio.wait_for(timeout=3)` | `plugins/ai_dynamic.py` |
| Métricas: `dynamic_plugin_generated`, `ast_violation` | `plugins/ai_dynamic.py` |
| 3 exemplos funcionando (countdown, conversão, cálculo de data) | Testes manuais |

**Critério de saída:** Fluxo completo backend funcionando. LLM gera código, AST valida, resultado correto.

---

### Sprint 4 (Semanas 7-8) — AiDynamicPlugin Frontend + on_tick
**Objetivo:** Fechar o ciclo completo end-to-end com UX.

| Tarefa | Arquivo(s) |
|---|---|
| `PluginReviewModal` no Desktop com syntax highlighting | `apps/desktop/src/components/` |
| Exibição da análise AST no modal (✅/❌ por check) | `apps/desktop/src/components/` |
| `on_tick` para widgets dinâmicos com refresh configurável | `plugins/ai_dynamic.py` |
| Métricas: `dynamic_plugin_approved`, `dynamic_plugin_rejected` | `plugins/ai_dynamic.py` |
| Catálogo em `dynamic_plugins/catalog.json` (Fase 2) | `services/nexus-core/dynamic_plugins/` |
| Instruções no system prompt para o LLM | `prompts/system_prompt.py` |

**Critério de saída:** Demo completa — usuário pede widget custom, modal aparece, aprova, widget vai pro Pi com on_tick.

---

### Sprint 4 (Semanas 7-8) — LLM Como Agente + Streaming
**Objetivo:** Transformar o LLM de "router de comandos" para agente com iniciativa.

| Tarefa | Arquivo(s) |
|---|---|
| Multi-step planning ativado no system prompt | `prompts/system_prompt.py` |
| 3+ cenários testados (ex: "cria dashboard de crypto") | Documentação de testes |
| Sugestões proativas no system prompt + testadas | `prompts/system_prompt.py` |
| Métricas: `suggestion_made: true/false` por LLM call | `api_routes.py` |
| Issue #17 Phase 3: conflict reasoning documentado | `prompts/system_prompt.py` |
| Issue #10: SSE streaming (`/api/chat/stream`) | `api_routes.py`, `llm.py` |
| Frontend SSE consumer + atualização progressiva | `apps/desktop/src/hooks/useChatService.ts` |

**Critério de saída:** LLM sugere complementos sem ser pedido em pelo menos 3 cenários. Streaming funcionando no desktop.

---

### Sprint 5 (Semanas 9-10) — Smart Profiles + Polish UX
**Objetivo:** Feature de alto impacto na demo + polish visual.

| Tarefa | Arquivo(s) |
|---|---|
| `AppWatcherPlugin`: detecta app em foco via psutil | `plugins/app_watcher.py` |
| Sistema de perfis: `profiles.json` com layouts por app | `services/nexus-core/profiles.py` |
| API: `GET/POST /api/profiles` para gerenciar perfis | `api_routes.py` |
| LLM pode criar/editar perfis via linguagem natural | `prompts/system_prompt.py`, `llm.py` |
| Issue #9: animações de entrada de widgets no Device | `apps/device/src/index.css` |
| Issue #12: NotificationPlugin com TTL | `plugins/notification.py` |

**Critério de saída:** "Abre o VS Code → Pi troca para perfil de dev automaticamente" funcionando ao vivo.

---

### Sprint 6 (Semanas 11-12) — Hardware: Setup + Sensores
**Pré-requisito:** Hardware adquirido (Pi + sensores). **Comprar nos primeiros meses.**

| Tarefa | Arquivo(s) |
|---|---|
| Issue #20: leitura de botões GPIO com debounce | `apps/device/src/gpio_reader.py` (novo processo Pi) |
| Potenciômetro via MCP3008 (SPI) | `apps/device/src/gpio_reader.py` |
| Socket.IO events `gpio_button_press`, `gpio_knob_change` | `socket_handlers.py` |
| Mapeamento padrão de botões (play/pause, mute) | `services/nexus-core/button_mapping.json` |
| LLM remapeia botões via linguagem natural | `prompts/system_prompt.py`, meta-tool `configure_gpio` |
| Issue #19: DHT22 plugin (`TemperatureSensorPlugin`) | `plugins/temperature_sensor.py` |
| Issue #18: PIR plugin (`PresenceSensorPlugin`) | `plugins/presence_sensor.py` |
| Presença injetada no contexto do LLM | `prompts/system_prompt.py` (seção ENVIRONMENT) |

**Critério de saída:** Botão físico executa play/pause. DHT22 aparece como widget no Pi. PIR acende/apaga tela.

---

### Sprint 7 (Semanas 13-14) — Offline Fallback + Multi-LLM
**Objetivo:** Edge computing funcional + dados para a monografia.

| Tarefa | Arquivo(s) |
|---|---|
| Issue #21: cache de layout no localStorage do Device | `apps/device/src/hooks/useDeviceController.ts` |
| Timer decrement local quando `connected === false` | `apps/device/src/components/widgets/TimerWidget.tsx` |
| Widgets de API com dado stale + timestamp | `apps/device/src/components/widgets/` |
| Status bar "Offline — modo local" | `apps/device/src/components/layout/DeviceScreen.tsx` |
| Reconexão sincroniza estado com backend | `socket_handlers.py`, `useDeviceController.ts` |
| Adapter para Ollama local (`llm_ollama.py`) | `services/nexus-core/llm_ollama.py` |
| 20 prompts padronizados para comparação de LLMs | `scripts/llm_benchmark.py` |
| Coleta de métricas: latência, sucesso, tokens por LLM | `metrics.py`, `api_routes.py` |

**Critério de saída:** Pi funciona 5 minutos sem backend. Benchmark rodando e gerando dados comparativos.

---

### Sprint 8 (Semanas 15-16) — Chart Widget + Issue #11
**Objetivo:** Fechar features de dados históricos.

| Tarefa | Arquivo(s) |
|---|---|
| Tipo `chart` em `shared-types` | `packages/shared-types/src/index.ts` |
| HttpMonitor acumula `_history: list` no widget | `plugins/http_monitor.py` |
| `ChartWidget` em React (canvas ou SVG simples) | `apps/device/src/components/widgets/ChartWidget.tsx` |
| Threshold + NotificationPlugin integrados | `plugins/http_monitor.py`, `plugins/notification.py` |
| Análise de métricas: script gera gráficos para monografia | `scripts/analyze_metrics.py` |

---

### Sprint 9-10 (Semanas 17-20) — Defesa
**Objetivo:** Zero bugs no demo. Monografia. Preparação da apresentação.

| Tarefa |
|---|
| Bug fixes e otimizações de performance |
| 5 scripts de demo pré-testados e documentados |
| Geração de todos os gráficos das métricas |
| Monografia: capítulos de Implementação e Resultados |
| Apresentação: slides com os 3 pilares acadêmicos |
| Teste de stress do AiDynamicPlugin (10+ widgets dinâmicos simultâneos) |

---

## 4. Os 3 Pilares Acadêmicos da Defesa

### Pilar 1: Extensibilidade Emergente (AiDynamic)
> "O sistema cria novos widgets em runtime via linguagem natural, sem deployment. Isso é metaprogramação guiada por LLM com sandboxing AST."

Referências acadêmicas: CIBER (arXiv 2602.19547), AgentBay (arXiv 2512.04367) — já mapeados em `debate-orientadores.md`.

### Pilar 2: Consciência Física (Sensores + Edge)
> "Sensores físicos injetam estado ambiental no contexto do LLM. O sistema raciocina com dados do ambiente real. O Pi opera offline com lógica local."

Dado na monografia: latência de resposta a GPIO (<300ms) vs. latência do LLM (1.5–4s). Dois caminhos de processamento documentados.

### Pilar 3: Avaliação Comparativa de LLMs (Multi-LLM)
> "Benchmarkamos Gemini 2.5 Flash vs. Llama 3.1 local (Ollama) nos mesmos 20 prompts. Resultados: latência, taxa de Function Calling correto, tokens gastos."

Isso transforma o TCC de "projeto funcional" para "estudo empírico".

---

## 5. Resposta Pronta para a Banca

**"Por que Raspberry Pi e não servidor na nuvem?"**
> "O Pi processa dados de sensores físicos localmente — o DHT22 lê a temperatura ambiente em milissegundos, o PIR detecta presença sem round-trip de rede. Além disso, o dispositivo mantém operação local quando o backend está indisponível. Um servidor na nuvem não tem acesso a esses sensores físicos e não opera offline."

**"Por que Python e não Node.js como o Stream Deck usa?"**
> "RPi.GPIO, adafruit-circuitpython-dht e o Gemini Python SDK — as três bibliotecas centrais do sistema — são Python-first. Introduzir Node.js criaria um segundo runtime para o mesmo processo de I/O, sem ganho de performance perceptível na escala do projeto. A decisão foi consciente, não por desconhecimento."

**"Mas o Stream Deck já existe. Qual é o diferencial?"**
> "O Galleon 100 SD custa R$1.800 e exige configuração manual de cada botão. O Nexus roda em hardware de R$400 e é configurado por linguagem natural. Mas o diferencial real é o AiDynamic: quando o usuário pede algo que nenhum plugin resolve, o sistema gera o widget em runtime. Nenhum produto Elgato ou Corsair faz isso."

---

## 6. Riscos e Mitigações

| Risco | Probabilidade | Mitigação |
|---|---|---|
| Hardware atrasado / sem sensores para demo | Alta (ainda não comprado) | **Comprar nas próximas 2 semanas** |
| AiDynamic crash durante a defesa | Média | Pre-testar 5 cenários, não improvisar ao vivo |
| Gemini rate limit no dia da defesa | Média | Cache de últimas respostas + fallback Ollama |
| Dados de métricas insuficientes | Alta se não coletar agora | Ligar coleta hoje, não deixar para depois |
| Scope creep em features novas | Alta | Roadmap acima é o limite — nova feature = nova sprint |

---

## 7. Ação Imediata (Esta Semana)

1. **Comprar hardware** — Pi + DHT22 (~R$15) + PIR HC-SR501 (~R$8) + botões + MCP3008 + protoboard. Total estimado: ~R$400 (Pi incluso) ou ~R$55 se Pi já tiver.
2. **Verificar coleta de métricas** — confirmar que `logs/metrics.jsonl` está crescendo com todos os event types. Esses dados precisam de semanas para valer graficamente.
3. **Sprint 1** — Começar com os design fixes internos (global dicts, identity check, rollback) antes de qualquer feature nova.
4. **Issue #13** — Layout capacity no system prompt é bloqueador direto do AiDynamic. Resolver primeiro.
