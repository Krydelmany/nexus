# AiDynamicPlugin — Design Spec

> Documento de referência para implementação. Gerado após pesquisa em projetos similares
> (RestrictedPython, Open Interpreter, E2B, ToolBench/Gorilla) e mapeamento do codebase.

---

## O que é

Quando o usuário pede algo que nenhum plugin existente resolve, o Gemini detecta o gap,
gera uma função Python `generate()` em tempo real. O sistema a valida via RestrictedPython e
a executa uma primeira vez em subprocesso isolado para obter o resultado inicial; o usuário
aprova antes de o widget entrar no layout do device ou passar a executar nos ticks.

**Exemplo:**
> "Quero ver quantos dias faltam pro meu aniversário em 15 de outubro"
> → Nenhum plugin cobre isso → LLM gera código → Sandbox valida e executa isoladamente → Modal mostra código → Usuário aprova → Widget stat aparece

---

## Decisões de design

| Decisão | Escolha | Motivo |
|---|---|---|
| Tipos de widget gerados | `stat` e `text` | Flexível o suficiente para 99% dos casos |
| Mecanismo de sandbox | RestrictedPython + subprocess | AST-only tem bypasses conhecidos (ver Pitfalls) |
| Timeout | `subprocess.run(timeout=3)` + `kill` | mata o processo filho de verdade; portável (Windows + Linux/Pi) |
| Catálogo | Sim, mas opcional (usuário decide) | Valor acadêmico alto + reutilização de tokens |
| Erro no `on_tick` | Widget congela no último valor + `_dynamic_error` | Não quebra a UI |
| `refresh_interval` | LLM decide, informa usuário no texto | Transparência + controle |
| Aprovação | Sempre obrigatória (nunca auto_approve=true) | Segurança + Human-in-the-loop |

---

## Arquitetura de segurança (camadas)

A pesquisa mostrou que **AST-only é insuficiente** — existem bypasses via `__class__.__mro__`,
format strings, generators e metaclasses. A solução com 3 camadas:

```
Camada 1 — AST pré-check (rápida, rejeita óbvios)
  → Bloqueia: exec, eval, compile, __import__, open, socket, subprocess
  → Bloqueia: imports não-permitidos
  → Bloqueia: acesso a __dunder__ attributes
  → Bloqueia: while True sem break explícito

Camada 2 — RestrictedPython compile_restricted()
  → Reescreve AST antes de compilar (Zope Foundation, usado em Plone há décadas)
  → Substitui toda operação de atributo por guardas: _getattr_, _getitem_, _getiter_
  → restricted_globals: whitelist explícita de builtins seguros
  → Bloqueia __builtins__ completamente

Camada 3 — subprocess isolado, morto no timeout
  → Execução em processo filho separado (sandbox_child.py)
  → Timeout de 3s via subprocess.run(timeout=) → kill (mata loop CPU-bound; portável)
  → Resultado via stdout JSON — sem referências compartilhadas
```

**Humano como camada 4:** O modal de aprovação é a última linha de defesa de produto e
governança. Ele não bloqueia a primeira execução isolada, necessária para validar o resultado
inicial; bloqueia a persistência/exposição no layout e os ticks futuros. A segurança técnica
continua dependendo das três camadas anteriores, não de uma revisão humana.

### Whitelist de builtins permitidos

```python
SAFE_BUILTINS = {
    # Tipos básicos
    'str', 'int', 'float', 'bool', 'list', 'dict', 'set', 'tuple',
    # Funções puras
    'len', 'range', 'enumerate', 'zip', 'map', 'filter', 'sorted',
    'min', 'max', 'sum', 'abs', 'round', 'pow',
    # Conversão
    'repr', 'str', 'chr', 'ord',
    # Outros seguros
    'isinstance', 'hasattr', 'getattr',  # _getattr_ guarda mesmo assim
}

ALLOWED_IMPORTS = {'math', 'datetime', 'json', 're', 'string', 'collections', 'decimal'}

MAX_LINES = 50
MAX_NODES = 200  # complexidade total da AST
```

---

## Contrato da função `generate()`

O LLM deve gerar EXATAMENTE uma função chamada `generate()` sem argumentos:

```python
# Exemplo válido — widget stat
from datetime import date

def generate():
    today = date.today()
    birthday = date(today.year, 10, 15)
    if birthday < today:
        birthday = date(today.year + 1, 10, 15)
    delta = (birthday - today).days
    return {
        "type": "stat",
        "id": "dynamic_birthday",
        "label": "Aniversário",
        "value": str(delta),
        "unit": "dias"
    }
```

```python
# Exemplo válido — widget text
from datetime import datetime

def generate():
    now = datetime.now()
    weekdays = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
    day = weekdays[now.weekday()]
    return {
        "type": "text",
        "id": "dynamic_day_greeting",
        "label": "Dia",
        "content": f"{day}, {now.strftime('%d/%m')} — {now.strftime('%H:%M')}"
    }
```

### Campos do retorno de `generate()`

| Campo | Obrigatório | Tipo | Descrição |
|---|---|---|---|
| `type` | Sim | `"stat"` \| `"text"` | Tipo do widget |
| `id` | Sim | string | Deve começar com `dynamic_` |
| `label` | Sim | string | Label exibido no device |
| `value` | Para stat | string | Valor principal |
| `unit` | Não | string | Unidade (ex: "dias", "kg") |
| `content` | Para text | string | Conteúdo textual livre |

---

## Campos internos no `layout.json`

Campos com `_` são internos (convenção do projeto com `_source_plugin`):

```json
{
  "type": "stat",
  "id": "dynamic_birthday_abc12",
  "label": "Aniversário",
  "value": "147",
  "unit": "dias",
  "_source_plugin": "ai_dynamic",
  "_dynamic_code": "from datetime import date\n\ndef generate():\n    ...",
  "_dynamic_description": "Conta dias até 15/10",
  "_refresh_interval": 86400,
  "_dynamic_error": null
}
```

`validate_widget()` em `widget_models.py` só verifica `id` e `type` — campos `_*` passam
livremente, sem necessidade de mudança no validador.

---

## Arquivos a criar/modificar

### Novos arquivos

```
services/nexus-core/
├── ast_sandbox.py          # Camadas 1+2: pré-check AST + RestrictedPython
└── plugins/
    └── ai_dynamic.py       # O plugin (herda BasePlugin)

dynamic_plugins/
└── catalog.json            # Criado automaticamente na primeira aprovação

apps/desktop/src/components/widgets/
└── DynamicPluginReviewModal.tsx   # Modal de aprovação com syntax highlight
```

### Modificações necessárias

| Arquivo | O que muda | Esforço |
|---|---|---|
| `plugins/__init__.py` | Import + registro de AiDynamicPlugin | 2 linhas |
| `prompts/system_prompt.py` | Instrução de quando usar + catálogo | ~20 linhas |
| `api_routes.py` | Endpoint `POST /api/dynamic_catalog/save` | ~15 linhas |
| `apps/desktop/src/components/layout/RightPanel.tsx` | Detecta `plugin_namespace=="ai_dynamic"` → abre modal especial | ~30 linhas |
| `apps/desktop/src/hooks/useChatService.ts` | `OP_ICONS` + `buildWidgetAutoMsg` para ai_dynamic | ~10 linhas |

**Não precisam mudar:** `llm.py`, `chat_service.py`, `layout_ops.py`, `main.py`,
`nexus_context.py`, `api_routes.py` (exceto o endpoint de catálogo).

---

## Tool schema para o Gemini

```python
def get_tool_schema(self) -> dict:
    return {
        "name": "ai_dynamic_create",
        "description": (
            "Cria um widget customizado quando NENHUM plugin existente resolve o pedido. "
            "Use APENAS para lógica de computação pura (cálculos de data, conversões, "
            "formatação de dados estáticos). NÃO use se precisar de internet, sistema "
            "de arquivos, ou APIs externas — use http_monitor para isso."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "code": {
                    "type": "STRING",
                    "description": (
                        "Código Python com uma função generate() que retorna dict com "
                        "type ('stat' ou 'text'), id (começa com 'dynamic_'), label e value/content. "
                        "Imports permitidos: math, datetime, json, re, string, collections. "
                        "Máximo 50 linhas. Sem I/O, sem exec/eval, sem __dunder__."
                    )
                },
                "label": {
                    "type": "STRING",
                    "description": "Label do widget exibido no device"
                },
                "description": {
                    "type": "STRING",
                    "description": "Descrição do que o widget faz (para o catálogo)"
                },
                "refresh_interval": {
                    "type": "INTEGER",
                    "description": (
                        "Segundos entre atualizações automáticas. "
                        "0 = estático. 60 = 1 min. 3600 = 1h. 86400 = 1 dia."
                    )
                }
            },
            "required": ["code", "label", "description", "refresh_interval"]
        }
    }
```

---

## Fluxo de `execute()`

```python
async def execute(self, action: str, args: dict) -> PluginResult:
    if action != 'create':
        return {'status': 'error', 'message': f"Ação desconhecida: {action}"}

    code = args.get('code', '')
    label = args.get('label', 'Widget Dinâmico')
    description = args.get('description', '')
    refresh_interval = args.get('refresh_interval', 0)

    # Camada 1+2: Sandbox
    sandbox_result = validate(code)  # ast_sandbox.py
    if not sandbox_result['safe']:
        return {
            'status': 'error',
            'message': f"Código rejeitado: {', '.join(sandbox_result['violations'])}"
        }

    # Primeira execução em subprocesso isolado forma o valor inicial. O
    # chat_service mantém o layout candidato fora do estado persistido até a
    # decisão humana de risco alto.
    initial_data = await execute_generate_isolated(code)
    widget_id = f"dynamic_{uuid.uuid4().hex[:8]}"
    widget = {
        'type': 'stat',           # padrão; generate() pode retornar 'text'
        'id': widget_id,
        'label': label,
        'value': str(initial_data.get('value', '')),
        '_source_plugin': 'ai_dynamic',
        '_dynamic_code': code,
        '_dynamic_description': description,
        '_refresh_interval': refresh_interval,
        '_dynamic_error': None,
        '_ast_analysis': sandbox_result['checks'],  # enviado pro frontend
    }

    return {'status': 'success', 'widget': widget}
```

---

## Fluxo de `on_tick()`

```python
async def on_tick(self, widget: dict) -> dict:
    refresh = widget.get('_refresh_interval', 0)
    if refresh == 0:
        return widget  # widget estático, não atualiza

    code = widget.get('_dynamic_code')
    if not code:
        return widget

    # Verifica se passou tempo suficiente desde última execução
    last_run = widget.get('_last_run_ts', 0)
    if time.time() - last_run < refresh:
        return widget

    # Executa em subprocess com timeout (mata o filho se estourar)
    result = await execute_generate_isolated(code, timeout=3.0)

    if result['success']:
        widget.update(result['widget'])
        widget['_dynamic_error'] = None
        widget['_last_run_ts'] = time.time()
    else:
        widget['_dynamic_error'] = result['error']
        # Mantém último valor — não sobrescreve value/content

    return widget
```

---

## Catálogo (`dynamic_plugins/catalog.json`)

```json
{
  "version": 1,
  "plugins": [
    {
      "id": "dynamic_birthday_countdown",
      "description": "Conta dias até uma data de aniversário configurável",
      "code_hash": "sha256:abc123...",
      "code": "from datetime import date\n\ndef generate():\n    ...",
      "created_at": "2026-04-02T14:30:00",
      "use_count": 3
    }
  ]
}
```

**Regras:**
- Máximo 50 plugins (LRU por `use_count`)
- Código salvo apenas após aprovação explícita do usuário
- `code_hash` para detectar duplicatas
- Catálogo injetado no system prompt em `build_full_prompt()` se não vazio

### Injeção no system prompt

```python
# Em prompts/system_prompt.py — build_full_prompt()
if catalog_entries:
    catalog_ctx = "\n\nPLUGINS DINÂMICOS JÁ APROVADOS (reutilize antes de gerar novo):\n"
    for p in catalog_entries[:10]:  # top 10 por use_count
        catalog_ctx += f"- {p['id']}: {p['description']}\n"
    prompt += catalog_ctx
```

---

## Frontend — DynamicPluginReviewModal

O `RightPanel.tsx` detecta `plugin_namespace === 'ai_dynamic'` e abre o modal especial
**em vez** do card de aprovação padrão.

### Props

```typescript
interface DynamicPluginReviewModalProps {
  code: string
  astAnalysis: {
    safe: boolean
    violations: string[]
    checks: {
      no_dangerous_imports: boolean
      no_blocked_calls: boolean
      no_dunder_access: boolean
      within_line_limit: boolean
      within_complexity_limit: boolean
    }
  }
  label: string
  description: string
  onApprove: () => void
  onReject: () => void
  onRegenerate: (feedback: string) => void
}
```

### Comportamento

- Mostra código com syntax highlighting (biblioteca `highlight.js` ou `prism-react-renderer`)
- Mostra checklist da análise AST: ✅ / ❌ para cada verificação
- Botão "Aprovar" só habilitado se `astAnalysis.safe === true`
- Botão "Rejeitar" — descarta
- Botão "Pedir regeneração" — campo de texto com feedback + envia como mensagem no chat
- Após aprovar: pergunta "Salvar no catálogo para reutilizar?" (sim/não)

---

## Métricas

Python emite `sandbox_verdict` para cada estágio real: `static_ast`,
# `restricted_python` e, se alcançado, `isolated_runtime`. HTML não recebe um
# veredito fictício de sandbox Python: ao final de lint, checagem de comandos e
# eventual autocrítica, emite apenas `html_widget_generated`.

Decisões humanas são emitidas somente pelo backend ao consumir
`POST /api/widget-decisions/{proposal_id}`; o desktop não pode inserir eventos arbitrários.
Todas as linhas novas usam o envelope versionado em `logs/metrics.v1.jsonl`.

---

## Ordem de implementação

1. **`ast_sandbox.py`** — pré-check AST + RestrictedPython compile
   - Escrever testes: 5 casos seguros + 5 casos maliciosos
   - Testar em `python -c "from ast_sandbox import validate; print(validate('...'))"` 

2. **`plugins/ai_dynamic.py`** — plugin com execute() + on_tick()
   - Registrar em `plugins/__init__.py`
   - Testar via `/api/quick_action` e `/api/chat`

3. **`prompts/system_prompt.py`** — instrução + catálogo no prompt
   - Testar que o LLM chama `ai_dynamic_create` quando apropriado

4. **`DynamicPluginReviewModal.tsx`** — modal com código + AST
   - Integrar em `RightPanel.tsx`
   - Testar aprovação → widget no layout

5. **Catálogo** — endpoint save + injeção no prompt
   - Testar que o LLM reutiliza plugin do catálogo na segunda request

---

## Pitfalls conhecidos

| Problema | Causa | Mitigação |
|---|---|---|
| Bypass AST via `'__import__'` string | AST não vê strings como código | RestrictedPython bloqueia via restricted_globals |
| `signal.alarm` não existe no Windows | API Linux-only | `subprocess.run(timeout=)` mata o filho — portável |
| `resource.setrlimit` não existe no Windows | API Linux-only | Ignorar no Windows; funciona no Pi (Linux) |
| LLM gera `id` sem prefixo `dynamic_` | Prompt incompleto | Validar no execute() e adicionar prefixo se ausente |
| `generate()` retorna tipo diferente de `stat`/`text` | LLM livre | Validar retorno e fazer fallback para `stat` |
| Catálogo com código desatualizado | Não há invalidação automática | `use_count` para LRU; usuário pode deletar via chat |
| Widget dinâmico some após restart | `_dynamic_code` não persiste | Já está no layout.json via campos `_*` — funciona automaticamente |

---

## Referências acadêmicas (TCC)

- **RestrictedPython** (Zope Foundation) — sandbox Python leve via reescrita de AST
- **ToolBench/ToolLLM** (Qin et al., 2023, Tsinghua) — catálogo de ferramentas via Function Calling
- **Gorilla** (Patil et al., 2023, UC Berkeley) — RAG para seleção de tool schema
- **Open Interpreter** — padrão "Human approves before execution" (50k+ stars)
- **E2B** — estado da arte em sandbox para código gerado por LLM (Firecracker microVM)
- **Home Assistant + LLM** — validação da arquitetura LLM→Function Calling→IoT
