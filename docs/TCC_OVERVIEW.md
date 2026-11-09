# Nexus — Visão Geral do TCC

> Documento de referência para a dupla. Atualizado junto com o código.  
> Para detalhes técnicos de implementação, ver `CLAUDE.md` na raiz do repositório.
>
> **Nota acadêmica — 2026-08-21:** a descrição funcional abaixo continua útil para o
> produto, mas a novidade ampla de UI generativa + Pi + perfil foi refutada. O escopo
> acadêmico ativo é a avaliação causal de policy drift definida no
> [North Star](TCC_NORTH_STAR.md) e no
> [pré-registro](experiments/policy-drift-preregistration.md).

---

## O que é o Nexus

O Nexus é uma **interface IoT reconfigurável em tempo real por linguagem natural**. Em vez de o usuário arrastar e soltar widgets manualmente, ele simplesmente digita ou fala o que quer — e um LLM (Large Language Model) orquestra o que aparece na tela do device.

O "device" é um **Raspberry Pi** com uma tela touchscreen funcionando como um Stream Deck inteligente. Um app desktop separado serve como painel de controle: é onde o usuário conversa com o LLM, aprova mudanças e monitora métricas.

**Exemplo de uso:** o usuário digita *"coloca um timer de 25 minutos e o monitor do sistema ao lado"* — o LLM interpreta, chama os plugins corretos, e os widgets aparecem no Pi em menos de 2 segundos, sem nenhum clique manual.

---

## Por que esse TCC é diferente

Todo Stream Deck comercial (Elgato, etc.) exige configuração manual: o usuário arrasta botões, define macros, escolhe ícones. Isso pressupõe familiaridade técnica e exige reconfiguração constante.

O Nexus inverte essa lógica:

| Stream Deck comum | Nexus |
|---|---|
| Interface estática, configurada manualmente | Interface gerada dinamicamente pelo LLM |
| Mesma tela para todos os usuários | Adapta-se ao perfil do usuário (idade, necessidades) |
| Requer conhecimento técnico para configurar | Linguagem natural como única interface |
| Hardware dedicado sem processamento próprio | Raspberry Pi com lógica local |
| Widgets visuais fixos | Widgets HTML gerados pelo próprio LLM |

Como demonstração de produto, a combinação de LLM, hardware real e adaptação de usuário
continua coerente. Ela **não deve ser apresentada como diferencial acadêmico por mera
combinação**: a literatura atual já contém antecedentes diretos para UI generativa
estruturada, adaptação por perfil e software gerado/validado em hardware físico.

## Escopo acadêmico ativo

O TCC passa a estudar um mecanismo específico cuja fundação contratual está implementada,
mas ainda não está integrada ao runtime atual:

> comparar políticas duplicadas entre predeploy/runtime com políticas derivadas de um
> `PluginSpec` canônico, sob drift deliberado, num `thermal-guardian` com DHT22 e LED no
> Raspberry Pi.

O núcleo causal é B1×B2. Binding por hash (B3) é extensão opcional; o fluxo legado B0 é
apenas descritivo. Haverá um pacote humano e um pacote produzido uma vez por LLM, ambos
congelados. Marketplace, PC Agent, múltiplos plugins, múltiplos LLMs e UI generativa como
claim ficam fora do caminho crítico.

O produto abaixo descreve o que já existe. A #23 entrega modelos e schemas do `PluginSpec`,
fixtures B1, derivações B2, binding B3 e operadores experimentais. A fundação local da #24
entrega protocolo, grants, monitor de políticas, FakeDht22/FakeLed, safe state, telemetria
e o pacote humano executado em subprocesso por ciclo. A #30 acrescenta runner local B1/B2,
fault injection, oráculos independentes e EvidenceManifest verificável
([detalhes](experiments/assurance-runner-v0.1.md)). C1/C2 da #25 já entregam inventário,
hashes e armazenamento transacional recuperável de versões em `draft`
([lifecycle](experiments/package-lifecycle-v0.1.md)). C3 acrescenta avaliação pelo host
e revisão explícita para persistir aprovação/grants da versão exata. Armazenar ou testar
não aprova automaticamente. C4 acrescenta ativação, snapshot em subprocesso, quarentena
e rollback condicionado com fakes. Catálogo/API, fluxo experimental integrado (C5), UI
de instalação e adapters físicos DHT22/LED continuam pendentes.

O runner registra também rejeições pré-suíte e erros do harness (#33). Seu analisador
audita cobertura e pareamento; contagens de cenários aprovados não são taxas causais de
false accept. A sequência atual está no [mapa das issues](GITHUB_ISSUES_OVERVIEW.md).

---

## As 5 Camadas do Projeto

A arquitetura é organizada em 5 camadas bem separadas:

### Camada 1 — Device (Raspberry Pi)
**O que é:** App React rodando na tela do Pi. Exibe o grid de widgets e processa toques/interações do usuário diretamente no hardware.

**Responsabilidade:** renderizar widgets, capturar eventos de toque e enviar comandos ao backend via Socket.IO. Não tem lógica de negócio — é puro display e input. Uma régua superior (30px) mostra conexão, perfil ativo e relógio; sem widgets ativos, a tela vira um painel de espera com relógio e QR opcional para o desktop.

**Tecnologia:** React 19 + TypeScript + Vite → porta 5173.

---

### Camada 2 — Desktop/Controle
**O que é:** App React rodando no computador do operador. É o painel de controle: chat com o LLM, aprovação de mudanças pendentes, seleção de perfil de usuário e dashboard de métricas.

**Responsabilidade:** interface de configuração e monitoramento. Não executa widgets — apenas controla o que aparece no Pi.

**Tecnologia:** React 19 + TypeScript + Vite → porta 5174.

---

### Camada 3 — Comunicação em Tempo Real
**O que é:** Camada de transporte entre device, desktop e backend. Usa Socket.IO para eventos em tempo real e REST para operações pontuais.

**Responsabilidade:** garantir que quando o backend muda o layout, tanto o Pi quanto o desktop recebem a atualização imediatamente (< 100ms).

**Tecnologia:** Socket.IO sobre FastAPI. Eventos principais: `config_update`, `button_press`, `user_profile_changed`.

---

### Camada 4 — Backend / Orquestrador
**O que é:** Servidor Python que une tudo. Recebe pedidos de chat, chama o LLM, executa plugins, gerencia o layout persistido e faz o tick loop de 1 segundo.

**Responsabilidade:** lógica de negócio central. Decide quais plugins chamar, valida widgets, persiste estado, coleta métricas e controla o ciclo de vida dos dados em tempo real.

**Tecnologia:** Python 3.10+ + FastAPI + Socket.IO → porta 8000.

---

### Camada 5 — Inteligência (LLM)
**O que é:** Google Gemini com Function Calling. Recebe o histórico de chat + contexto do layout atual + perfil do usuário → decide qual plugin chamar e com quais parâmetros.

**Responsabilidade:** interpretar linguagem natural, escolher a ação correta entre os plugins disponíveis, gerar HTML dinâmico para widgets customizados, e adaptar o resultado ao perfil do usuário ativo.

**Tecnologia:** Gemini 3.x Flash/Pro via API (google-genai), com fallback multi-provider em `llm_providers/` (gemini, openai-compatible, opencode-go). Modelo/provider configuráveis em runtime via `/api/model` e `/api/provider`.

---

## O que já está implementado

### Plugins (14 no total)

| Plugin | O que faz | Funciona em tempo real? |
|---|---|---|
| `timer` | Temporizador countdown ou alarm | Sim — atualiza a cada segundo |
| `pomodoro` | Timer Pomodoro com fases (foco / pausa curta / pausa longa) e ciclos automáticos | Sim |
| `system_stats` | Monitor do sistema: CPU, RAM, rede e disco | Sim — coleta a cada tick |
| `http_monitor` | Monitora se uma URL está respondendo (status code, latência) | Sim — polling configurável |
| `weather` | Temperatura, condição real e previsão de 3 dias de qualquer cidade (via API pública) | Sim — atualiza no intervalo configurado (on_tick) |
| `ai_dynamic` | Gera widgets HTML completos pelo LLM, com lógica JavaScript própria | Sim — re-executa código a cada tick |
| `controls` | Deck de botões nativos estilo Stream Deck — cada botão dispara um comando real | Não (estático até o usuário reconfigurar) |
| `reminder` | Lembrete recorrente diário (remédio, água, tarefa) com estado que persiste e dispara de verdade | Sim — recomputa "chegou a hora" e reseta à meia-noite |
| `clock` | Relógio com data, segundos e fuso opcional — o device calcula o horário localmente | Sim — sem tick do servidor |
| `stopwatch` | Cronômetro crescente com voltas, pausa e reset | Sim — o device interpola centésimos, o backend corrige a deriva |
| `battery` | Bateria do host: percentual, carregando e tempo restante | Sim — telemetria via psutil |
| `app` | Tier 2: abre apps de um catálogo de programas instalados descoberto automaticamente | Não (ação pontual via botão; Windows e Linux) |
| `system` | Tier 2: dispara webhooks, troca de perfil e roda macros — tudo por nome, nunca comando cru | Não (ação pontual via botão) |
| `media` | Controla o player de música do sistema (Spotify, etc.) com thumbnail | Sim — SMTC no Windows, MPRIS (playerctl/dbus-send) no Linux |

### Tipos de widget (15 no total)

`button`, `button_grid`, `slider`, `text`, `timer`, `stat`, `media_player`, `html`, `pomodoro`, `system_monitor`, `reminder`, `weather`, `clock`, `stopwatch`, `battery`

Os widgets nativos compartilham a mesma anatomia visual ("instrumento modular") e
aceitam 12 presets de tamanho: `small` 1×1, `medium` 2×1, `wide` 3×1, `full` 4×1,
`tall` 1×2, `large` 2×2, `big` 3×2, `banner` 4×2, `column` 1×3, `portrait` 2×3,
`hero` 4×3 e `screen` 4×4 — cada widget degrada ou enriquece conforme o orçamento
de altura/largura.

### Sistemas adicionais implementados

**Sistema de Perfis de Usuário**  
O LLM adapta os widgets gerados ao perfil do usuário ativo. Quatro perfis seed prontos para demo:
- **Padrão** — adulto, uso geral
- **Maria, 75 anos** — idosa com baixa visão, cozinha doméstica → fontes grandes, alto contraste
- **João, 8 anos** — criança em sala de aula → cores vibrantes, linguagem lúdica
- **Ana, profissional** — dev monitorando serviços → interface densa, tipografia mono

**Sistema de Skins HTML**  
Widgets de media player e monitor do sistema suportam temas visuais completamente customizados em HTML/CSS/JS. O LLM pode gerar e aplicar skins por linguagem natural. Uma biblioteca de skins salvas pode ser reaplicada depois.

**Estado Interativo de Widgets HTML**
Checklists, kanbans, placares e traços vetoriais podem salvar JSON por uma ponte `postMessage` limitada e restaurá-lo após recarga ou reinício. O iframe continua sem `localStorage`, rede ou acesso ao sistema.

**Redimensionamento Adaptativo de Widgets HTML**
O sistema separa mudança geométrica de mudança semântica. Um aumento simples preserva o
HTML; pedidos por mais conteúdo e reduções de espaço recompõem o widget para o tamanho
final. Versões por tamanho são guardadas e reutilizadas, compartilhando progresso e
configuração, para que alternar entre 2×2 e tela cheia não destrua a versão preferida.

**Histórico de Layout com Rollback**  
Cada operação de layout é registrada com metadados. É possível desfazer as últimas N operações via `/api/layout/rollback`.

**Sistema de Métricas**  
Todos os eventos relevantes (chamadas ao LLM, ações do usuário, ciclos de tick, saúde de APIs) são registrados em JSON Lines. Dashboard no app desktop atualiza a cada 15 segundos.

**Streaming de Chat (SSE)**  
A resposta do LLM pode ser recebida em stream incremental via Server-Sent Events (`/api/chat/stream`), melhorando a percepção de responsividade.

---

## Áreas de aplicação do produto (não são a contribuição acadêmica ativa)

O projeto tem capacidade de demonstrar valor em contextos muito diferentes. Para a defesa, a ideia é mostrar **duas ou três áreas totalmente distintas** para evidenciar o poder do sistema de adaptação.

### 1. Uso empresarial / monitoramento de infraestrutura
**Cenário:** uma PME com servidores e serviços web. O responsável técnico configura o Pi como painel de monitoramento em linguagem natural: *"quero ver CPU do servidor, status do site e temperatura ambiente"*.

**O que o Nexus faz de diferente:** o painel se reconfigura por voz/texto conforme a necessidade muda. Perfil `Ana (profissional)` ativo → interface densa, monocromática, foco em números. Métricas de resposta de APIs e logs de erros disponíveis nativamente.

**Conexão com IoT:** sensores de temperatura, umidade ou status de equipamentos podem alimentar o `http_monitor` ou um plugin dedicado, aparecendo como widgets `stat` no Pi.

---

### 2. Educação — ensino de lógica de programação
**Cenário:** sala de aula de computação. O professor usa o Pi como lousa interativa. Digita *"cria um widget que mostra visualmente como funciona um loop de 1 a 10"* — o plugin `ai_dynamic` gera um HTML animado que ilustra o conceito.

**O que o Nexus faz de diferente:** o conteúdo pedagógico é gerado sob demanda, em linguagem natural, sem precisar de um desenvolvedor para criar cada widget. Perfil `João (criança)` ativo → linguagem lúdica, cores vibrantes, emojis.

**Potencial de expansão:** widgets interativos de algoritmos (ordenação, busca), simulações de lógica booleana, timers de atividade — tudo por linguagem natural, adaptado ao nível da turma.

---

### 3. Acessibilidade e uso doméstico assistivo
**Cenário original do projeto:** pessoa com limitações técnicas ou de visão usando o Pi na cozinha, sala ou escritório como assistente pessoal reconfigurável.

**O que o Nexus faz de diferente:** perfil `Maria (75 anos)` ativo → fontes maiores, alto contraste, botões grandes, linguagem sem jargão. A mesma interface serve um idoso e um desenvolvedor sem trocar nenhum código — só o perfil muda.

---

## Segurança na Geração de Código pelo LLM

Um dos pontos mais sensíveis do projeto é o plugin `ai_dynamic`: o Gemini gera código que vai ser **executado de verdade** no servidor. Isso exige um modelo de segurança em camadas — não basta confiar que o LLM vai gerar código seguro.

**Isto é só o Tier 3** (código/HTML não confiável, gerado pelo LLM; o Tier 1 é o catálogo nativo). Existe um **Tier 2** complementar: um conjunto FIXO de ações reais — abrir um app do catálogo, disparar um webhook, trocar perfil, rodar uma macro — que o LLM só pode *referenciar por nome* (nunca injetar). É seguro porque é uma allow-list curada por humano (`system_actions.json`), não uma superfície de execução genérica. A API e o Socket.IO também ganharam autenticação opt-in por token (`NEXUS_API_TOKEN`) e CORS configurável, fechando o acesso não autenticado na rede. Ver `docs/SECURITY_TIERS.md` para o threat model completo.

O sistema tem dois fluxos distintos dependendo do tipo de widget gerado:

---

### Fluxo A — Widget com código Python (`ai_dynamic_create`)

Usado quando o LLM precisa de lógica de computação: countdown de dias, conversões de unidade, formatações de data, etc.

**Camada 1 — AST Pre-check (análise estática)**

Antes de qualquer execução, o código é transformado em uma Árvore Sintática Abstrata (AST) e percorrido por um visitor que rejeita estruturas perigosas:

| O que é bloqueado | Motivo |
|---|---|
| `import os`, `import subprocess`, `import socket`... | Acesso ao sistema operacional, rede, processos |
| `exec()`, `eval()`, `compile()`, `open()` | Execução arbitrária de código ou leitura de arquivos |
| `getattr`, `setattr`, `__class__`, `__bases__`, `__mro__` | Escalada via introspecção de objetos Python |
| `with` blocks | Poderiam abrir arquivos ou contextos de recursos |
| `while True` sem `break` | Loop infinito — travaria o servidor |
| Definição de classes | Vetor de ataque via metaclass e herança |
| Código com mais de 50 linhas | Limita superfície de ataque |
| Mais de 200 nós na AST | Bloqueia código excessivamente complexo/ofuscado |

Imports **permitidos** (whitelist explícita): `math`, `datetime`, `json`, `re`, `string`, `collections`, `decimal`.

O código também precisa obrigatoriamente definir uma função chamada `generate()` — qualquer outro nome é rejeitado.

**Camada 2 — RestrictedPython (reescrita de bytecode)**

Se o código passar pela camada 1, ele é recompilado usando a biblioteca `RestrictedPython` (Zope Foundation). Essa biblioteca reescreve a AST antes de gerar bytecode, substituindo operações sensíveis por *guards* configuráveis:

- Acesso a atributos (`obj.attr`) → passa por `safer_getattr`, que bloqueia atributos protegidos
- `__import__` é substituído por uma versão customizada que bloqueia módulos perigosos em runtime (segunda defesa, caso algo escape da camada 1)
- Globals disponíveis para o código são um subset seguro: sem `open`, sem `__builtins__` completo
- Operações de escrita em classes são bloqueadas por `_write_guard`

O bytecode resultante só é entregue ao executor se ambas as camadas passarem.

**Camada 3 — Execução em subprocesso isolado com timeout**

A função `generate()` é executada em um **processo do SO separado** (`ast_sandbox.execute_generate_isolated()` → `sandbox_child.py`), morto (`kill`) se não retornar em 3 segundos. É isso que efetivamente mata loops infinitos e código CPU-bound: uma thread (`asyncio.to_thread`) não pode ser interrompida, mas um processo pode. Em caso de erro ou timeout, o widget congela no último valor conhecido e registra `_dynamic_error`.

Limite honesto: o subprocesso roda como o mesmo usuário — ele limita *tempo de execução*, não é uma fronteira de privilégio. Isolamento de SO real (container/seccomp) está fora do escopo; a aprovação humana é a defesa final.

A cada atualização automática (`on_tick`), o código é **revalidado pelas camadas 1 e 2 dentro do subprocesso** antes de ser executado — não há "crédito" do ciclo anterior.

**Camada 4 — Aprovação humana obrigatória**

Este é o controle mais importante: mesmo que o código passe pelas três camadas técnicas, o widget **nunca aparece no device automaticamente**. O campo `auto_approve` é forçado para `false` pelo `chat_service.py`, e o app desktop exibe um modal de revisão com:

- O código completo gerado pelo LLM
- O resultado do `_ast_analysis` (quais checks passaram/falharam)
- Botões de aprovar ou rejeitar

O `generate()` já teve uma primeira execução no subprocesso isolado para validar e obter o
valor inicial. Só depois da aprovação explícita do operador o widget entra no layout do device
e, se tiver `refresh_interval`, passa a executar nos ticks periódicos.

```
LLM gera código
    ↓
Camada 1: AST pre-check          ← rejeita estruturas perigosas
    ↓ (passou)
Camada 2: RestrictedPython       ← reescreve bytecode com guards
    ↓ (passou)
Camada 3: Subprocesso + timeout  ← processo isolado, kill em 3s
    ↓ (passou)
Camada 4: Aprovação humana       ← operador vê código + análise e decide sobre o layout
    ↓ (aprovado)
Widget entra no device
    ↓
A cada on_tick: repete camadas 1, 2 e 3
```

---

### Fluxo B — Widget HTML puro (`ai_dynamic_html_create`)

Usado quando o LLM precisa de interface visual rica: relógio analógico, calendário, gráfico, animação, etc. Aqui o Gemini gera HTML/CSS/JavaScript — não código Python.

**Por que não precisa de sandbox Python aqui?**  
O código JS não roda no servidor — roda no browser do device. A proteção vem da arquitetura do browser:

| Mecanismo | O que protege |
|---|---|
| `<iframe sandbox="allow-scripts">` | Sem acesso ao DOM pai, sem cookies, sem localStorage, sem formulários, sem navegação |
| Sem `allow-same-origin` | O iframe não pode ler dados da página que o contém |
| Schema do LLM proíbe `fetch()` e `XMLHttpRequest` | Sem acesso à rede (reforçado por instrução no prompt) |
| CSS variables obrigatórias | Garante coerência visual com o design system |
| `postMessage` como único canal | Comandos, configuração e estado passam por contratos validados pelo device/backend |

O widget HTML também é enviado para aprovação humana no desktop antes de aparecer no Pi.

---

### Resumo das diferenças entre os dois fluxos

| Aspecto | Python (`ai_dynamic_create`) | HTML (`ai_dynamic_html_create`) |
|---|---|---|
| Onde executa | Servidor Python | Browser do device (iframe) |
| Sandbox de código | AST + RestrictedPython + subprocesso (kill no timeout) | `<iframe sandbox="allow-scripts">` |
| Aprovação humana | Sim (obrigatória) | Sim (obrigatória) |
| Acesso à rede | Bloqueado (whitelist de imports) | Bloqueado (instrução no schema) |
| Acesso ao sistema | Bloqueado (AST + runtime guards) | Não aplicável (browser) |
| Atualização automática | Sim — re-executa `generate()` a cada N segundos | Não (HTML estático, JS interno faz setInterval) |
| Estado interativo | Campos do widget persistidos pelo backend | JSON por widget, validado e limitado a 128 KiB |

---

## Stack Resumida

| Camada | Tecnologia |
|---|---|
| Device UI | React 19 + TypeScript + Vite (porta 5173) |
| Desktop UI | React 19 + TypeScript + Vite (porta 5174) |
| Backend | Python 3.10 + FastAPI + Socket.IO (porta 8000) |
| LLM | Google Gemini (Function Calling) — modelo configurável |
| Tipos compartilhados | TypeScript em `packages/shared-types` |
| Persistência | JSON atômico local (`layout.json`, `user_profile.json`, `skins.json`) |
| Métricas | JSON Lines versionado (`logs/metrics.v1.jsonl`; legado preservado em `logs/metrics.jsonl`) |

---

## Como rodar localmente

```bash
# Setup (primeira vez)
npm run setup
# Editar services/nexus-core/.env → adicionar GEMINI_API_KEY

# Desenvolvimento (backend + ambos frontends)
npm run start
```

Acessos:
- Device UI: http://localhost:5173
- Desktop UI: http://localhost:5174
- Backend API: http://localhost:8000

---

## Estado atual vs defesa

| Aspecto | Status |
|---|---|
| Backend funcional com 14 plugins | ✅ Implementado |
| Perfis de usuário adaptativos | ✅ Implementado |
| Tema nativo derivado do perfil (acessibilidade determinística) | ✅ Implementado |
| Widgets HTML gerados pelo LLM | ✅ Implementado |
| Persistência de estado interativo em widgets HTML | ✅ Implementado |
| Variantes adaptativas de HTML por tamanho | ✅ Implementado |
| Deck de botões nativos (estilo Stream Deck) | ✅ Implementado |
| Ações de sistema reais — Tier 2 (open_app/webhook/set_profile/macro) | ✅ Implementado |
| Autenticação por token + CORS configurável | ✅ Implementado |
| Sistema de skins visuais | ✅ Implementado |
| Métricas e dashboard | ✅ Implementado |
| Media player (Windows) | ✅ Implementado |
| Multi-LLM (gemini + provedores OpenAI-compatible) | Implementado |
| Lógica local no Pi (offline) | Planejado |
| Demo para área empresarial | A desenvolver |
| Demo para área educacional | A desenvolver |

---

*Última atualização: outubro 2026*
