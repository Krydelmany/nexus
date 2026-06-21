> ⚠️ **DOCUMENTO DE IDEIAS / EXPLORAÇÃO** — gerado em sessão de brainstorm (2026-03-24).
> NÃO reflete o estado atual do código nem decisões batidas pela dupla.
> Banco de ideias para consulta/implementação futura — **não é fonte de verdade**.
> Fonte de verdade: `docs/TCC_OVERVIEW.md` e `CLAUDE.md` (ver `docs/README.md`).

# Nexus TCC — Brainstorming e Estratégia de Diferenciação

> Documento de análise para fortalecer o uso de LLM e Raspberry Pi no projeto.
> Baseado nas issues abertas, pesquisa de papers recentes (2025-2026) e análise da arquitetura atual.

---

## O problema honesto com o estado atual

O uso atual da LLM pode ser resumido assim:

> **"Usuário digita texto → LLM escolhe qual dos 5 plugins executar → plugin roda"**

Isso é um roteador de intenção glorificado. Daria pra fazer com regex. A banca vai perceber isso se não houver algo mais.

A boa notícia: a infraestrutura que você construiu (Function Calling, layout em tempo real, Pi como device, tick loop) é uma base sólida. O problema não é a arquitetura — é que você ainda não chegou na parte interessante que tinha em mente originalmente.

---

## O que faz a LLM ser insubstituível

Antes de qualquer ideia nova, é importante entender **quando um `if/else` é suficiente e quando não é**. Esse é o argumento central para a banca.

| Tarefa | if/else resolve? | LLM necessária? |
|---|---|---|
| "Adiciona um timer" → chama timer plugin | ✅ sim | não (overkill atual) |
| "Quero algo pra me ajudar a focar" → timer + stats | ❌ não | ✅ sim |
| "Widget que conta dias até meu aniversário" | ❌ não | ✅ sim (gera código) |
| Sugerir widget complementar após ação do usuário | ❌ não | ✅ sim |
| "Monta dashboard de crypto" → 6 widgets coordenados | ❌ não | ✅ sim |
| "Aumenta o contraste pra eu enxergar melhor" | parcial (modo fixo) | ✅ sim (dinâmico) |
| "Remapeia botão 2 pro timer" | ❌ não | ✅ sim |
| "A CPU tá estranha, parece que tem algo errado" | ❌ não | ✅ sim (anomalia contextual) |
| Lembrar que você faz Pomodoro às 9h toda manhã | ❌ não | ✅ sim (RAG + histórico) |
| Conectar a qualquer serviço externo sem código novo | ❌ não | ✅ sim (MCP Bridge — LLM descobre e usa as ferramentas) |

**A tese central para a defesa:** a LLM não substitui `if/else` para os top-20 comandos mais comuns — ela cobre o que vem depois. É a única forma prática de lidar com intenções que o desenvolvedor não antecipou, sem precisar escrever código novo.

---

## Ideia 1 (MUST HAVE) — AiDynamicPlugin: plugins gerados em tempo real

> Esta é a ideia mais forte do projeto inteiro. Já está detalhada na Issue #6.

**O que é:** Quando o usuário pede algo que nenhum plugin existente resolve, a LLM detecta o gap, gera código Python de uma função `generate()`, o sistema valida via análise estática de AST, o usuário revisa e aprova no Desktop, e o widget aparece no Pi.

**Exemplo concreto:**
```
Usuário: "Quero um widget com quantos dias faltam pro meu aniversário em 15/10"
LLM detecta: nenhum plugin resolve
LLM gera:
  from datetime import date
  def generate():
      today = date.today()
      birthday = date(today.year, 10, 15)
      if birthday < today:
          birthday = date(today.year + 1, 10, 15)
      return {"type": "stat", "id": "dyn_bday", "label": "Aniversário",
              "value": str((birthday - today).days), "unit": "dias"}
AST sandbox: aprovado (1 import permitido, 12 linhas, sem I/O)
Desktop: mostra modal com código + análise → usuário aprova
Pi: widget "Aniversário — 183 dias" aparece instantaneamente
```

**Por que é academicamente forte:**
1. **Metaprogramação em runtime** — sistema que estende suas próprias capacidades em tempo de execução, guiado por linguagem natural. Isso é um tópico de pesquisa ativo (arXiv 2602.00012, 2512.04367)
2. **Sandboxing via AST** — usar `ast.parse()` + visitor pattern como camada de segurança é um problema real de engenharia. Dá um capítulo inteiro na monografia (comparar com Docker, WASM, seccomp)
3. **Human-in-the-loop** — o modal de revisão implementa o padrão de "IA propõe, humano dispõe", validado pela literatura como necessário para sistemas com geração de código (arXiv 2602.19547 — AAAI 2025)
4. **Extensibilidade emergente** — o sistema ganha capacidades novas sem deploy. Isso diferencia radicalmente de todo Stream Deck e automação IoT existente

**Implementação (já planejada na Issue #6):**
- `plugins/ast_sandbox.py` — valida o código gerado
- `plugins/ai_dynamic.py` — o plugin que chama a LLM para gerar código
- Modal no Desktop com code highlighting + resultado da análise AST
- Catálogo de plugins dinâmicos em `dynamic_plugins/catalog.json` (Phase 2)

**Aviso de segurança (critical):** O paper CIBER (arXiv 2602.19547) mostrou que ataques via linguagem natural são mais eficazes que via código direto. O modal de revisão humana **não é opcional** — é a defesa arquitetural principal. O AST sandbox é necessário mas não suficiente sozinho.

---

## Ideia 2 (MUST HAVE) — Contexto ambiental injetado no prompt

> Transforma o Pi de "tela burra" em "agente com consciência do ambiente".

**O que é:** O Pi possui sensores (PIR, DHT22, botões GPIO). Atualmente esses dados não chegam à LLM. A ideia é serializar o estado ambiental e injetar no system prompt de cada chamada.

**Exemplo de contexto injetado:**
```
ENVIRONMENT:
  user_present: true (last seen: 4 min ago)
  ambient_temp: 24.3°C, humidity: 61%
  time: 14:47, day: Wednesday
  buttons: [btn1=media.play_pause, btn2=timer.toggle, btn3=unset, btn4=unset]
  layout: 4 widgets (timer running 23min, media idle, cpu 34%, weather SP)
```

**O que muda:**
- A LLM pode raciocinar sobre o ambiente físico, não só sobre o texto digitado
- "Está frio aqui" → LLM já sabe a temperatura via DHT22, pode comparar com API de clima e responder com contexto real
- "Ninguém está usando o Pi há 30 minutos" → LLM pode sugerir pausar o timer, reduzir brilho
- Horário + dia da semana → LLM pode antecipar necessidades ("é quarta de tarde, você costuma fazer code review, quer o monitor de sistema?")

**Por que é insubstituível:** Uma rule engine poderia fazer `if temp < 20: show_cold_warning` mas não pode raciocinar sobre a relação entre temperatura, horário, quem está presente e o que está na tela. Só LLM faz essa inferência contextual multi-variável.

**Referência acadêmica:** AirAgent (arXiv 2601.20194) implementou exatamente isso — "sensor data + user states + domain knowledge" → 94.9% de acurácia. IoTGPT (arXiv 2601.04680) valida que injetar contexto ambiental é o que diferencia sistemas LLM+IoT de simples parsers.

---

## Ideia 3 (MUST HAVE) — Sugestões proativas e planejamento multi-step

> Já está na Issue #17, mas merece ser expandido.

**Sugestões proativas (Phase 1 — baixo custo):**

Após executar qualquer ação, a LLM analisa o conjunto atual de widgets e sugere o que falta. Isso é uma mudança no system prompt — custo de implementação é basicamente zero.

```
Usuário adiciona timer Pomodoro
LLM responde: "✅ Timer criado. Dica: você pode adicionar um monitor de
sistema para acompanhar seu desempenho durante o Pomodoro. Quer adicionar?"
```

Outros exemplos de sugestões contextuais:
- Bitcoin sem referência → "Quer adicionar Dólar/BRL também?"
- Vários monitors HTTP → "Você tem 4 monitores, quer reorganizar pra 3 colunas?"
- Timer termina + ninguém presente → "Timer pausado automaticamente (presença não detectada)"

**Planejamento multi-step (Phase 2 — mais trabalho):**

Pedidos complexos resolvidos em múltiplos function calls coordenados:

```
Usuário: "Monta um dashboard de produtividade"
LLM planeja:
  1. timer.create (pomodoro 25min)
  2. system_stats.create (CPU + RAM)
  3. http_monitor.create (url do Jira/Linear/GitHub)
  4. layout_reorder (organiza grid em 2 colunas)
Executa em sequência, retorna o plano como text_response antes de executar
```

**Por que é forte academicamente:** O paper ProAgentBench (arXiv 2602.04482) — testado com 500+ horas de sessões reais — mostrou que "long-term memory e historical context melhoram significativamente a acurácia de assistência proativa". O histórico em `metrics.jsonl` é exatamente essa memória de longo prazo.

---

## Ideia 4 (HIGH VALUE) — Acessibilidade adaptativa via LLM

> A ideia original que você mencionou — "se pedisse pra aumentar a fonte, aumentava".

**O que é:** O usuário descreve uma necessidade de acessibilidade em linguagem natural. A LLM gera um conjunto de mudanças visuais (theme overrides em CSS variables ou props de widget) que é aplicado ao layout do Pi.

**Exemplos concretos:**
```
"Aumenta o tamanho da fonte, tá difícil de ler daqui"
→ LLM gera: { "theme": { "--font-size-base": "18px", "--widget-padding": "20px" } }

"Modo noturno, tá muito brilhante"
→ LLM gera: { "theme": { "--surface-1": "#0a0a0a", "--text-primary": "#e0e0e0", "brightness": "40%" } }

"Modo alto contraste para daltônico"
→ LLM gera: { "theme": { "--stat-cyan": "#ffff00", "--timer-orange": "#ff00ff", "border-width": "2px" } }

"Simplifica, tem muita coisa na tela"
→ LLM decide: remove widgets de menor prioridade, aumenta colunas de 3 para 2,
              aumenta padding, reduz labels para versões curtas
```

**Arquitetura:**
1. Adicionar `theme` ao `ConfigUpdatePayload` no `shared-types`
2. Device app aplica `theme` como CSS custom properties no root
3. LLM recebe CSS variables atuais + pedido do usuário → gera diff de theme
4. Sem necessidade de aprovar no Desktop (mudança visual é reversível)

**Referência acadêmica:** O paper LLM-Driven Accessible Interface (arXiv 2601.06616) — aceito em 2026 — apresenta exatamente esta arquitetura. Os autores demonstram outputs conformes a WCAG 2.2 e EN 301 549 usando um pipeline LLM + regras declarativas. Isso pode ser citado diretamente na monografia.

---

## Ideia 5 (HIGH VALUE) — RAG sobre histórico de uso + sensor data

> Memória de longo prazo que torna o sistema verdadeiramente personalizado.

**O que é:** Em vez de o LLM começar cada conversa do zero, ele recupera contexto relevante de uma base de conhecimento local (metrics.jsonl + sensor logs) via RAG simples.

**Exemplos do que se torna possível:**
```
"Começa minha rotina de trabalho"
LLM recupera: "usuário normalmente inicia às 09:02, adiciona Pomodoro + CPU monitor.
              Às quartas costuma adicionar monitor do GitHub CI."
→ Sugere (ou executa diretamente) o perfil da rotina detectado

"O servidor tá lento hoje?"
LLM recupera: últimos 7 dias de latência do http_monitor
→ "Sim, a latência média hoje é 890ms vs. 340ms na semana passada"

"Quanto tempo passei em Pomodoro essa semana?"
LLM calcula via metrics.jsonl
→ "3h42min de Pomodoro de segunda a hoje, distribuídos em 9 sessões"
```

**Implementação simples (sem biblioteca de RAG):**
1. `metrics.jsonl` já existe (Issue #16) — cada linha é um evento com timestamp
2. Ao fazer chamada LLM, recuperar as últimas N linhas relevantes por tipo
3. Serializar como string e injetar no system prompt: `RECENT HISTORY: [...]`
4. Para sensor history: buffer circular de 1h de leituras DHT22/PIR → texto no contexto

**Referência acadêmica:** IoT-ASE (arXiv 2503.12255) atingiu 92% de acurácia com RAG sobre dados IoT e superou o Gemini sem RAG em cenários domain-specific. Talk with the Things (arXiv 2507.17865) valida o padrão "RAG on edge" para sistemas exatamente como o Nexus.

---

## Ideia 6 (MEDIUM VALUE) — LLM local no Pi para modo offline inteligente

> Transforma o "modo offline" de "cache burro" em "inteligência local limitada".

**O que é:** O Pi roda um modelo quantizado (Phi-3-mini 4-bit ou Llama3 1B via `llama.cpp`) que processa comandos simples localmente quando o backend está offline. Não substitui o Gemini — é um fallback.

**O que o modelo local consegue fazer:**
- Rotear pedidos para os 5 plugins existentes (lógica simples, cabe num modelo pequeno)
- Tocar/pausar media, iniciar/parar timer sem backend
- Responder perguntas sobre o estado atual dos widgets

**O que NÃO consegue:**
- Gerar plugins dinâmicos (AiDynamicPlugin requer modelo maior)
- Criar novos layouts complexos
- Raciocinar sobre histórico

**Por que é diferenciador para o TCC:**
- Demonstra edge computing real — processamento no Pi, não na nuvem
- O paper LLMPi (arXiv 2504.02118) mostrou 5-12 tokens/segundo no Pi 5 com modelos quantizados
- Generative AI on the Edge (arXiv 2411.17712) validou "CPU-only deployment of smaller models enables effective edge inference"
- Complementa a Issue #21 (fallback offline) de forma tecnicamente mais sofisticada

**Custo de implementação:** Alto. Não recomendo para o prazo do TCC, mas é uma direção futura forte para a discussão da monografia.

---

## Ideia 7 (MEDIUM VALUE) — Detecção de anomalias contextual

> LLM como sistema de alerta inteligente que entende contexto, não apenas thresholds.

**O que é:** Além de thresholds fixos (Issue #11/12), a LLM analisa o comportamento do sistema e detecta anomalias que regras não conseguem.

**Exemplos:**
- CPU está em 60% (abaixo do threshold de 80%), mas **o usuário tem só um timer rodando** e nenhum app pesado aberto → anomalia contextual
- Timer rodou por 45min, mas o PIR mostra que o usuário saiu há 30min → sessão abandonada
- Latência do servidor HTTP aumentou 3x em relação à média da semana → alerta com histórico de comparação
- Temperatura do ambiente subiu 4°C em 20min → incomum para esse horário (contexto histórico)

**Implementação:**
1. No final de cada tick loop (ou a cada N ticks), serializar estado atual + histórico recente como texto
2. Fazer chamada leve ao LLM: "Existe algo anômalo nesse estado? Se não, responda apenas 'ok'."
3. Se a LLM detectar anomalia → cria um widget de notificação temporário (Issue #12 — NotificationPlugin com TTL)

**Referência acadêmica:** arXiv 2501.16744 (LLM Assisted Anomaly Detection, AAAI-2025) — "processou 500+ usuários e 200.000 chamadas API em um ano" em aplicações IoT com detecção baseada em LLM. A diferença entre threshold e raciocínio contextual é exatamente o argumento para a banca.

---

## Ideia 8 (MEDIUM VALUE) — Dashboard de métricas para a banca

> A banca vai pedir dados quantitativos. Isso não é uma feature de produto — é infraestrutura de pesquisa.

**O que é:** O `metrics.jsonl` (Issue #16) registra todas as chamadas LLM, ações do usuário, latências e resultados. Um dashboard simples (pode ser só um HTML estático gerado sob demanda) mostra:

- Tempo médio de resposta da LLM por ação
- Taxa de `auto_approve` vs. aprovação manual
- Plugins mais usados
- Quantos plugins dinâmicos foram gerados e aprovados
- Tempo médio de sessão no Pi (via PIR)
- Taxa de sucesso das sugestões proativas (usuário aceitou ou ignorou?)

**Por que é crucial para o TCC:**
A monografia vai precisar de resultados. Com o `metrics.jsonl` e um script de análise simples em Python (pandas + matplotlib), você tem gráficos reais de uso para colocar no capítulo de resultados. Sem métricas, a defesa vira "nós acreditamos que funciona".

**Implementação:** Criar `services/nexus-core/metrics.py` como descrito na Issue #16. 50 linhas de código. Fazer agora, deixar coletando dados desde já.

---

## Ideia 9 (LOW COST / HIGH ACADEMIC VALUE) — Mapeamento GPIO via LLM

> Já na Issue #20. Destaco porque é visualmente impressionante na defesa.

**O que é:** Os botões físicos e o potenciômetro do Pi têm mapeamento dinâmico. O usuário diz "configura o botão 3 pra resetar o timer" e a LLM atualiza o `button_mapping.json`.

**Por que é forte na defesa:** É tangível, físico, e demonstrável ao vivo. Mostrar a LLM reconfigurando hardware em tempo real a partir de linguagem natural é visualmente convincente para uma banca. É diferente de qualquer demo de software.

---

## Ideia 10 (NOVA — não estava nas issues) — Perfis de usuário persistentes

> O Pi aprende quem está usando e adapta o layout.

**O que é:** O Pi pode ter múltiplos perfis (ex: "Giovani — modo trabalho", "Jovani — modo estudo", "usuário padrão"). Cada perfil tem:
- Layout preferido (widgets e posições)
- Tema visual (fonte, cores)
- Mapeamento de botões GPIO
- Horários de uso típicos (inferidos do PIR + uso histórico)

**Seleção de perfil:**
- Manual: botão GPIO 1 mantido pressionado por 2s
- Automático: combinação de horário + dia da semana inferida pela LLM

**O que a LLM faz:** Aprende os padrões de uso de cada perfil ao longo do tempo e usa isso para sugestões proativas e detecção de anomalias. "Você geralmente usa o perfil de trabalho das 9h às 18h, mas hoje ainda está ativo às 22h — quer mudar para o perfil noturno?"

**Referência acadêmica:** Todos os papers de IoT personalizada (IoTGPT, AirAgent) enfatizam perfis de usuário como diferencial central. "Limited personalization" é a crítica mais comum a sistemas sem perfis.

---

## Ideia 11 (NOVA) — LLM como comentarista do sistema em tempo real

> Feature de WOW para a defesa.

**O que é:** Um modo "narração" onde a LLM gera uma frase de 1 linha descrevendo o que está acontecendo no Pi em tempo real, exibida como um ticker discreto na borda da tela.

**Exemplos:**
- "CPU 87% — você está rodando algo pesado"
- "Timer: 8 min restantes — boa sorte!"
- "Spotify: Daft Punk · Random Access Memories"
- "Servidor API respondendo em 1.2s — um pouco mais lento que o usual"
- "Nenhum movimento detectado há 15 min"

**Implementação:** Chamada leve ao LLM a cada N segundos com o estado atual → retorna uma string de até 60 chars → exibida no device. Usar um modelo menor ou Gemini Flash para manter o custo baixo.

**Por que é impactante na defesa:** É literalmente a LLM "olhando" para a tela e comentando. Demonstra integração contextual em tempo real de um jeito que qualquer pessoa na banca consegue entender e apreciar.

---

## Ideia 12 (NOVA — alto valor acadêmico) — MCP Bridge: o Pi como cliente universal de ferramentas externas

> Transforma o Nexus de "cinco plugins hardcoded" em "qualquer serviço que exponha MCP".

### O que é o MCP

O **Model Context Protocol (MCP)** é um protocolo aberto criado pela Anthropic que padroniza como LLMs se conectam a ferramentas e fontes de dados externas. Em vez de cada aplicação LLM implementar integrações ad-hoc, qualquer serviço pode expor suas funções como um **MCP Server** e qualquer cliente LLM entende o contrato.

Hoje existem servidores MCP prontos para: Notion, GitHub, Google Drive, Google Calendar, Gmail, Home Assistant, Obsidian, Linear, Jira, Spotify, PostgreSQL, Slack, e dezenas de outros. Todos com o mesmo protocolo.

**O insight para o TCC:** o Nexus não precisa implementar integração com cada um desses serviços. Basta um único componente — o `MCPBridgePlugin` — que sabe falar o protocolo MCP. A partir daí, qualquer serviço com um MCP Server vira um plugin do Nexus automaticamente.

---

### Arquitetura do MCPBridgePlugin

```
┌─────────────────────────────────────────────────────────┐
│  Usuário: "Mostra minhas tarefas do Notion de hoje"     │
└───────────────────────┬─────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────┐
│  Gemini Function Calling                                │
│  Recebe tool schemas de TODOS os servidores MCP         │
│  ativos (traduzidos automaticamente pelo Bridge)        │
│  → decide: notion_query_database(filter="today")        │
└───────────────────────┬─────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────┐
│  MCPBridgePlugin.execute()                              │
│  → identifica qual servidor MCP tem essa ferramenta     │
│  → chama via protocolo MCP (stdio ou SSE)               │
│  → recebe resultado JSON do servidor MCP                │
│  → LLM transforma resultado em widget Nexus             │
└───────────────────────┬─────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────┐
│  Pi exibe widget com o resultado em tempo real          │
└─────────────────────────────────────────────────────────┘
```

O ponto central da arquitetura é a **tradução automática de schemas**. Um MCP Server expõe suas ferramentas em formato JSON Schema; o `MCPBridgePlugin` lê esse schema na inicialização e o converte para o formato de Function Calling do Gemini — sem intervenção humana.

---

### Exemplos concretos com fluxo completo

**Notion → widget de tarefas:**
```
Usuário: "Quais tarefas tenho para hoje no Notion?"
Gemini seleciona: notion_query_database(database_id="tasks", filter={"date": "today"})
MCPBridgePlugin → servidor MCP do Notion → retorna lista de páginas
LLM formata → widget text com lista de tarefas
Pi exibe: widget "Tarefas de hoje" com 3 itens
on_tick: atualiza a cada 5 min (novas tarefas aparecem automaticamente)
```

**GitHub CI → widget de status:**
```
Usuário: "Adiciona o status do CI do repositório nexus"
Gemini: github_get_workflow_runs(repo="nexus", limit=1)
Bridge → servidor MCP do GitHub → retorna status do último run
LLM → widget stat { value: "✅ passing", label: "CI/CD nexus" }
on_tick: polling a cada 60s → fica vermelho se o run falhar
```

**Google Calendar → timer countdown:**
```
Usuário: "Quanto tempo falta pra minha próxima reunião?"
Gemini: calendar_list_events(timeMin=now, maxResults=1)
Bridge → servidor MCP do Calendar → retorna próximo evento
LLM → calcula diferença de tempo → widget timer em modo countdown
Pi exibe: "Standup — 23 min" com barra diminuindo
```

**Home Assistant → botões de automação:**
```
Usuário: "Adiciona botão pra apagar as luzes do quarto"
Gemini: hass_list_entities(domain="light")
Bridge → Home Assistant MCP → retorna entidades disponíveis
LLM → widget button { label: "Luzes Quarto", action: "hass.turn_off(light.quarto)" }
Pi exibe botão físico que executa a automação via MCP
```

**Gmail → widget de caixa de entrada:**
```
Usuário: "Mostra quantos emails não lidos tenho"
Gemini: gmail_get_unread_count(label="INBOX")
Bridge → Gmail MCP → retorna contagem
LLM → widget stat { value: "12", unit: "não lidos", label: "Gmail" }
on_tick: atualiza a cada 2 min
```

---

### Implementação detalhada

**Dependência Python:**
```bash
pip install mcp          # biblioteca oficial Anthropic
# ou: pip install anthropic-mcp
```

**Arquivo de configuração de servidores (`mcp_servers.json`):**
```json
{
  "servers": [
    {
      "name": "notion",
      "transport": "stdio",
      "command": ["npx", "@modelcontextprotocol/server-notion"],
      "env": { "NOTION_API_KEY": "..." }
    },
    {
      "name": "github",
      "transport": "stdio",
      "command": ["npx", "@modelcontextprotocol/server-github"],
      "env": { "GITHUB_TOKEN": "..." }
    },
    {
      "name": "home_assistant",
      "transport": "sse",
      "url": "http://homeassistant.local:8123/mcp",
      "headers": { "Authorization": "Bearer ..." }
    }
  ]
}
```

**Esqueleto do `MCPBridgePlugin` (`plugins/mcp_bridge/plugin.py`):**
```python
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from plugins.base import BasePlugin

class MCPBridgePlugin(BasePlugin):
    namespace = "mcp"

    def __init__(self):
        self._sessions: dict[str, ClientSession] = {}
        self._tool_map: dict[str, str] = {}   # tool_name → server_name
        self._schemas: list[dict] = []         # schemas no formato Gemini

    async def startup(self):
        """Conecta a todos os servidores configurados e descobre ferramentas."""
        for server_cfg in load_mcp_servers_config():
            session = await self._connect(server_cfg)
            tools = await session.list_tools()
            for tool in tools:
                gemini_schema = self._to_gemini_schema(tool)
                self._schemas.append(gemini_schema)
                self._tool_map[tool.name] = server_cfg["name"]
            self._sessions[server_cfg["name"]] = session

    def get_tool_schema(self) -> dict:
        """Retorna todos os schemas descobertos — Gemini vê todas as ferramentas MCP."""
        return {
            "name": "mcp_call",
            "description": "Chama qualquer ferramenta de serviços externos via MCP.",
            "parameters": {
                "type": "object",
                "properties": {
                    "tool_name": {"type": "string", "description": "Nome da ferramenta MCP"},
                    "arguments": {"type": "object", "description": "Argumentos da ferramenta"}
                },
                "required": ["tool_name", "arguments"]
            }
        }

    async def execute(self, action: str, args: dict) -> dict:
        tool_name = args["tool_name"]
        server_name = self._tool_map[tool_name]
        session = self._sessions[server_name]

        result = await session.call_tool(tool_name, args["arguments"])

        # LLM transforma o resultado raw em um widget Nexus
        widget = await self._result_to_widget(tool_name, result)
        return {"widget": widget}

    def _to_gemini_schema(self, mcp_tool) -> dict:
        """Converte MCP Tool schema para formato Gemini Function Calling."""
        return {
            "name": mcp_tool.name,
            "description": mcp_tool.description,
            "parameters": mcp_tool.inputSchema   # já é JSON Schema — compatível com Gemini
        }
```

**Integração com o fluxo de chat (`chat_service.py`):**

A mudança mais elegante é que o `MCPBridgePlugin` injeta seus schemas dinamicamente na lista de tools passada ao Gemini. O Gemini não sabe (nem precisa saber) que alguns tools são "nativos" e outros vêm de MCP — todos aparecem no mesmo `tools=[]` do Function Calling.

```python
# llm.py — ao montar tools para o Gemini
tools = []
for plugin in context.plugins:
    tools.append(plugin.get_tool_schema())
    # MCPBridgePlugin retorna N schemas (um por ferramenta descoberta)
    if hasattr(plugin, 'extra_schemas'):
        tools.extend(plugin.extra_schemas)
```

---

### Por que é academicamente forte

**1. Posicionamento único no cenário IoT:**
Nenhum sistema IoT existente usa MCP como camada de integração. O Nexus seria pioneiro nessa arquitetura — "IoT device como MCP client" é uma combinação não documentada em nenhum paper até 2026. Isso é material para publicação.

**2. Argumento da insubstituibilidade da LLM:**
A seleção de qual ferramenta MCP usar, com quais argumentos, e como transformar o resultado em um widget adequado ao contexto visual de uma tela pequena — isso é raciocínio. Não dá pra fazer com `if/else`. A LLM é o componente que une os schemas heterogêneos de dezenas de serviços em uma interface coerente.

**3. Extensibilidade sem deploy:**
Para integrar um novo serviço, o usuário adiciona uma linha em `mcp_servers.json` e reinicia o backend. Nenhum código novo. Nenhum plugin novo. O Gemini descobre as capacidades automaticamente. Isso exemplifica exatamente o que a defesa precisa demonstrar: o sistema se expande além do que foi programado.

**4. Protocolo aberto com suporte crescente:**
MCP foi lançado publicamente pela Anthropic em novembro de 2024 e em 2025-2026 tem adoção acelerada (VS Code, Cursor, Claude Desktop todos suportam). Citar MCP na monografia é relevante, atual e mostra que o TCC está alinhado com o estado da arte.

**5. Diferencial sobre outros trabalhos acadêmicos:**
A maioria dos papers IoT+LLM constrói integrações ad-hoc (código específico para cada serviço). O Nexus usa um protocolo padronizado — o que é arquiteturalmente superior e mais comparável ao que a indústria está convergindo.

---

### Impacto na tabela de argumentos

Ao lado de AiDynamicPlugin (extensibilidade em runtime), Contexto Ambiental (consciência física) e RAG (memória), o MCP Bridge adiciona uma quarta dimensão ao argumento central:

> **4. Interoperabilidade universal:** O Nexus não é uma ilha. Via MCP, qualquer serviço externo vira um widget em tempo real no Pi, sem código de integração proprietário. A LLM é o roteador que decide qual serviço consultar, com quais parâmetros, e como renderizar o resultado no espaço limitado de uma tela de IoT.

---

### Cuidados de implementação

- **Latência:** Chamadas MCP adicionam um round-trip de rede. Para `on_tick`, usar intervalos maiores (60s+) nos widgets MCP, diferente dos plugins locais (1s).
- **Autenticação:** Cada servidor MCP tem seu próprio mecanismo (tokens, OAuth). O `mcp_servers.json` nunca vai para o repositório (adicionar ao `.gitignore`). Criar `mcp_servers.example.json`.
- **Erro de servidor MCP indisponível:** O `MCPBridgePlugin` deve degradar graciosamente — se um servidor desconecta, remover seus schemas do Gemini e logar o erro. Não derrubar o backend.
- **Segurança:** O mesmo argumento do AiDynamicPlugin se aplica — a LLM não deve ter acesso irrestrito a ferramentas destrutivas (deletar emails, apagar tarefas). Adicionar uma lista de ferramentas bloqueadas em `mcp_servers.json`.

---

## Priorização recomendada

Considerando o prazo do TCC e o impacto acadêmico:

### Fase 1 — Fundação (fazer agora)
| # | Feature | Esforço | Impacto |
|---|---|---|---|
| 16 | Sistema de métricas (metrics.jsonl) | Baixo | Crítico para monografia |
| 17 fase 1 | Sugestões proativas no system prompt | Muito baixo | Alto |
| 2 | Contexto ambiental injetado no prompt | Médio | Alto |
| 18 | Sensor PIR (presença) | Médio (hardware) | Alto |
| 19 | Sensor DHT22 (temperatura) | Baixo (hardware) | Médio |

### Fase 2 — Diferenciação central
| # | Feature | Esforço | Impacto |
|---|---|---|---|
| 6 | AiDynamicPlugin com AST sandbox | Alto | Crítico — diferencial principal |
| 20 | Botões GPIO + mapeamento via LLM | Médio (hardware) | Alto |
| 4 | Acessibilidade adaptativa via LLM | Médio | Alto |
| 17 fase 2 | Planejamento multi-step | Médio | Médio-Alto |

### Fase 3 — Polimento acadêmico
| # | Feature | Esforço | Impacto |
|---|---|---|---|
| 5 | RAG sobre histórico de uso | Médio | Alto (monografia) |
| 12 | MCP Bridge (integração universal) | Médio-Alto | Muito alto (pioneirismo) |
| 10 | Perfis de usuário persistentes | Médio | Alto |
| 7 | Detecção de anomalias contextual | Médio | Médio |
| 11 | Ticker de narração em tempo real | Baixo | Alto (defesa) |
| 21 | Fallback offline com cache | Médio | Médio |

---

## Argumento central para a banca (rascunho)

> O diferencial técnico do Nexus não é que ele usa LLM — é **como** ele usa. A maioria dos sistemas LLM+IoT usa o modelo como um parser de intenção glorificado: texto entra, plugin roda. O Nexus vai além em três dimensões:
>
> **1. Extensibilidade em runtime:** O sistema pode criar novos tipos de widget a partir de linguagem natural (AiDynamicPlugin), sem deploy, com validação estática de segurança e revisão humana. Isso implementa o padrão "IA propõe, humano dispõe" validado pela literatura de segurança (AAAI-2025, arXiv 2602.19547).
>
> **2. Consciência ambiental:** O Pi não é uma tela burra — ele é um nó de borda com sensores de presença e temperatura. O modelo recebe esse contexto físico em cada chamada, tomando decisões que nenhuma API de nuvem poderia tomar com os mesmos dados (privados, locais, em tempo real).
>
> **3. Memória e personalização:** O sistema aprende padrões de uso via histórico persistente (RAG sobre metrics.jsonl). A LLM passa de roteador de intenção para assistente com memória do usuário, capaz de sugestões proativas baseadas em comportamento real.
>
> **4. Interoperabilidade universal via MCP:** O Nexus não é uma ilha. Via Model Context Protocol, qualquer serviço externo (Notion, GitHub, Google Calendar, Home Assistant) vira um widget em tempo real no Pi, sem código de integração proprietário. A LLM é o único componente capaz de rotear entre dezenas de schemas heterogêneos, escolher argumentos contextuais e transformar resultados brutos em widgets adequados ao espaço limitado de uma tela de IoT.

---

## Referências selecionadas para a monografia

| Paper | arXiv | Relevância |
|---|---|---|
| IoTGPT — LLMs for Smart Home Automation | 2601.04680 | Validação do padrão LLM+IoT, limitações de abordagens sem contexto |
| AirAgent — Home Air Systems Agent | 2601.20194 | Sensor + user state + LLM → 94.9% accuracy |
| LLM-Driven Accessible Interface | 2601.06616 | Acessibilidade via LLM, WCAG compliance |
| ProAgentBench — Proactive Assistance | 2602.04482 | Sugestões proativas, 500h+ dados reais |
| LLM Anomaly Detection (AAAI-2025) | 2501.16744 | Detecção contextual vs. thresholds |
| Talk with the Things (IoT + RAG) | 2507.17865 | RAG na borda para IoT |
| IoT-ASE (RAG para IoT) | 2503.12255 | 92% acurácia com RAG, supera Gemini puro |
| LLMPi — LLMs no Raspberry Pi | 2504.02118 | Edge inference quantizado |
| CIBER — Segurança de Code Interpreters | 2602.19547 | Necessidade do sandbox AST + revisão humana |
| AgentBay — Sandbox com Human-in-the-Loop | 2512.04367 | Validação do padrão de revisão do AiDynamicPlugin |
| Portal UX Agent — LLM + Deterministic Render | 2511.00843 | "LLM plans, system executes" — arquitetura do AiDynamicPlugin |
| Qualitative Eval of LLM-Designed GUI | 2601.22759 | LLMs adaptam UI parcialmente sem contexto de longo prazo |
| MCP: Model Context Protocol (Anthropic, 2024) | anthropic.com/news/model-context-protocol | Especificação do protocolo — citar como referência técnica primária |
| Function Calling as Universal Router (survey) | 2504.09875 | Valida o padrão de roteamento dinâmico via Function Calling com schemas heterogêneos |

---

*Documento gerado em 2026-03-24. Atualizar conforme features forem implementadas.*
