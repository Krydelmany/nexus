# Nexus — Guia Estratégico TCC 2026

> **DOCUMENTO HISTÓRICO SUPERADO — 2026-08-21:** este guia reflete a estratégia de abril
> e contém claims e roteiro incompatíveis com a segunda onda da issue #29. Não usar suas
> contribuições, fala de defesa ou plano de avaliação. Consultar
> [`TCC_NORTH_STAR.md`](TCC_NORTH_STAR.md) e
> [`experiments/policy-drift-preregistration.md`](experiments/policy-drift-preregistration.md).

> **Defesa:** 2026 (a definir) · **Entrega do relatório:** a definir  
> **Formato:** Relatório Técnico  
> **Este documento:** síntese estratégica da conversa de orientação de abril/2026.  
> Complementa `tcc.md`, `roadmap.md` e `debate-orientadores.md` — não os substitui.

---

## 1. O que o Nexus realmente é

### 1.1 O problema que ele resolve

Interfaces IoT são estáticas por natureza. Um Stream Deck tem botões fixos. Um painel de controle tem widgets configurados manualmente. Para mudar qualquer coisa, o usuário abre um software de configuração, arrasta, clica, salva. Se quiser um widget que não existe, espera o fabricante lançar.

**O Nexus resolve isso invertendo o fluxo:** o usuário descreve em linguagem natural o que quer, e o sistema monta, valida e implanta — sem o usuário tocar em nenhuma configuração.

### 1.2 As três capacidades do sistema (o que o código faz de verdade)

Ao contrário do que a documentação sugere, o Nexus não é só um "roteador de linguagem natural para plugins". Ele tem três capacidades distintas:

---

**Capacidade 1 — Orquestração via LLM**

O usuário escreve em português. O LLM (Gemini com Function Calling) interpreta a intenção e chama o plugin correto com os parâmetros corretos. O resultado é propagado via Socket.IO para o dispositivo em tempo real.

```
"Cria um Pomodoro de 30 minutos"
  → LLM chama: pomodoro_create(focus=30, short_break=5, long_break=15, sessions=4)
  → Plugin retorna widget
  → Socket.IO atualiza o device instantaneamente
```

Esta capacidade é sólida e funciona. Academicamente, precisa de justificativa de *por que LLM em vez de regex* — a resposta está na Seção 4.3.

---

**Capacidade 2 — Geração de código executável com sandbox**

Quando nenhum plugin existente resolve o pedido, o LLM gera código Python (função `generate()`) ou HTML/CSS/JS completo. O código passa por camadas de validação e isolamento antes de qualquer execução:

- **Camada AST:** `ast.parse()` + NodeVisitor analisa estaticamente o código, bloqueia imports proibidos, I/O, `exec()`, `eval()`
- **Camada RestrictedPython:** reescreve a AST e restringe capacidades em runtime (lista branca de globals)
- **Camada subprocesso:** `generate()` executa em um processo do SO separado, morto se exceder 3 s — mata loops infinitos / código CPU-bound

Depois da validação, o usuário aprova no Desktop antes de o widget aparecer no device.

```
"Quero um widget que conta dias até o carnaval"
  → Nenhum plugin existe para isso
  → LLM gera:
      from datetime import date
      def generate():
          today = date.today()
          carnaval = date(today.year + 1, 3, 1)
          return {"type": "stat", "label": "Carnaval", "value": str((carnaval-today).days), "unit": "dias"}
  → AST: aprovado (1 import permitido, sem I/O)
  → Desktop mostra modal: código + análise AST + botão Aprovar
  → Usuário aprova → widget aparece no device
```

**Esta é a capacidade mais academicamente interessante do projeto.**  
É onde a LLM é genuinamente insubstituível — nenhum `if/else` gera código novo em runtime.

---

**Capacidade 3 — Widgets HTML gerados por IA**

O LLM pode gerar HTML/CSS/JS completo que roda em iframe sandboxado no device. O HTML recebe dados do sistema via `postMessage` e pode enviar comandos de volta. Isso permite widgets completamente visuais — relógio analógico, calendário, gráfico de barras, tracker de hábitos — sem nenhum plugin Python.

```
"Cria um widget de relógio analógico roxo"
  → LLM gera HTML completo com SVG animado
  → Roda em iframe isolado (sem acesso a rede ou sistema de arquivos)
  → Usa variáveis CSS do design system do Nexus para consistência visual
```

---

### 1.3 O fluxo completo em uma imagem

```
┌─────────────────────────────────────────────────────────────────┐
│                        DESKTOP APP                              │
│  Usuário digita → Chat Panel → POST /api/chat                   │
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│                     NEXUS CORE (Python)                         │
│                                                                 │
│  chat_service.py → llm.py → Gemini API                         │
│         │              ↓                                        │
│         │       Function Call retorna                           │
│         │              ↓                                        │
│         ├── Plugin (timer, weather, media...)  → widget pronto  │
│         ├── AiDynamicPlugin → gera código → AST sandbox         │
│         └── Layout meta-tools → reorder, swap, rollback...      │
│                                                                 │
│  auto_approve? ──── sim ──→ persiste + Socket.IO emit           │
│       │                                                         │
│      não                                                        │
│       ↓                                                         │
│  Desktop: modal de aprovação                                    │
│       │                                                         │
│   usuário aprova → persiste + Socket.IO emit                    │
└──────────────────────────┬──────────────────────────────────────┘
                           │ config_update
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│                    DEVICE APP (Raspberry Pi)                    │
│  Socket.IO → atualiza grid → widget renderizado em tempo real   │
└─────────────────────────────────────────────────────────────────┘
```

---

## 2. A Tese

### 2.1 A frase central defensável

> *"Este trabalho propõe e implementa uma arquitetura de interface IoT reconfigurável por linguagem natural, onde um Large Language Model com Function Calling atua como camada de orquestração — capaz de acionar plugins especializados, gerar código executável validado por sandbox, e adaptar o layout de um dispositivo físico em tempo real, com controle humano sobre operações de risco."*

Esta frase:
- Define o **problema** (interface IoT estática)
- Define o **mecanismo** (LLM + Function Calling como orquestração)
- Define as **contribuições** (plugins, geração de código, controle humano)
- É **testável** (latência, taxa de sucesso, segurança do sandbox)

### 2.2 As três contribuições técnicas da defesa

| # | Contribuição | O que é | Por que é acadêmica |
|---|---|---|---|
| 1 | **Pipeline de orquestração** | LLM interpreta intenção → Function Call → plugin executa → device atualiza | Function Calling como mecanismo determinístico vs. prompt engineering livre |
| 2 | **Geração de código com sandbox** | LLM gera Python/HTML → AST + RestrictedPython → humano aprova → executa | Human-in-the-loop em sistemas com IA generativa — literatura ativa (2024–2025) |
| 3 | **Aprovação seletiva** | `auto_approve` para operações seguras, revisão manual para destrutivas e código | Design explícito de confiança humano–IA em sistemas de controle de hardware |

### 2.3 O que não é contribuição (e não deve ser apresentado como tal)

- A lista de plugins (timer, clima, mídia) — são implementação, não pesquisa
- O número de tipos de widget — idem
- O fato de rodar em Raspberry Pi — é contexto de aplicação, não contribuição técnica

---

## 3. O Discurso — como explicar para cada audiência

### 3.1 Corredor com orientador (20 segundos)

> "Nexus é uma plataforma onde você descreve em português o que quer ver na tela de um Raspberry Pi, e o sistema monta o widget automaticamente — incluindo gerar código que executa no device, com validação de segurança e aprovação humana obrigatória antes de qualquer execução."

### 3.2 Reunião de orientação (2 minutos)

> "O problema que a gente resolve é que interfaces IoT são estáticas. Um Stream Deck tem botões fixos — se você quer algo diferente, precisa configurar manualmente ou esperar o fabricante. O Nexus inverte esse fluxo: o usuário descreve o que quer em linguagem natural e o sistema monta.
>
> O mecanismo central é o LLM com Function Calling. Em vez de o modelo gerar texto livre que a gente tenta parsear, ele chama funções estruturadas com parâmetros validados. Isso torna o sistema determinístico — o LLM não tenta fazer nada, ele delega para plugins que sabem o que fazer.
>
> O diferencial técnico está em dois pontos. Primeiro, quando nenhum plugin resolve o pedido, o LLM gera código Python ou HTML que executa no device. Antes de rodar, esse código passa por análise de árvore sintática e sandbox de execução restrita — e o usuário aprova no desktop antes de qualquer coisa aparecer no Pi. Segundo, operações seguras são aplicadas automaticamente, mas operações destrutivas ou código gerado sempre exigem confirmação humana. Esse design é validado pela literatura recente de sistemas com IA generativa.
>
> Para a defesa, temos métricas reais de latência, logs completos de todas as operações, e demonstração com o Pi físico."

### 3.3 Resposta para a sugestão de "foco em educação"

> "A sugestão faz sentido — o sistema cobre esse caso perfeitamente. A gente pode criar um Pomodoro, flashcards em HTML, timer de estudo, rastreador de hábitos de leitura, tudo por linguagem natural. A educação pode ser o cenário de demonstração principal.
>
> Mas o tema do TCC não é 'widgets educacionais' — é a plataforma que torna qualquer widget possível por linguagem natural. Limitar a educação seria como descrever um smartphone como 'uma agenda eletrônica'. O diferencial acadêmico está no mecanismo: LLM orquestrando, gerando e validando widgets em tempo real. O domínio de aplicação é uma escolha de demo, não de pesquisa."

### 3.4 Perguntas prováveis da banca e como responder

| Pergunta da banca | Resposta objetiva |
|---|---|
| "Por que não usar um sistema de regras?" | Regras cobrem os top-20 comandos previsíveis. O LLM cobre o que o desenvolvedor não antecipou — especialmente geração de código novo. Demonstrar com exemplo ao vivo. |
| "O sandbox é realmente seguro?" | Não é 100% — nenhum sandbox é. São 4 camadas de mitigação: AST estático + RestrictedPython (restringe capacidades) + subprocesso com `kill` no timeout (mata loops infinitos / CPU-bound) + aprovação humana. Limite honesto: o subprocesso limita *tempo*, não privilégio (roda como o mesmo usuário) — isolamento de SO real (container/seccomp) está fora do escopo. O paper CIBER (arXiv 2602.19547) valida esse padrão. |
| "Qual é a latência real?" | Mostrar dados do `metrics.jsonl` — P50 e P95 da chamada ao LLM. É a diferença entre "achamos que funciona" e "medimos que funciona". |
| "Como garantem que o LLM não faz algo errado?" | Operações destrutivas e código gerado sempre passam por aprovação humana. O sistema é explicitamente "LLM propõe, humano dispõe" para operações de risco. |
| "Por que Gemini e não Claude ou GPT?" | Ver Seção 4.1 — justificativa técnica. |

---

## 4. Justificativas Técnicas

*Estas são as perguntas "por que usaram X?" que o professor e a banca vão fazer.*

### 4.1 Por que Gemini?

| Critério | Gemini | Claude | GPT-4o |
|---|---|---|---|
| Free tier com Function Calling | Sim (generoso) | Limitado | Limitado |
| Qualidade do Function Calling | Excelente (nativo) | Excelente | Excelente |
| Suporte a português | Muito bom | Muito bom | Muito bom |
| SDK Python maduro | Sim (`google-genai`) | Sim (`anthropic`) | Sim (`openai`) |
| Custo para demo em defesa | Zero | Pago | Pago |

**Conclusão:** A escolha foi pragmática — free tier viável para desenvolvimento e defesa. A arquitetura é LLM-agnóstica por design (schemas padronizados, abstração em `llm.py`). Substituir por Claude ou GPT requereria apenas trocar a implementação de `llm.py`, sem tocar em nenhum plugin ou lógica de negócio.

### 4.2 Por que Python no backend?

- Hardware real (Raspberry Pi) exige Python — RPi.GPIO, sensores DHT22, SMTC são Python-first
- Gemini Python SDK é o mais completo para Function Calling e streaming
- `asyncio` + FastAPI + Socket.IO são maduros e sem gargalo real na escala do projeto
- A separação em layers (`llm.py` → `chat_service.py` → `plugins/`) já está feita

### 4.3 Por que Function Calling e não prompt engineering puro?

| Aspecto | Function Calling | Prompt engineering livre |
|---|---|---|
| Estrutura da resposta | JSON validado por schema | Texto livre (precisa parsing) |
| Determinismo | Alta (modelo sabe o contrato) | Baixa (pode "inventar" parâmetros) |
| Testabilidade | Testável com esquemas fixos | Frágil (parser pode quebrar) |
| Composição | Múltiplos tool calls por turno | Difícil coordenar múltiplas ações |

### 4.4 Por que sandbox em camadas (AST + RestrictedPython + subprocesso)?

Código gerado por LLM não é código confiável. Um modelo pode alucinar:
- Imports de bibliotecas que não existem
- Loops infinitos disfarçados de lógica útil
- Tentativas de acesso a sistema de arquivos

**Camada 1 (AST):** análise estática antes de qualquer execução. Bloqueia `import os`, `import sys`, `open()`, `exec()`, `eval()`. Custo: zero (não executa nada).

**Camada 2 (RestrictedPython):** reescreve a AST e executa com globals restritos — restringe *capacidades* em runtime (atributos, builtins, imports). Não impõe limite de tempo por si só.

**Camada 3 (subprocesso + timeout):** `generate()` roda em um processo do SO separado, morto (`kill`) se passar de 3 s. É isso que mata loops infinitos / código CPU-bound de verdade — uma thread (`asyncio.to_thread`) não pode ser interrompida, um processo sim. Limite honesto: o processo roda como o mesmo usuário, então limita *tempo*, não privilégio.

**Camada 4 (humano):** nenhum código gerado vai ao device sem aprovação. É a defesa mais importante e a única infalível.

Referência: CIBER (arXiv 2602.19547, AAAI 2025) — valida o padrão "LLM propõe + análise estática + aprovação humana" para execução segura de código gerado por IA.

### 4.5 Por que Socket.IO e não polling REST?

O device (Pi) precisa receber atualizações em tempo real sem polling ativo. Socket.IO mantém conexão persistente — o server empurra `config_update` quando o layout muda, sem o Pi precisar perguntar. Alternativas (polling, WebSockets cru) seriam mais complexas ou com mais latência.

---

## 5. Literatura — onde buscar e o que citar

### 5.1 Papers obrigatórios (já identificados)

| Paper | Onde usar na monografia |
|---|---|
| **ReAct** — Yao et al., 2023 | Fundamentação teórica do LLM como agente que raciocina e age |
| **ToolLLM** — Qin et al., 2023 | LLMs usando APIs reais via function calling — próximo do que o Nexus faz |
| **CIBER** — arXiv 2602.19547, AAAI 2025 | Valida o padrão sandbox + aprovação humana para código gerado por IA |
| **AgentBay** — arXiv 2512.04367 | Arquitetura de agentes com execução controlada |
| **IoTGPT** — arXiv 2601.04680 | LLM + IoT — injeção de contexto ambiental |
| **AirAgent** — arXiv 2601.20194 | Sensor data + LLM → 94.9% acurácia em controle ambiental |

### 5.2 Termos de busca para complementar

**Google Scholar / ACM Digital Library / IEEE Xplore:**
```
"LLM function calling" IoT
"natural language interface" "smart home" reconfigurable
"tool use" "large language model" automation
"human-in-the-loop" LLM "code generation"
"sandboxed execution" "AI generated code"
"conversational interface" "IoT device" control
```

**Onde pesquisar:**
- ACM Digital Library — CHI, UIST (interfaces de usuário)
- IEEE Xplore — IoT, sistemas embarcados
- arXiv (cs.HC, cs.AI, cs.SE) — papers mais recentes (2024–2025)

---

## 6. Cronograma — Abril a Outubro 2026

*Defesa e entrega do relatório: datas a definir. Hoje: junho de 2026.*

### Fase 1 — Maio e Junho: Estabilização e Coleta de Dados

**Objetivo:** fechar features, começar a escrever, coletar métricas reais.

- [ ] Provisionar Raspberry Pi com o device app rodando de verdade
- [ ] Fazer 40–60 interações documentadas com o sistema (1–2 sessões de uso real)
- [ ] Rodar `scripts/analyze_metrics.py` e salvar os resultados — P50/P95 de latência, taxa de auto_approve, tokens por interação
- [ ] Montar tabela comparativa Gemini × Claude × GPT-4o (pesquisa em documentação, não implementação)
- [ ] Iniciar capítulo de Arquitetura no relatório enquanto as decisões ainda estão frescas

**O que NÃO fazer nesta fase:**
- Não iniciar multi-LLM
- Não adicionar novos plugins só para ter mais
- Não refatorar o que já funciona

### Fase 2 — Julho e Agosto: Escrita Principal

**Objetivo:** relatório com estrutura completa, mesmo que com seções rascunhadas.

Estrutura sugerida para o Relatório Técnico:

```
1. Introdução
   1.1 Problema: interfaces IoT estáticas
   1.2 Proposta: orquestração por linguagem natural
   1.3 Contribuições do trabalho
   1.4 Organização do documento

2. Fundamentação Teórica
   2.1 Large Language Models e Function Calling
   2.2 Human-in-the-loop em sistemas com IA generativa
   2.3 Interfaces naturais para IoT — revisão de literatura

3. Arquitetura do Nexus
   3.1 Visão geral do sistema (diagrama de fluxo)
   3.2 Pipeline de orquestração (LLM → plugins → device)
   3.3 AiDynamicPlugin — geração de código com sandbox
   3.4 Mecanismo de aprovação seletiva
   3.5 Sistema de métricas e observabilidade

4. Implementação
   4.1 Stack tecnológica e justificativas
   4.2 Sistema de plugins — interface e extensibilidade
   4.3 Comunicação em tempo real (Socket.IO)
   4.4 Persistência e tolerância a falhas

5. Avaliação
   5.1 Métricas de latência (dados reais do metrics.jsonl)
   5.2 Taxa de acerto do Function Calling
   5.3 Segurança do sandbox — casos testados
   5.4 Demonstração de casos de uso

6. Conclusão
   6.1 Contribuições realizadas
   6.2 Limitações conhecidas
   6.3 Trabalhos futuros

Referências
```

### Fase 3 — Setembro: Avaliação e Polimento

**Objetivo:** completar a seção de avaliação com dados reais.

- [ ] Análise completa dos dados do `metrics.jsonl`
- [ ] Testes de borda do sandbox (documentar o que bloqueia e o que passa)
- [ ] Revisão do relatório — consistência, formatação, referências
- [ ] Slides de defesa (estrutura paralela ao relatório, não cópia)
- [ ] Ensaio da demonstração ao vivo: **3–5 prompts pré-testados e aprovados**

**Atenção ao vivo:** não improvisar geração de código dinâmico na frente da banca. Preparar os prompts, testá-los, saber exatamente o que vai aparecer. O valor acadêmico está na arquitetura explicada — não em arriscar um erro ao vivo.

### Fase 4 — Outubro: Entrega

- [ ] Revisão final do relatório com orientador
- [ ] Entrega do documento
- [ ] Ajustes de última hora

---

## 7. Como usar o sistema de métricas (que já existe)

O projeto já tem `services/nexus-core/logs/metrics.jsonl` gravando eventos em tempo real. Isso é ouro para a defesa — **dados reais de um sistema funcionando**, não estimativas.

### 7.1 O que está sendo gravado

| Evento | O que mede |
|---|---|
| `llm_call` | Latência da chamada ao Gemini (t_llm_ms, t_total_ms), tokens usados, plugin ativado, se foi auto-aprovado |
| `user_action` | Botões pressionados no device, tempo de resposta |
| `tick_cycle` | Quanto tempo leva cada ciclo de 1 segundo do runtime |
| `layout_change` | Cada operação de layout — qual, quando, quantos widgets |
| `dynamic_plugin_generated` | Código gerado pelo LLM — quantas linhas, passou no sandbox, violações |

### 7.2 Como gerar os dados para a defesa

```bash
# 1. Iniciar o sistema
npm run start

# 2. Fazer 40–60 interações reais (use o sistema, não simule)
#    Exemplos de comandos que geram dados interessantes:
#    - "Cria um timer de 10 minutos"
#    - "Adiciona o monitor de sistema"
#    - "Cria um widget que conta dias até o natal"  (gera código dinâmico)
#    - "Muda o timer para roxo"
#    - "Troca o timer de lugar com o monitor"
#    - "Remove o timer"

# 3. Analisar os dados
cd services/nexus-core
source .venv/bin/activate
python scripts/analyze_metrics.py
```

### 7.3 O que reportar na defesa

- **Latência mediana (P50) e P95** da chamada ao LLM
- **Taxa de auto_approve** — quantas operações foram aplicadas automaticamente vs. precisaram de revisão
- **Taxa de sucesso do Function Calling** — quantas chamadas retornaram tool_call vs. texto puro
- **Segurança do sandbox** — quantas gerações de código foram bloqueadas vs. aprovadas

---

## 8. Sobre a sugestão de foco em educação

A orientadora sugeriu foco em educação sem conhecer o projeto. A sugestão é válida como **cenário de demonstração**, não como **tema de pesquisa**.

**O que o Nexus já entrega para educação (sem nenhum código novo):**
- Pomodoro configurável por voz/texto
- Timer de estudo com fases
- Widget HTML de flashcards gerado pelo LLM
- Tracker de hábitos de leitura em HTML
- Monitor de sistema para controle de performance durante estudo
- Widget de contagem regressiva para provas (código dinâmico Python)

**Como apresentar para a orientadora:**
Demonstrar esses casos de uso e dizer: "Educação é uma das vertentes naturais do sistema. Podemos usar como cenário principal de demonstração e estruturar os casos de uso do relatório em torno disso — mas o tema técnico é a plataforma, não o domínio."

Isso satisfaz a sugestão dela sem estreitar artificialmente o escopo do trabalho.

---

## 9. Resumo executivo — o que fazer agora

### Alta prioridade (impacto direto na defesa)

1. **Provisionar o Pi** — o diferencial de hardware precisa existir de verdade
2. **Coletar 40–60 interações reais** com o sistema e salvar os dados de métricas
3. **Montar tabela comparativa de LLMs** — pesquisa, não implementação
4. **Escrever capítulo de Arquitetura** enquanto as decisões estão frescas na memória

### Média prioridade (enriquece, mas não é bloqueante)

5. **Preparar 3–5 prompts de demo** testados e aprovados para a defesa ao vivo
6. **Buscar e anotar os papers** da Seção 5.1 — citar sem ter lido é arriscado

### Baixa prioridade (não fazer antes de outubro)

- Multi-LLM no código (argumento arquitetural na monografia é suficiente)
- Novos plugins além dos atuais
- Refatorações de código que não afetam funcionalidade demonstrável
- Lógica local no Pi além do que já existe

### O maior risco atual

O código está mais avançado do que o texto acadêmico. Se o relatório não for escrito em paralelo com o desenvolvimento, setembro vai ser um gargalo crítico tentando documentar 6 meses de decisões que já não estão frescas. **Escrever junto com o desenvolvimento, não depois.**

---

*Documento gerado em: abril/2026*  
*Próxima revisão sugerida: julho/2026 (após coleta de métricas e provisioning do Pi)*
