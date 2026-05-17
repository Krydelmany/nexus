"""
Nexus Core — AiDynamicPlugin
Plugin que permite ao LLM gerar widgets customizados via código Python em tempo real.

Fluxo:
  1. LLM chama ai_dynamic_create com código Python de uma função generate()
  2. ast_sandbox.validate() verifica o código (2 camadas: AST + RestrictedPython)
  3. Se seguro: generate() é executada para obter valor inicial
  4. Widget retorna com auto_approve=False (forçado em chat_service.py)
  5. Frontend mostra DynamicPluginReviewModal com código + análise AST
  6. Usuário aprova → widget salvo no layout com _dynamic_code persistido
  7. on_tick() re-executa generate() a cada _refresh_interval segundos

Segurança:
  - Validação em 2 camadas antes de qualquer execução
  - Execução em thread isolada com timeout de 3s (asyncio.wait_for)
  - Humano aprova antes de o widget aparecer no device
  - Em caso de erro no on_tick: widget congela no último valor + _dynamic_error
"""

import asyncio
import copy
import uuid

from metrics import log_event

from .base import BasePlugin
from ast_sandbox import validate, execute_generate
from widget_intent import coerce_size_for_intent, VALID_INTENTS


class AiDynamicPlugin(BasePlugin):
    """
    Plugin dinâmico: o LLM gera o código, o sandbox valida, o humano aprova.

    widget_type = None porque usa _source_plugin='ai_dynamic' para identificação
    no tick_loop (mesmo padrão do WeatherPlugin).
    """

    @property
    def namespace(self) -> str:
        return 'ai_dynamic'

    @property
    def widget_type(self) -> str | None:
        # Usa _source_plugin para identificação — não registra tipo global.
        return None

    @property
    def is_singleton(self) -> bool:
        # Múltiplos widgets dinâmicos podem coexistir.
        return False

    def get_extra_schemas(self) -> list[dict]:
        """Schema adicional para criação de widgets HTML — exposto via llm.py."""
        return [self._html_tool_schema()]

    def _html_tool_schema(self) -> dict:
        return {
            "name": "ai_dynamic_html_create",
            "description": (
                "Cria um widget HTML/CSS/JS completamente customizado e visualmente rico. "
                "Use quando o usuário pedir um widget bonito, visual ou que nenhum tipo existente cobre "
                "(calendário, relógio analógico, contador animado, gráfico de barras, progresso circular, etc.). "
                "O HTML roda em iframe isolado (sandbox) — sem acesso ao sistema de arquivos ou rede. "
                "Para enviar comandos ao device: window.parent.postMessage({command:'ns.action', args:{}}, '*'). "
                "OBRIGATÓRIO: use SOMENTE as CSS variables do Nexus design system para visual consistente. "
                "NÃO use para mostrar temperatura (use weather), preços (use http_monitor), stats (use system_stats) ou timers (use timer)."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "html": {
                        "type": "STRING",
                        "description": (
                            "HTML completo do widget (sem <html>, <head> ou <body> — apenas o conteúdo). "
                            "REGRAS DE DESIGN OBRIGATÓRIAS: "
                            "Usar SOMENTE estas CSS variables: --bg, --surface-1, --surface-2, --surface-3, "
                            "--border, --text-primary, --text-secondary, --text-tertiary, --text-disabled, "
                            "--accent, --success, --error, --timer-orange, --stat-cyan, --spotify-green. "
                            "font-family: var(--font-sans) para texto, var(--font-mono) para números. "
                            "border-radius: 12px para containers, 8px para elementos menores. "
                            "SEMPRE iniciar CSS com: body { margin: 0; background: var(--bg); "
                            "color: var(--text-primary); font-family: var(--font-sans); overflow: hidden; }. "
                            "Sem imagens externas, sem fetch(), sem XMLHttpRequest. "
                            "Dados dinâmicos simples (hora, data) podem usar setInterval + JS puro."
                        ),
                    },
                    "label": {
                        "type": "STRING",
                        "description": "Label do widget exibido no device (ex: 'Calendário', 'Relógio')",
                    },
                    "description": {
                        "type": "STRING",
                        "description": "O que o widget faz e exibe",
                    },
                    "size": {
                        "type": "STRING",
                        "description": (
                            "Tamanho do iframe (ESCOLHA ANTES de escrever o HTML). "
                            "PADRÃO: 'large' para a maioria dos widgets ricos. "
                            "'small'=386×120px (1 elemento simples), "
                            "'medium'=780×120px (APENAS barra/texto horizontal de 1 linha — nunca use para listas ou múltiplos itens), "
                            "'tall'=386×248px (lista vertical compacta), "
                            "'large'=780×248px (padrão: hábitos, calendário, relógio, jogos, qualquer widget com mais de 1 linha), "
                            "'screen'=780×504px (tela cheia: kanban, dashboard). "
                            "NUNCA use 'medium' se o widget empilha elementos verticalmente — ficará cortado. "
                            "NOTA: o backend pode AUMENTAR este size automaticamente para garantir o mínimo do 'intent'. "
                            "Você não pode escolher size MENOR do que o intent exige."
                        ),
                    },
                    "intent": {
                        "type": "STRING",
                        "description": (
                            "Propósito do widget (OBRIGATÓRIO — declare antes de escolher size). "
                            "Define o size MÍNIMO; o backend aumenta automaticamente se o size pedido for menor. "
                            "Valores permitidos: "
                            "'compact' (info de 1 número/status — força mínimo 'small'), "
                            "'standard' (widget rico padrão como calendário, jogos, hábitos — força mínimo 'large'; ESTE É O DEFAULT), "
                            "'immersive' (educacional/explicativo/dashboard completo — força mínimo 'screen' tela cheia). "
                            "GATILHOS para 'immersive': pedidos como 'ensinar X', 'explicar como funciona X', "
                            "'para minha turma/aula', 'tutorial', 'diagrama de Y', 'fluxograma', 'demonstrar visualmente', "
                            "'visualizar X completo', 'dashboard completo', 'kanban grande'. "
                            "Quando usar 'immersive', você TAMBÉM deve chamar layout_change_columns(4) se não estiver "
                            "em 4 colunas, e perguntar ao usuário sobre widgets existentes (ver SIZE MANAGEMENT RULES)."
                        ),
                    },
                    "intent_reason": {
                        "type": "STRING",
                        "description": (
                            "Justificativa curta (≤120 chars) do intent escolhido — usado em telemetria para "
                            "ajustar o prompt. Ex: 'tutorial educacional sobre DB connection', "
                            "'status simples de 1 número', 'calendário interativo padrão'."
                        ),
                    },
                    "config_schema": {
                        "type": "ARRAY",
                        "description": (
                            "Schema dos campos configuráveis pelo usuário via modal no desktop. "
                            "Use quando o widget tem dados específicos do usuário (título, meta, nome, número de páginas). "
                            "NÃO declare para dados computados pelo próprio widget (relógio, contador de cliques). "
                            "O HTML deve receber os valores via postMessage — NÃO implemente overlay de edição."
                        ),
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "key":     {"type": "STRING"},
                                "label":   {"type": "STRING"},
                                "type":    {"type": "STRING", "description": "text | number | range | toggle"},
                                "default": {"type": "STRING", "description": "valor padrão (serializado como string)"},
                                "min":     {"type": "NUMBER"},
                                "max":     {"type": "NUMBER"},
                                "step":    {"type": "NUMBER"},
                            },
                            "required": ["key", "label", "type"],
                        },
                    },
                },
                "required": ["html", "label", "description", "intent"],
            },
        }

    def get_tool_schema(self) -> dict:
        return {
            "name": "ai_dynamic_create",
            "description": (
                "Cria um widget totalmente customizado quando NENHUM plugin existente "
                "resolve o pedido. Use APENAS para lógica de computação pura: cálculos "
                "de data, contagens regressivas, conversões de unidade, formatações. "
                "NÃO use se precisar de internet ou sistema de arquivos — use "
                "http_monitor para monitorar URLs. O código será validado por sandbox "
                "e o usuário aprovará manualmente antes de qualquer execução."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "code": {
                        "type": "STRING",
                        "description": (
                            "Código Python contendo EXATAMENTE uma função chamada generate() "
                            "sem argumentos que retorna um dict. "
                            "O dict deve ter: type ('stat' ou 'text'), id (começa com 'dynamic_'), "
                            "label (string), e value (string, para stat) ou content (string, para text). "
                            "Imports permitidos: math, datetime, json, re, string, collections, decimal. "
                            "Proibido: exec, eval, open, import os/sys/subprocess. Máximo 50 linhas."
                        ),
                    },
                    "label": {
                        "type": "STRING",
                        "description": "Label do widget exibido no device",
                    },
                    "description": {
                        "type": "STRING",
                        "description": "Descrição do que o widget faz (salva no catálogo se aprovado)",
                    },
                    "refresh_interval": {
                        "type": "INTEGER",
                        "description": (
                            "Segundos entre atualizações automáticas via on_tick. "
                            "0 = estático (não atualiza). "
                            "60 = 1 minuto. 3600 = 1 hora. 86400 = 1 dia."
                        ),
                    },
                },
                "required": ["code", "label", "description", "refresh_interval"],
            },
        }

    # -----------------------------------------------------------------------
    # execute() — validação + primeira execução de generate()
    # -----------------------------------------------------------------------

    async def execute(self, action: str, args: dict) -> dict:
        if action == 'html_create':
            return await self._execute_html(args)

        if action != 'create':
            self.logger.warning(f"AiDynamicPlugin: ação desconhecida '{action}'")
            return {'status': 'error', 'message': f"Ação desconhecida: '{action}'"}

        code: str = args.get('code', '').strip()
        label: str = args.get('label', 'Widget Dinâmico')
        description: str = args.get('description', '')
        refresh_interval: int = max(0, int(args.get('refresh_interval', 0)))

        if not code:
            return {'status': 'error', 'message': "Campo 'code' é obrigatório"}

        self.logger.info(f"[AI_DYNAMIC] Validando código — label: {label!r}")

        # --- Camada 1+2: Sandbox ---
        sandbox_result = validate(code)

        log_event(
            'dynamic_plugin_generated',
            label=label,
            lines=len(code.splitlines()),
            safe=sandbox_result['safe'],
            violations=sandbox_result['violations'],
        )

        if not sandbox_result['safe']:
            violations_str = '; '.join(sandbox_result['violations'])
            self.logger.warning(f"[AI_DYNAMIC] Código rejeitado: {violations_str}")
            return {
                'status': 'error',
                'message': f"Código rejeitado pelo sandbox: {violations_str}",
            }

        # --- Primeira execução: obtém valor inicial ---
        self.logger.info("[AI_DYNAMIC] Sandbox OK — executando generate() para valor inicial")

        try:
            initial_data = await asyncio.wait_for(
                asyncio.to_thread(
                    execute_generate,
                    sandbox_result['compiled_code'],
                    # Cópia dos globals: cada execução usa namespace isolado
                    dict(sandbox_result['restricted_globals']),
                ),
                timeout=3.0,
            )
        except asyncio.TimeoutError:
            return {
                'status': 'error',
                'message': "Timeout: generate() não retornou em 3 segundos",
            }
        except Exception as exc:
            return {
                'status': 'error',
                'message': f"Erro ao executar generate(): {exc}",
            }

        # --- Monta widget final ---
        widget_id = f"dynamic_{uuid.uuid4().hex[:8]}"
        widget_type = initial_data.get('type', 'stat')
        if widget_type not in ('stat', 'text'):
            widget_type = 'stat'

        widget: dict = {
            # Campos públicos (exibidos no device)
            'type': widget_type,
            'id': widget_id,
            'label': label,
            # Campos internos (persisted no layout.json, usados pelo on_tick)
            '_source_plugin': 'ai_dynamic',
            '_dynamic_code': code,
            '_dynamic_description': description,
            '_refresh_interval': refresh_interval,
            '_dynamic_error': None,
            '_tick_counter': 0,
            # Passado ao frontend para exibição no modal de aprovação
            '_ast_analysis': sandbox_result['checks'],
        }

        # Copia campos de valor do resultado de generate()
        if widget_type == 'stat':
            widget['value'] = str(initial_data.get('value', ''))
            widget['unit'] = initial_data.get('unit', '')
            widget['interval'] = refresh_interval
        else:  # text
            widget['content'] = str(initial_data.get('content', ''))

        self.logger.info(
            f"[AI_DYNAMIC] Widget criado: {widget_id} | type={widget_type} | "
            f"refresh={refresh_interval}s"
        )

        return {'status': 'success', 'widget': widget}

    # -----------------------------------------------------------------------
    # _execute_html() — cria widget HTML sem necessidade de sandbox Python
    # -----------------------------------------------------------------------

    async def _execute_html(self, args: dict) -> dict:
        html: str = args.get('html', '').strip()
        label: str = args.get('label', 'Widget HTML')
        description: str = args.get('description', '')
        requested_size: str = args.get('size', 'medium')
        intent_raw = args.get('intent')
        intent_reason: str = (args.get('intent_reason') or '')[:120]

        if not html:
            return {'status': 'error', 'message': "Campo 'html' é obrigatório"}

        # Normaliza intent: ausente/inválido vira 'standard' (default seguro).
        if intent_raw not in VALID_INTENTS:
            self.logger.warning(
                f"[AI_DYNAMIC] intent ausente ou inválido ({intent_raw!r}) — usando 'standard'"
            )
            intent = 'standard'
        else:
            intent = intent_raw

        # Coerção mínima: garante size compatível com o intent declarado.
        size, was_coerced = coerce_size_for_intent(requested_size, intent)

        log_event(
            'widget_intent',
            widget_type='html',
            intent=intent,
            intent_reason=intent_reason,
            size_requested=requested_size,
            size_final=size,
            size_was_coerced=was_coerced,
            label=label,
        )

        if was_coerced:
            self.logger.info(
                f"[AI_DYNAMIC] Size coerced para intent={intent}: "
                f"{requested_size!r} → {size!r}"
            )

        widget_id = f"html_{uuid.uuid4().hex[:8]}"
        widget: dict = {
            'type': 'html',
            'id': widget_id,
            'label': label,
            'size': size,
            'html': html,
            # Campos internos persisted no layout.json
            '_source_plugin': 'ai_dynamic',
            '_dynamic_html': html,
            '_dynamic_description': description,
        }

        config_schema = args.get('config_schema') or []
        if config_schema:
            config: dict = {}
            for field in config_schema:
                default = field.get('default', '')
                ftype = field.get('type', 'text')
                if ftype == 'toggle':
                    config[field['key']] = bool(default) if isinstance(default, bool) else str(default).lower() in ('true', '1', 'yes')
                elif ftype in ('number', 'range'):
                    try:
                        config[field['key']] = float(default) if default != '' else 0.0
                    except (ValueError, TypeError):
                        config[field['key']] = 0.0
                else:
                    config[field['key']] = str(default)
            widget['_config_schema'] = config_schema
            widget['_config'] = config

        log_event(
            'dynamic_plugin_generated',
            label=label,
            widget_type='html',
            lines=len(html.splitlines()),
            safe=True,
            violations=[],
        )

        self.logger.info(f"[AI_DYNAMIC] HTML widget criado: {widget_id} | size={size}")
        return {'status': 'success', 'widget': widget}

    # -----------------------------------------------------------------------
    # on_tick() — re-executa generate() no intervalo configurado
    # -----------------------------------------------------------------------

    async def on_tick(self, widget: dict) -> dict:
        """
        Re-executa generate() a cada _refresh_interval segundos.
        Em caso de erro: congela no último valor + registra em _dynamic_error.
        Em caso de timeout: mesmo comportamento.
        """
        refresh = widget.get('_refresh_interval', 0)
        code = widget.get('_dynamic_code', '')

        # Widget estático ou sem código: não atualiza
        if refresh == 0 or not code:
            return widget

        # Controle de frequência via contador de ticks (1 tick = 1 segundo)
        tick_counter = widget.get('_tick_counter', 0) + 1
        widget = copy.copy(widget)
        widget['_tick_counter'] = tick_counter

        if tick_counter < refresh:
            return widget

        # Hora de atualizar: reseta contador e re-executa
        widget['_tick_counter'] = 0
        self.logger.debug(f"[AI_DYNAMIC] on_tick update: {widget['id']}")

        # Recompila o código (necessário pois o compiled_code não é armazenado
        # no layout.json — apenas o código-fonte é persistido)
        sandbox_result = validate(code)
        if not sandbox_result['safe']:
            widget['_dynamic_error'] = (
                f"Revalidação falhou: {'; '.join(sandbox_result['violations'])}"
            )
            return widget

        try:
            new_data = await asyncio.wait_for(
                asyncio.to_thread(
                    execute_generate,
                    sandbox_result['compiled_code'],
                    dict(sandbox_result['restricted_globals']),
                ),
                timeout=3.0,
            )

            # Atualiza apenas os campos de valor — mantém campos internos
            widget_type = widget.get('type', 'stat')
            if widget_type == 'stat':
                widget['value'] = str(new_data.get('value', widget.get('value', '')))
                if 'unit' in new_data:
                    widget['unit'] = new_data['unit']
            else:
                widget['content'] = str(new_data.get('content', widget.get('content', '')))

            widget['_dynamic_error'] = None

        except asyncio.TimeoutError:
            widget['_dynamic_error'] = "Timeout no on_tick (>3s)"
            self.logger.warning(f"[AI_DYNAMIC] Timeout on_tick: {widget['id']}")

        except Exception as exc:
            widget['_dynamic_error'] = str(exc)[:120]
            self.logger.warning(
                f"[AI_DYNAMIC] Erro on_tick {widget['id']}: {exc}"
            )

        return widget
