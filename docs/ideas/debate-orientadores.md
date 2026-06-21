> ⚠️ **DOCUMENTO DE IDEIAS / EXPLORAÇÃO** — gerado em sessão de brainstorm (2026-03-24).
> NÃO reflete o estado atual do código nem decisões batidas pela dupla. As "decisões"
> aqui são de uma sessão de debate exploratória — tratar como banco de ideias.
> Fonte de verdade: `docs/TCC_OVERVIEW.md` e `CLAUDE.md` (ver `docs/README.md`).

# Nexus TCC — Debate dos Orientadores: Síntese e Decisões Finais

> Documento que registra o debate entre três perspectivas sobre a direção do projeto,
> consolida os veredictos e define as melhores abordagens para cada decisão arquitetural.
>
> **Vozes do debate:**
> - **Pragmático** — IA com foco em entrega segura e apresentação ao vivo
> - **Crítico** — IA com foco em rigor acadêmico e análise arquitetural
> - **Orientador** — síntese final (Pragmático revisado após debate com Crítico)

---

## Ponto 1 — AiDynamicPlugin: manter Python ou restringir para JSON?

### As posições

**Pragmático (posição original):** Substituir geração de Python livre por JSON estendido ou expressões matemáticas. Risco de `while True` ou alucinação travar o Pi ao vivo é inaceitável. O Halting Problem torna qualquer sandbox insuficiente.

**Crítico:** O Halting Problem é teórico e não se aplica aqui — você *mitiga* loops com timeout em subprocess isolado, é isso que Jupyter, Replit e toda sandbox prática faz. Restringir para JSON mata o único componente do projeto onde a LLM é genuinamente insubstituível: criar capacidades que *não existiam*. Qualquer parser faz JSON. Ninguém precisa de LLM para isso.

**Pragmático (revisado após debate):** Concordo que `subprocess.run` com timeout resolve o loop infinito. Mas alucinação de imports de bibliotecas inexistentes ainda é risco real. Solução: subprocess + timeout + lista branca de imports (AST) + 3 prompts pré-testados para a defesa ao vivo. Documentar o paper CIBER (arXiv 2602.19547) como defesa arquitetural na monografia.

### Veredicto consolidado ✅

**Mantém Python. Implementa as três camadas de proteção.**

```
Camada 1 — AST estático:    ast.parse() + NodeVisitor → bloqueia imports proibidos, I/O, exec()
Camada 2 — Subprocess:      subprocess.run(timeout=3, ...) → mata loops infinitos
Camada 3 — Human-in-loop:   modal de revisão no Desktop antes de executar qualquer coisa
```

**Para a defesa ao vivo:** ter 3-5 prompts pré-testados e aprovados. Não improvisar geração de código ao vivo na frente da banca. O valor acadêmico está na arquitetura e no capítulo da monografia — não em arriscar um crash em tempo real.

**Na monografia:** o capítulo de segurança cita CIBER (arXiv 2602.19547) e AgentBay (arXiv 2512.04367) como validação do padrão "LLM propõe → AST valida → humano aprova". Isso é um capítulo inteiro sobre engenharia de segurança em sistemas generativos.

---

## Ponto 2 — MCP vs. AiDynamicPlugin: competição ou complemento?

### As posições

**Pragmático (original):** Foque no MCP. É mais moderno, mais seguro, evita os riscos do AiDynamic. Mostre interoperabilidade em vez de geração de código.

**Crítico:** Falso dilema. MCP resolve "conectar ao que *já existe*". AiDynamicPlugin resolve "criar o que *não existe*". São ortogonais. Recomendando MCP em vez de AiDynamic você mantém a LLM como roteador glorificado — só com mais destinos. Não resolve o problema original.

**Pragmático (revisado):** 100% correto. Ambos na monografia. MCP é a prova de "Interoperabilidade". AiDynamicPlugin é a prova de "Extensibilidade Emergente". São os dois pilares da defesa da insubstituibilidade da LLM.

### Veredicto consolidado ✅

**Dois componentes, dois argumentos distintos:**

| Componente | Pergunta que responde | Argumento para a banca |
|---|---|---|
| **AiDynamicPlugin** | A LLM pode criar o que você não antecipou? | "O sistema se expande além do que foi programado" |
| **MCPBridgePlugin** | O sistema se conecta ao mundo sem código novo? | "Qualquer serviço que fala MCP vira um widget automaticamente" |

Juntos, respondem à pergunta mais difícil da banca: *"Por que não usar só if/else?"*

---

## Ponto 3 — O elefante na sala: Windows vs. Raspberry Pi

### As posições

**Pragmático:** Identificou o problema: `winrt-runtime`, `pycaw`, `comtypes` provam que o backend roda só em Windows. O Pi está servindo uma webpage. Se a banca abrir o `requirements.txt`, o argumento de "edge computing" cai.

**Crítico:** Apresentou duas opções sem tomar partido — Opção A (Pi como display inteligente, honesto e sem edge computing) vs. Opção B (backend cross-platform no Pi, plugin de mídia como Worker Windows separado).

**Pragmático (revisado):** Vai para Opção B. Backend principal roda no Pi. "Nexus Worker" roda no Windows só para mídia (winrt/pycaw). Isso salva a tese de edge computing e demonstra arquitetura distribuída como bônus.

### Análise crítica adicional — o que ninguém disse ainda

Mesmo com Opção B, existe uma tensão que a banca pode explorar: **o Gemini ainda é cloud**. As chamadas LLM saem da rede local. O "edge computing" real seria o modelo rodando no Pi (Ideia 6 — LLMPi). Com Gemini, o Pi executa código e lê sensores localmente, mas o raciocínio é feito na nuvem.

Isso não é desonesto — é o estado da arte em edge-cloud hybrid systems. Mas você precisa nomear isso explicitamente na monografia, não esconder:

> "O Nexus adota um modelo híbrido: sensoriamento, execução de plugins e persistência de layout ocorrem no dispositivo edge (Pi), enquanto o raciocínio LLM usa um modelo cloud (Gemini). Essa separação é intencional: o Pi não depende de latência da inferência local, e o Gemini acessa contexto físico via injeção no prompt que nenhuma API remota receberia de outra forma."

Isso é argumento sólido. Transforme a limitação em escolha de design documentada.

### Veredicto consolidado ✅

**Opção B — arquitetura dividida, mas com honestidade sobre o modelo híbrido.**

```
┌─────────────────────────────────────────────────────────────┐
│  Raspberry Pi (Linux/ARM)                                   │
│  ┌─────────────────────────────────────────────────────┐    │
│  │ nexus-core (FastAPI + Socket.IO)                    │    │
│  │  plugins: timer, system_stats, weather,             │    │
│  │           http_monitor, mcp_bridge, ai_dynamic      │    │
│  │  sensores: PIR (GPIO), DHT22 (GPIO)                 │    │
│  │  LLM calls → Gemini API (cloud, via rede)           │    │
│  └─────────────────────────────────────────────────────┘    │
│  ┌──────────────────────────────┐                           │
│  │ device UI (React + Vite)     │ ← browser em tela cheia   │
│  └──────────────────────────────┘                           │
└─────────────────────────────────────────────────────────────┘
                          │ Socket.IO / REST
┌─────────────────────────▼───────────────────────────────────┐
│  PC Windows (máquina do dev ou da demo)                     │
│  ┌─────────────────────────────────────────────────────┐    │
│  │ nexus-media-worker (script Python leve)             │    │
│  │  winrt (SMTC) + pycaw → expõe Socket.IO endpoint   │    │
│  │  media_control plugin no Pi delega para cá          │    │
│  └─────────────────────────────────────────────────────┘    │
│  ┌──────────────────────────────┐                           │
│  │ desktop UI (React + Vite)    │ ← interface de controle   │
│  └──────────────────────────────┘                           │
└─────────────────────────────────────────────────────────────┘
```

**O que muda no código:**
- `requirements.txt` → dividir em `requirements-core.txt` (cross-platform) e `requirements-windows.txt` (winrt/pycaw)
- `plugins/media_control/plugin.py` → adicionar modo "delegado": se `MEDIA_WORKER_URL` está no `.env`, repassa comandos via HTTP ao Worker Windows
- `nexus-media-worker/` → novo diretório com script minimal, ~100 linhas

---

## Ponto 4 — Latência: problema de arquitetura ou de UX?

### As posições

**Pragmático:** Operações visuais simples (remover widget) passando pela LLM com 3s de delay mata a fluidez.

**Crítico:** Já está resolvido arquiteturalmente. O device emite `button_press` via Socket.IO diretamente (`plugin.execute()`, ~200ms). O `POST /api/quick_action` existe para ações rápidas sem chat. O problema é que o *Desktop UI* não expõe esses caminhos de forma óbvia — é UX, não arquitetura.

**Pragmático (revisado):** Correto. Documente os dois paths na monografia como decisão de design.

### Veredicto consolidado ✅

**Dois caminhos explícitos, documentados e medidos:**

```
Fast Path — ações determinísticas
  Device (GPIO ou toque) → button_press Socket.IO → plugin.execute() → config_update
  Latência alvo: < 300ms
  Sem LLM, sem chat_service, sem aprovação

Slow Path — raciocínio LLM
  Desktop (chat) → POST /api/chat → Gemini Function Calling → plugin → aprovação → config_update
  Latência típica: 1.5s a 4s (depende do Gemini)
  Com contexto, memória, sugestões proativas
```

Desenhar esse diagrama na monografia transforma o que pareceria uma limitação em uma **decisão de arquitetura consciente** — o sistema sabe quando pensar devagar e quando agir rápido. Isso tem nome na literatura: *dual-process systems* (System 1 / System 2 de Kahneman aplicado a agentes).

Na seção de métricas (`metrics.jsonl`): registrar latência de ambos os paths. A banca vai ver os números e entender a distinção.

---

## Ponto 5 — Métricas: concordância total

Todos os três lados concordam sem ressalvas: **metrics.jsonl é obrigatório e deve começar agora.**

Sem números, a defesa é fé, não engenharia.

**O mínimo viável para a monografia:**

```python
# services/nexus-core/metrics.py — ~50 linhas
{
  "ts": "2026-03-24T14:32:11",
  "type": "llm_call",
  "latency_ms": 1847,
  "plugin": "timer",
  "action": "create",
  "auto_approve": true,
  "tokens_input": 412,
  "tokens_output": 89
}

{
  "ts": "2026-03-24T14:32:15",
  "type": "fast_path",
  "command": "media.play_pause",
  "latency_ms": 187
}

{
  "ts": "2026-03-24T14:35:00",
  "type": "dynamic_plugin",
  "ast_check": "approved",
  "user_approved": true,
  "lines_generated": 14
}
```

**Para o capítulo de resultados:**
- Gráfico de latência Fast Path vs. Slow Path (histograma)
- Taxa de auto_approve vs. aprovação manual
- Plugins mais usados (bar chart)
- Taxa de aprovação de plugins dinâmicos vs. rejeição
- Número de servidores MCP conectados ao longo do tempo de uso

---

## Síntese: as melhores abordagens por componente

### Arquitetura geral

| Decisão | Melhor abordagem | Justificativa |
|---|---|---|
| Onde roda o backend? | Pi (Opção B) + Worker Windows para mídia | Salva o argumento de edge computing; arquitetura distribuída é academicamente mais rico |
| Modelo LLM | Gemini (cloud) + documentar como hybrid edge-cloud | Honesto, defende a escolha como design intencional, não limitação |
| Modelo para on-tick comments (Ideia 11) | Gemini Flash ou similar, custo baixo | Ticker em tempo real não precisa do modelo mais capaz |

### Features por prioridade real (síntese do debate)

**Fase 1 — Fundação honesta (fazer primeiro, antes de qualquer feature nova)**

| Item | Por quê agora? |
|---|---|
| `metrics.jsonl` | Sem isso, não há resultados. Comece a coletar dados o quanto antes |
| Migrar backend para o Pi | Define a arquitetura real. Tudo mais depende dessa decisão |
| `requirements-core.txt` vs `requirements-windows.txt` | Pré-requisito para rodar no Pi |
| Nexus Media Worker (Windows) | Desacopla mídia do core, salva edge computing |

**Fase 2 — Inteligência real (o que transforma o projeto academicamente)**

| Item | Por quê? |
|---|---|
| Contexto ambiental (sensores PIR + DHT22 no prompt) | Maior impacto perceptível pelo menor esforço de código. Demo visualmente convincente |
| Fast Path documentado + métricas de latência | Transforma timing em argumento de design na monografia |
| Sugestões proativas no system prompt | Zero custo de implementação, alto impacto percebido |

**Fase 3 — Diferenciais acadêmicos**

| Item | Como abordar |
|---|---|
| AiDynamicPlugin | Subprocess + AST + human-in-loop. Capítulo de segurança na monografia. Demo restrita a prompts pré-testados |
| MCPBridgePlugin | Integrar 2-3 servidores MCP reais (Notion + GitHub são os mais impactantes visualmente) |
| RAG sobre metrics.jsonl | Injeção simples no system prompt — sem biblioteca de RAG necessária |
| Perfis de usuário | Fase 3 tardia — só se houver tempo |

---

## O argumento central unificado (para a defesa)

Com todas as decisões acima, a narrativa da defesa fica:

> O Nexus é um sistema de interface IoT reconfigurável que demonstra três propriedades que nenhum sistema de automação convencional possui simultaneamente:
>
> **1. Extensibilidade emergente** — via AiDynamicPlugin, o sistema cria novos widgets em tempo de execução a partir de linguagem natural, com sandboxing AST e revisão humana (padrão validado em AAAI-2025).
>
> **2. Consciência física** — o Pi lê sensores de presença e temperatura e injeta esse estado no contexto de cada chamada LLM, tomando decisões impossíveis sem dados locais em tempo real.
>
> **3. Interoperabilidade universal** — via MCPBridgePlugin, qualquer serviço externo que implementa MCP vira um widget no Pi sem código novo. O LLM descobre e usa as ferramentas automaticamente.
>
> O sistema demonstra um modelo de processamento dual: Fast Path (ações determinísticas, < 300ms, sem LLM) e Slow Path (raciocínio contextual, 1.5-4s, com Gemini). Essa separação é uma decisão arquitetural intencional, medida em produção via metrics.jsonl.

---

## O que NÃO fazer (extraído do debate)

- **Não apresentar AiDynamicPlugin ao vivo com prompts improvisados.** Use prompts pré-testados. O valor acadêmico está na arquitetura, não no improviso.
- **Não deixar `winrt-runtime` no `requirements.txt` sem explicação.** Ou migra para a arquitetura dividida, ou documenta explicitamente que o plugin de mídia é Windows-only.
- **Não chamar o Pi de "edge computing" se o backend ainda rodar no Windows.** A banca vai perguntar. Seja honesto ou mude a arquitetura.
- **Não deixar métricas para a última semana.** Os dados precisam de tempo para acumular — semanas de uso, não horas.
- **Não confundir MCP com extensibilidade.** MCP adiciona integrações externas. Extensibilidade real é AiDynamicPlugin. São coisas diferentes.

---

*Documento gerado em 2026-03-24. Produto do debate entre três perspectivas sobre a direção do TCC.*
*Atualizar conforme decisões forem tomadas e implementadas.*
