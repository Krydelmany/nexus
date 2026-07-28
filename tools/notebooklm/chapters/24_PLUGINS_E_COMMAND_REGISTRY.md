# 24 — Plugins e Command Registry

## Em uma frase

Plugins encapsulam capacidades e o Command Registry deriva quais comandos reais um deck pode disparar.

## Conceitos básicos necessários

`BasePlugin` define namespace, schema, `execute` e retorno `status`; comandos têm escopo `global` ou `instance`.

## Por que isso existe

O catálogo derivado evita botões inventados pelo LLM e mantém a extensão do sistema num contrato único.

## Onde aparece no Nexus

`plugins/base.py` define a interface, `plugins/__init__.py` expõe `AVAILABLE_PLUGINS` e `command_registry.py` constrói o catálogo em startup. O catálogo atual derivado do código contém nove plugins base: `TimerPlugin`, `PomodoroPlugin`, `SystemStatsPlugin`, `HttpMonitorPlugin`, `WeatherPlugin`, `AiDynamicPlugin`, `ControlsPlugin`, `ReminderPlugin` e `SystemActionsPlugin`. Em Windows, e somente se os imports correspondentes funcionarem, entram mais dois: `MediaControlPlugin` e `AppControlPlugin`.

## Entrada → processamento → saída

Cada classe em `AVAILABLE_PLUGINS` é instanciada; `build_command_registry` lê `get_actions`; um botão envia `namespace.action`; o handler chama `execute` e devolve widget, `status: success` ou `status: error`.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Tipo | Status |
|---|---|---|---|
| `services/nexus-core/plugins/base.py` | `BasePlugin` | code | PASS |
| `services/nexus-core/plugins/__init__.py` | `AVAILABLE_PLUGINS` | code | PASS |
| `services/nexus-core/command_registry.py` | `build_command_registry` | code | PASS |
| `services/nexus-core/layout_ops.py` | `register_plugins` | code | PASS |

## Chamado por / chama

Startup instancia `AVAILABLE_PLUGINS`, registra tipos e chama `build_command_registry`. `ControlsPlugin` e a validação da geração/atualização de decks consultam o Registry para rejeitar comandos inexistentes antes de criar o layout. O handler Socket.IO `button_press` não consulta o Registry: valida payload/formato `namespace.action` e a existência do namespace, depois chama `plugin.execute(action, args)`. Em outras palavras, button_press não consulta o Registry. Runtime chama `on_tick` quando existente.

## Estado e efeitos colaterais

O Registry é derivado de plugins e fica em memória; plugin pode produzir widget, atualização, arquivo, rede ou ação host conforme sua capacidade. `attach_runtime` recebe contexto/SIO quando necessário.

## Erros e caminhos alternativos

Na criação de deck, namespace/comando ausente ou args obrigatórios faltantes são rejeitados pelo Registry; plataforma indisponível ou retorno `status: error` viram feedback. No Socket.IO, comando malformado é rejeitado e namespace ausente só gera warning; como o handler não verifica Registry, plugins continuam responsáveis por validar a ação e seus args. `instance` requer alvo; `global` pode ir ao deck.

## Fronteiras de confiança

O comando vindo do device/LLM é não confiável. O Registry é allowlist, mas plugin ainda valida args e as ações reais passam por controles próprios.

## Como modificar com segurança

Adicione classe, inclua em `AVAILABLE_PLUGINS`, implemente `BasePlugin`, declare `get_actions` e teste schemas/erros. Não edite manualmente catálogos que são derivados no startup.

## Como provar que funciona

Teste `build_command_registry`, comandos `global`/`instance`, rejeição de comando e `execute`. A derivação está **IMPLEMENTADO**; integrações externas de plugins são **NÃO VERIFICADO EM RUNTIME**.

## Limitações e partes não verificadas

Disponibilidade de mídia, Windows e webhooks depende do host: **NÃO VERIFICADO EM RUNTIME**.

## Perguntas de revisão

1. Por que o Registry é derivado?
2. Quando usar `instance`?
3. Quem recebe `attach_runtime`?
