# 24 — Plugins e Command Registry

## Em uma frase

Plugins encapsulam capacidades e o Command Registry deriva quais comandos reais um deck pode disparar.

## Conceitos básicos necessários

`BasePlugin` define namespace, schema, `execute` e retorno `status`; comandos têm escopo `global` ou `instance`.

## Por que isso existe

O catálogo derivado evita botões inventados pelo LLM e mantém a extensão do sistema num contrato único.

## Onde aparece no Nexus

`plugins/base.py` define a interface, `plugins/__init__.py` expõe `AVAILABLE_PLUGINS` e `command_registry.py` constrói o catálogo em startup.

## Entrada → processamento → saída

Cada classe em `AVAILABLE_PLUGINS` é instanciada; `build_command_registry` lê `get_actions`; um botão envia `namespace.action`; o handler chama `execute` e devolve widget, `status: success` ou `status: error`.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Evidência |
|---|---|---|
| `plugins/base.py` | `BasePlugin`, `execute`, `get_actions` | contrato de extensão |
| `plugins/__init__.py` | `AVAILABLE_PLUGINS` | catálogo de classes |
| `command_registry.py` | `build_command_registry`, `is_registered` | catálogo derivado |
| `layout_ops.py` | `register_plugins` | mapeia tipo/singleton |

## Chamado por / chama

Startup instancia `AVAILABLE_PLUGINS`, registra tipos e chama `build_command_registry`. Socket e controls consultam o Registry antes de executar plugin; runtime chama `on_tick` quando existente.

## Estado e efeitos colaterais

O Registry é derivado de plugins e fica em memória; plugin pode produzir widget, atualização, arquivo, rede ou ação host conforme sua capacidade. `attach_runtime` recebe contexto/SIO quando necessário.

## Erros e caminhos alternativos

Namespace/comando ausente, args obrigatórios faltantes, plataforma indisponível ou retorno `status: error` viram feedback sem executar ação desconhecida. `instance` requer alvo; `global` pode ir ao deck.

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

