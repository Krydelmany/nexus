# Nexus — Arquitetura Técnica

> Fonte de referência para entender **como as partes do Nexus se conectam**.
> Este documento descreve fluxos, responsabilidades e invariantes arquiteturais.
> Para contratos exatos de tipos, endpoints e funções, o código é a fonte final.
>
> Última reorganização: 2026-08-07.

---

## 1. Visão geral

O Nexus é uma interface IoT reconfigurável por linguagem natural. Um app desktop recebe a intenção do usuário, o backend Python usa um LLM para escolher operações/plugins, o layout resultante é persistido e distribuído em tempo real para um Raspberry Pi com touchscreen.

As responsabilidades principais são separadas assim:

| Camada | Responsabilidade | Localização |
|---|---|---|
| Device | Renderizar o layout no Raspberry Pi e capturar interações touch | `apps/device` |
| Desktop | Chat, configuração, aprovação, galeria, perfis e métricas | `apps/desktop` |
| Contratos compartilhados | Tipos e geometria usados pelos frontends | `packages/shared-types` |
| Backend | Orquestração, plugins, persistência, runtime e segurança | `services/nexus-core` |
| LLM | Interpretar intenção e produzir tool calls/briefings | `services/nexus-core/llm.py` + `prompts/` |

Para a visão de produto/TCC e inventário funcional, ver [`TCC_OVERVIEW.md`](TCC_OVERVIEW.md).

---

## 2. Estrutura lógica do backend

Os arquivos centrais do backend têm responsabilidades distintas:

| Arquivo / área | Papel |
|---|---|
| `main.py` | Inicialização FastAPI + Socket.IO, registro dos plugins e runtime |
| `nexus_context.py` | Estado compartilhado do processo (`NexusContext`) |
| `api_routes.py` | Superfície REST |
| `socket_handlers.py` | Eventos Socket.IO e ações vindas do device |
| `chat_service.py` | Orquestração da requisição de chat até a operação de layout |
| `llm.py` | Integração com Gemini e schemas/meta-tools |
| `prompts/` | Construção dos prompts do orquestrador e do gerador HTML |
| `layout_ops.py` | Operações de alto nível sobre o layout |
| `layout_grid.py` | Algoritmos puros de posicionamento/colisão/compactação |
| `layout_store.py` | Persistência atômica e histórico do layout |
| `widget_models.py` | Contratos/validação de widgets no backend |
| `command_registry.py` | Registro de comandos reais que botões podem disparar |
| `risk.py` | Classificação de risco e política de auto-approve |
| `metrics.py` + `telemetry_schema.py` | Telemetria v1 em JSON Lines, validação de envelope e writer assíncrono |
| `plugins/` | Capacidades extensíveis do Nexus |

Segurança não é duplicada aqui. Threat model, sandbox, autenticação e tiers de confiança ficam em [`SECURITY_TIERS.md`](SECURITY_TIERS.md) e, para o `ai_dynamic`, em [`../services/nexus-core/DESIGN_AI_DYNAMIC.md`](../services/nexus-core/DESIGN_AI_DYNAMIC.md).

---

## 3. Fluxo principal: chat → layout → device

O caminho normal de uma solicitação feita pelo desktop é:

```text
Desktop
  POST /api/chat ou /api/chat/stream
        ↓
chat_service.py
  monta contexto atual + perfil
        ↓
llm.py / prompts/
  LLM retorna texto e/ou tool call
        ↓
plugin.execute(...) ou operação de layout
        ↓
layout_ops.py
  valida/aplica a mudança em memória
        ↓
risk.py
  determina auto_approve / revisão humana
        ↓
auto-aprovado → layout_store.py
revisão humana → POST /api/widget-decisions/{proposal_id}
        ↓
layout_store.py
  persiste layout
        ↓
Socket.IO config_update
        ↓
Device + Desktop recebem o novo layout
```

Pontos importantes:

- o LLM **não é a camada de persistência**;
- plugins geram dados/capacidades, enquanto `layout_ops.py` centraliza mutações estruturais do layout;
- mudanças de maior risco podem exigir aprovação antes de serem persistidas;
- o device recebe o layout vigente por `config_update`, inclusive após reconexão.

Antes de montar ações obrigatórias, o roteamento distingue casos claros de conversa
e mensagens incompletas. Perguntas como “crie uma skin, mas qual você sugere?” e
fragmentos como “faz o” recebem texto, sem schemas de execução nem reparo automático
de chamadas; o contrato do turno também bloqueia operações retornadas indevidamente.
O modelo escreve a sugestão ou o esclarecimento usando o histórico. Respostas como
“faz o 2” e “coloque qual você sugere” retomam a oferta imediata para resolver a
escolha, sem autorizar um cartão extra. O default de recomendação em pedidos compostos
só vale quando o usuário pede explicitamente esse cartão adicional.
O cliente LLM rejeita o lote inteiro se o modelo retornar uma ferramenta que não
foi oferecida naquele turno, tanto no chat normal quanto no streaming.
Para a skin sintetizada pelo contrato com uma única criação compatível, a ordenação
preserva os ajustes de tamanho e aplica a skin antes da próxima criação, mantendo
o alvo de `__last_added__`. Isso não substitui um plano por item para múltiplas skins.

---

## 4. Geração em dois estágios para HTML

O Nexus separa decisão e geração visual para evitar inflar o prompt principal.

### Estágio 1 — orquestrador

`build_full_prompt()` reúne identidade, regras centrais e contextos dinâmicos. O modelo decide **o que fazer** e produz tool calls/briefings.

Quando uma operação precisa de HTML, o orquestrador não escreve o documento HTML completo. Ele produz um briefing (`brief`, `change_brief` ou `skin_brief`).

### Estágio 2 — gerador HTML

`chat_service._execute_function_calls()` chama `llm.generate_widget_html()` com o prompt dedicado de geração. O HTML gerado é então reinserido nos argumentos antes da execução normal da operação/plugin.

Isso mantém responsabilidades separadas:

```text
intenção do usuário
      ↓
orquestrador
  "qual operação?"
      ↓
briefing visual
      ↓
gerador HTML
  "como renderizar?"
      ↓
validação / sandbox / operação existente
```

`NEXUS_HTML_MODEL` pode selecionar um modelo específico para o segundo estágio; na ausência de configuração válida, o modelo ativo é usado.

### Prazos, fallback e circuito dos providers

Cada turno do orquestrador tem prazos: `NEXUS_LLM_EVENT_TIMEOUT_S` limita a espera por qualquer evento do stream (inclusive o primeiro token) e `NEXUS_LLM_TURN_BUDGET_S` limita todas as tentativas de um turno contra um mesmo provider. As tentativas seguem com espera crescente (1s, 2s, 4s) e trocam para o modelo de reserva do provider.

Quando o provider ativo falha de vez, `NEXUS_LLM_FALLBACK_PROVIDER` assume o turno. `llm_health.py` guarda as falhas seguidas de cada provider: com `NEXUS_LLM_CIRCUIT_THRESHOLD` falhas o circuito abre, o `llm.py` vai direto ao provider de reserva (evento `llm_circuit_skip`, aviso no diário de Atividade) e, passado `NEXUS_LLM_CIRCUIT_COOLDOWN_S`, uma chamada de teste decide se o provider volta. O circuito só roteia: sem fallback configurado o provider ativo continua sendo tentado, e se o reserva falhar o ativo é tentado mesmo assim. Só falhas do provider (exceção, timeout, chave, cota) contam; vazamento de tool call e bloqueios de segurança são problema do modelo e não abrem o circuito. Trocar de provider ou de modelo na tela de Configurações zera o circuito. As chamadas sem tools (geração e refino de HTML) usam o mesmo fallback e o mesmo circuito; quando a falha é de conta (créditos, chave, cota) o chat mostra essa causa em vez de "tente de novo".

### Seleção de tools e roteamento semântico opcional

`tool_selection.select_tool_schemas()` é um roteador conservador de regex: ele não decide a ação, apenas remove schemas claramente irrelevantes e preserva todas as tools quando não reconhece a intenção.

Quando `TYPESAFE_API_KEY` está configurada (e `NEXUS_TYPESAFE_ENABLED` não é `0`), `typesafe_router.judge_turn()` faz uma única chamada em lote ao System One/Jev perguntando se o turno é conversa e qual ação/domínio de criação foi pedido. O resultado é aditivo: em intenções que a regex reconheceu, acrescenta candidatos confiantes (nunca remove tools já selecionadas); em turnos não reconhecidos, força resposta em texto para conversa ou estreita o fallback global para a família de tools correspondente. Sem chave, com timeout ou em falha da API, o comportamento é exatamente o anterior — a orquestração nunca depende da TypeSafe para funcionar.

### Redimensionamento adaptativo de HTML

Widgets HTML distinguem geometria de composição:

- mover ou aumentar sem pedir outras mudanças preserva o documento atual;
- pedir conteúdo, interação ou visual diferente regenera para o `size` final;
- reduzir área ou trocar fortemente a proporção gera uma composição compacta por padrão,
  salvo quando o usuário pede explicitamente apenas o redimensionamento;
- uma variante já gerada para o tamanho de destino é reutilizada sem nova chamada ao LLM.

`_html_variants` guarda os documentos por `WidgetSize`, e
`_html_variant_active` identifica para qual tamanho o HTML exibido foi realmente
projetado. Essa distinção evita registrar um documento apenas esticado como se fosse uma
variante nativa. `_state` e `_config` permanecem únicos e compartilhados: alternar entre
2×2 e tela cheia conserva progresso e preferências. Uma edição sem mudança de tamanho
invalida variantes semanticamente antigas; uma adaptação entre tamanhos preserva a
versão de origem para permitir retorno instantâneo.

Mudanças de conteúdo dos prompts devem atualizar `PROMPT_VERSION`. O fluxo de avaliação está documentado em [`DEVELOPMENT.md`](DEVELOPMENT.md).

---

## 5. Sistema de plugins

Plugins implementam capacidades do Nexus e derivam de `BasePlugin`.

O contrato essencial inclui:

- `namespace`: identificador do plugin;
- `get_tool_schema()`: schema de criação exposto ao LLM, quando aplicável;
- `execute(action, args)`: execução de uma ação;
- `widget_type`: tipo de widget principal, quando houver;
- `is_singleton`: se apenas uma instância pode existir;
- `get_widget_sizes()`: tamanhos suportados;
- `get_actions()`: comandos de controle que entram no Command Registry.

Duas extensões são detectadas por convenção:

- `on_tick(widget)` para atualização periódica;
- `attach_runtime(ctx, sio)` para plugins que precisam acessar runtime/contexto/broadcast.

Plugins são registrados em `plugins/__init__.py`. `WIDGET_TYPE_TO_PLUGIN` e `SINGLETON_NAMESPACES` são derivados no startup por `register_plugins()`; não devem ser mantidos manualmente como listas paralelas.

O inventário de plugins existentes fica em [`TCC_OVERVIEW.md`](TCC_OVERVIEW.md), evitando duplicar uma lista que muda com frequência.

---

## 6. Command Registry

`command_registry.py` é a fonte central dos comandos que um botão/deck pode disparar.

A distinção importante é:

- **tools de criação**: expostas ao LLM por `get_tool_schema()`;
- **ações de controle**: declaradas em `get_actions()` e agregadas no Command Registry.

O registro é consumido pelo prompt, pelo plugin de controles e pelas validações de widgets dinâmicos. Isso impede que o LLM invente comandos `namespace.action` inexistentes.

Ações `global` podem ser usadas diretamente em decks. Ações `instance` dependem de uma instância específica de widget e não são equivalentes a comandos globais.

---

## 7. Runtime e tick loop

`runtime.py` mantém o ciclo periódico do backend. A cada tick, o runtime percorre widgets que possuem um plugin responsável e chama `on_tick()` quando disponível.

Fluxo conceitual:

```text
layout atual
   ↓
resolve plugin por _source_plugin ou tipo
   ↓
plugin.on_tick(widget)
   ↓
estado mudou?
   ├─ não → nenhuma transmissão
   └─ sim → config_update para os clientes
```

Chamadas de plugin no tick são isoladas com timeout para impedir que uma integração lenta bloqueie indefinidamente o ciclo.

### Capability Broker experimental

`services/nexus-core/capability_broker/` contém a fronteira local criada para o caso
`thermal-guardian`. Ela ainda não é chamada pelo tick loop legado: o runner experimental
em `package_runtime/` executa o pacote humano por ciclo e envia seus bytes JSON
`CapabilityRequestV01` a uma instância ligada ao grant ativo.
O broker resolve apenas o `ProviderBindingV01` aprovado, aplica a `RuntimePolicyV01` e
devolve `CapabilityResponseV01`; objetos de adapter permanecem no host.

Fake adapters, schemas, decisões de safe state e limites estão documentados em
[`experiments/capability-broker-v0.1.md`](experiments/capability-broker-v0.1.md). O canal
concreto está em
[`experiments/thermal-guardian-human-v0.1.md`](experiments/thermal-guardian-human-v0.1.md);
a criação/revogação persistente do grant pertence ao lifecycle da #25.

`assurance/` reutiliza esse canal com snapshots únicos, cenários host-owned e fakes locais.
O harness executa as políticas de pré-instalação e runtime separadamente: B1 carrega cópias
independentes e B2 deriva do spec. O caminho normal de grants continua exigindo a derivação;
políticas experimentais nunca entram por endpoint/tick. Evidências, oráculos, telemetria e
limites de medição estão em
[`experiments/assurance-runner-v0.1.md`](experiments/assurance-runner-v0.1.md).

`package_lifecycle/` implementa os checkpoints C1/C2 da #25: inventário exato do pacote,
captura segura de dois arquivos e armazenamento local recuperável em `generated_plugins/`.
SQLite mantém registros e journal transacional; staging é sincronizado antes da publicação
por hash e do commit. A abertura reconcilia integridade e preserva órfãos. A CLI local
expõe apenas armazenamento, verificação e retirada (`draft/quarantined/retired`): não há
aprovação, grants persistentes, ativação ou integração com o tick/API neste checkpoint.
Detalhes e testes em [`experiments/package-lifecycle-v0.1.md`](experiments/package-lifecycle-v0.1.md).

---

## 8. Ações vindas do device

Interações no Raspberry Pi usam `button_press` via Socket.IO:

```text
touch no device
   ↓
button_press { command, args, source? }
   ↓
socket_handlers.py
   ↓
Command Registry / plugin responsável
   ↓
plugin.execute(...)
   ↓
widget_update, feedback global ou erro
```

Atualizações de widget podem gerar novo `config_update`. Ações globais sem widget usam `action_feedback` para devolver resultado ao cliente que iniciou a ação.

---

## 9. Layout e geometria

A tela física do device é o canvas canônico de **800×480**.

A geometria compartilhada do frontend deve partir de `GRID_GEOMETRY`, `SIZE_HEIGHT` e `calcWidgetWidth` em `packages/shared-types/src/index.ts`. O backend possui os valores necessários para informar o prompt de layout; mudanças de geometria precisam manter esses dois lados coerentes.

Características atuais:

- quatro linhas fixas no grid;
- sem expansão/scroll normal do layout do device;
- widgets são posicionados por coluna/linha e tamanho;
- `GridFullError` representa uma tentativa de inserir algo que não cabe;
- `compact_layout()` implementa a "gravidade" após operações que deixam lacunas.

A compactação ocorre em operações estruturais como remoção, mudança de colunas ou redimensionamento. Movimentações puras e swaps preservam a intenção posicional do usuário.

---

## 10. Contratos compartilhados

`packages/shared-types/src/index.ts` é a referência de tipos compartilhados entre os frontends, incluindo:

- `WidgetType` e widgets concretos;
- `WidgetSize`;
- `DeviceLayout`;
- payloads de ação/configuração;
- geometria do device.

O backend espelha os contratos necessários em `widget_models.py` e nas validações de layout. Quando um contrato frontend↔backend muda, os dois lados devem ser revisados juntos.

Não mantenha cópias completas das interfaces TypeScript neste documento: os tipos reais mudam mais rápido que a explicação arquitetural.

---

## 11. Persistência e estado

O Nexus mantém diferentes estados locais com responsabilidades separadas:

| Estado | Responsável | Persistência típica |
|---|---|---|
| Layout | `layout_store.py` | `layout.json` + histórico |
| Estado interativo de HTML | `html_widget_state.py` + `layout_store.py` | `_state` do widget em `layout.json`, sem criar entrada de undo |
| Perfis | `user_profile_store.py` | `user_profile.json` |
| Skins | `skins_store.py` | `skins.json` |
| Ações Tier 2 | `system_actions_store.py` | `system_actions.json` |
| Métricas v1 | `metrics.py` + `telemetry_schema.py` | `logs/metrics.v1.jsonl` |
| Métricas legadas (somente leitura/migração) | scripts de migração | `logs/metrics.jsonl` |

Arquivos de estado local/configuração sensível são ignorados pelo Git e não devem ser tratados como fonte de verdade do repositório.

### Reconexão

Ao registrar um novo cliente (`device` ou `desktop`), o backend envia o layout atual imediatamente. A persistência existe para que reiniciar o processo não signifique reconstruir o painel manualmente.

### Estado de widgets HTML

`_config` guarda parâmetros escolhidos nos modais de configuração. `_state` é separado e
guarda dados produzidos dentro do iframe, como itens marcados, cartões e traços vetoriais.

O iframe continua sem `localStorage`, rede ou `allow-same-origin`. Ele solicita gravação
por `nexus_state_save`; o device identifica o iframe de origem, valida o JSON, aplica
debounce e envia `html_widget_state_save`. O backend valida novamente, limita o payload a
128 KiB e persiste sem poluir o histórico estrutural. Ao carregar, o iframe recebe
`nexus_state_restore`. Estado não interativo ou efêmero permanece apenas em memória.

---

## 12. Perfis de usuário

O perfil ativo é persistido pelo backend e incorporado ao contexto do LLM para novas solicitações.

Troca de perfil:

```text
POST /api/user_profile/active
       ↓
user_profile_store.set_active()
       ↓
user_profile_changed
       ↓
próximas chamadas ao LLM usam o novo perfil
```

Widgets já existentes não são necessariamente regenerados apenas porque o perfil mudou. O tema derivado do perfil é tratado separadamente por `profile_theme.py`/`profile_events.py`.

A descrição dos perfis demonstrativos e sua função no TCC fica em [`TCC_OVERVIEW.md`](TCC_OVERVIEW.md).

---

## 13. Skins HTML

`media_player` e `system_monitor` podem receber `_skin_html` para trocar a apresentação sem substituir a lógica do widget.

Dados reais chegam ao HTML via `postMessage`. A biblioteca de skins é persistida por `skins_store.py`, e o LLM pode solicitar aplicação/remoção por operações de layout.

A arquitetura mantém **estado/lógica do widget** separado de **tema visual HTML**, permitindo skins reaproveitáveis.

---

## 14. Frontend

### Device

O device é responsável por:

- receber `config_update`;
- renderizar o grid no palco 800×480;
- renderizar o componente correspondente a cada widget;
- enviar interações via Socket.IO;
- apresentar feedback de ações.

`useDeviceController.ts` concentra conexão/estado/dispatch do device.

**Aparência do device.** A escolha mora no Core (`device_settings_store.py`, `GET/PUT /api/device/settings`), porque o device é outro aparelho. "Igual ao desktop" usa o último modo que o desktop informou ao trocar de tema. No modo claro, `DEVICE_THEME_TOKENS_LIGHT` é aplicado no wrapper do `DeviceScreen`; Mídia, Clima, widgets HTML e skins continuam escuros (pintam a própria imagem ou têm cores próprias). O tema do perfil (acessibilidade) vem por cima dos dois modos.

**Aura de atividade.** O backend emite `device_activity` (`device_activity.py`) ao começar e terminar o chat do assistente, a aplicação/remoção de skin e o desfazer/refazer de layout. O payload não leva conteúdo: `{id, phase: start|end|error, kind, target_widget_id}`. No device, `utils/activityController.ts` transforma esses eventos numa visão simples (`idle`, `working`, `done`, `error`): só acende depois de 250 ms (operações curtas não piscam), funde atividades simultâneas (skin > layout > chat), se despede por 900 ms e tem prazo de segurança de 20 s caso o `end` se perca. Quando o `kind` é `skin`, o `target_widget_id` recebe também um anel de luz na borda (`.widget-ring`). A troca de skin é um fade cruzado de 400 ms (`SkinFrame.tsx`, `utils/skinLayers.ts`): a skin nova carrega escondida, recebe o estado do widget e só então aparece por cima da antiga, em vez de recarregar o iframe num corte seco. `ActivityAura.tsx` desenha uma luz nas bordas da tela usando só `transform`/`opacity` e fica parada com "reduzir movimento" ou se o aparelho não sustentar a animação. `DeviceStage.tsx` mantém a geometria física e o comportamento de scale-to-fit em desenvolvimento.

O device também consome `user_profile_changed` (emitido ao registrar e a cada troca de perfil) para
mostrar o perfil ativo na régua superior — `DeviceStatusBar.tsx` — junto de conexão
(`connected`/`reconnecting`/`offline`; a marca do Nexus faz o papel de LED) e relógio. A contagem
de widgets só aparece com `?debug` na URL. Sem widgets, a tela mostra
`DeviceIdlePanel.tsx`: relógio grande, data, estado da conexão e, se `VITE_DESKTOP_URL` estiver
definida, um QR para abrir o desktop.

### Desktop

O desktop separa responsabilidades em hooks menores:

- `useDesktopController.ts`: composição/orquestração;
- `useSocketConnection.ts`: lifecycle da conexão;
- `useChatService.ts`: chat, LLM e ações pendentes;
- `useUserProfile.ts`: perfis.

O desktop também contém galeria de widgets, previews, aprovação de conteúdo dinâmico, skins e métricas.

O `SERVER_URL` é configurável por `VITE_BACKEND_URL`, com fallback local.

---

## 15. Superfície REST

A definição exata vive em `services/nexus-core/api_routes.py`. Os grupos principais atualmente são:

- chat síncrono e streaming (`/api/chat`, `/api/chat/stream`);
- aplicação/consulta/histórico/rollback de layout;
- quick actions e ações diretas de widget (`/api/widget/remove`, `/api/widget/resize`, `/api/widget/move`, `/api/widget/config`);
- seleção de modelo/provider (`/api/model`, `/api/provider`);
- perfis e preview de tema;
- skins;
- catálogo de apps e ícones (`/api/apps`, `/api/app-icons/{slug}`);
- métricas/telemetria.

Ao documentar ou consumir um payload específico, confirme o schema no código/Pydantic em vez de copiar exemplos antigos deste arquivo.

---

## 16. Eventos Socket.IO

Os eventos centrais são definidos em `socket_handlers.py` e nos pontos de broadcast do backend. Os principais papéis são:

| Evento | Papel |
|---|---|
| `register` | Identificar o cliente e receber estado inicial |
| `config_update` | Distribuir layout/tema atualizados |
| `button_press` | Enviar uma interação do device ao backend |
| `html_widget_state_save` | Persistir estado JSON de um widget HTML identificado pelo device |
| `html_widget_state_update` | Sincronizar o snapshot persistido entre device e desktop |
| `action_feedback` | Resultado de uma ação global |
| `widget_pending` | Sinalizar operação assíncrona em andamento |
| `widget_pending_clear` | Limpar o estado pendente |
| `device_settings` | Aparência do device escolhida no desktop (`follow`/`light`/`dark`, já resolvida em `mode`) e luz de atividade |
| `device_activity` | Início/fim de uma operação em andamento (`chat`, `skin`, `layout`); o device acende a aura de tela cheia |
| `user_profile_changed` | Propagar troca de perfil |

Para payloads exatos, consulte o código e os tipos compartilhados.

---

## 17. Métricas e observabilidade

`metrics.py` registra eventos JSON Lines sem ficar no caminho crítico da aplicação. Eventos
novos são validados contra o envelope v1 e entram em `logs/metrics.v1.jsonl` por uma fila com
drain explícito no shutdown; o arquivo histórico `logs/metrics.jsonl` não recebe novas escritas.
Entre os eventos usados pelo sistema estão chamadas ao LLM, geração HTML, vereditos de sandbox,
decisões humanas, ações do usuário, ciclos de tick, saúde de APIs e mudanças de layout.
O fluxo experimental também ativa `pluginspec_validated`, `pluginspec_rejected` e
`capability_request_decided`; este último nunca inclui argumentos ou resultados do provider.

A observabilidade serve para:

- medir latência do LLM e dos plugins;
- acompanhar tokens de entrada/saída;
- comparar versões de prompt;
- detectar plugins lentos;
- produzir dados para avaliação do TCC.

Ferramentas relacionadas:

- `MetricsPanel.tsx`: dashboard no desktop;
- `scripts/analyze_metrics.py`: análise por CLI;
- `scripts/benchmark_capability_broker.py`: benchmark local/fake do broker, com ambiente
  explicitamente rotulado;
- `scripts/migrate_metrics_v1.py`: migração determinística do legado para um dataset separado,
  com hash e relatório de qualidade;
- `scripts/eval_prompt.py`: regressão de comportamento do prompt com LLM real.

Exemplo de análise do dataset novo:

```bash
cd services/nexus-core
python scripts/analyze_metrics.py --input logs/metrics.v1.jsonl
```

Para migrar o histórico, use caminhos de saída ainda inexistentes; o script não altera o arquivo
de entrada e não publica saída se encontrar uma linha inválida:

```bash
python scripts/migrate_metrics_v1.py \
  --input logs/metrics.jsonl \
  --output logs/metrics.legacy.v1.jsonl \
  --report logs/metrics.legacy.v1.report.json
```

Nunca registre senhas, tokens ou outras credenciais nas métricas.

---

## 18. Limites de plataforma

O plugin `media` funciona no Windows (SMTC/WinRT) e no Linux (MPRIS via playerctl, volume via pactl/wpctl/amixer, miniaturas com Pillow). A capacidade carrega nas duas plataformas; onde o backend do player está ausente, o plugin retorna erro estruturado em vez de capacidades silenciosas.

O isolamento e os limites de confiança de ações de sistema não devem ser inferidos apenas a partir desta diferença de plataforma; ver [`SECURITY_TIERS.md`](SECURITY_TIERS.md).

---

## 19. Regra de manutenção

Este documento deve explicar **relações e decisões arquiteturais**, não repetir o conteúdo de cada arquivo.

Ao alterar o projeto:

1. se mudou um contrato, atualize primeiro o código/tipos que são fonte de verdade;
2. se mudou um fluxo ou responsabilidade entre módulos, atualize este documento;
3. se mudou segurança, atualize `SECURITY_TIERS.md`/`DESIGN_AI_DYNAMIC.md`;
4. se mudou setup, testes ou procedimento de desenvolvimento, atualize `DEVELOPMENT.md`;
5. se mudou o que o produto/TCC é ou demonstra, atualize `TCC_OVERVIEW.md`.

Esse particionamento evita que `AGENTS.md` e `CLAUDE.md` voltem a virar manuais completos carregados em toda sessão de IA.
