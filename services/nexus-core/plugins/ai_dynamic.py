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

Segurança (3 camadas — ver ast_sandbox.py):
  - Validação estática em 2 camadas (AST + RestrictedPython) antes da execução
  - Execução em SUBPROCESSO isolado com timeout de 3s — morto pelo SO se
    estourar (mata loops infinitos / código CPU-bound de verdade)
  - Humano aprova antes de o widget aparecer no device
  - Em caso de erro no on_tick: widget congela no último valor + _dynamic_error
"""

import copy
import hashlib
import os
import time
import uuid

from metrics import log_event

from .base import BasePlugin
from ast_sandbox import (
    validate,
    execute_generate_isolated,
    SandboxTimeout,
    SandboxError,
    DEFAULT_TIMEOUT_S,
    sandbox_policy_metadata,
)
from widget_intent import coerce_size_for_intent, VALID_INTENTS
from html_telemetry import (
    emit_html_widget_generated,
    html_validations,
    merge_generation_evidence,
)


def _code_sha256(code: str) -> str:
    return hashlib.sha256(code.encode('utf-8')).hexdigest()


def _sandbox_violations(messages: list[str], *, prefix: str) -> list[dict]:
    return [
        {'code': prefix, 'message': message, 'line': None, 'column': None}
        for message in messages
    ]


def _emit_sandbox_verdict(
    *,
    candidate_id: uuid.UUID,
    sandbox_run_id: uuid.UUID,
    stage: str,
    outcome: str,
    is_terminal: bool,
    duration_ms: int,
    violations: list[dict],
    artifact_sha256: str,
) -> None:
    policy = sandbox_policy_metadata()
    log_event(
        'sandbox_verdict',
        candidate_id=candidate_id,
        sandbox_run_id=sandbox_run_id,
        stage=stage,
        outcome=outcome,
        is_terminal=is_terminal,
        policy_version=policy['policy_version'],
        policy_sha256=policy['policy_sha256'],
        duration_ms=duration_ms,
        budget={'timeout_ms': int(DEFAULT_TIMEOUT_S * 1000), 'max_memory_bytes': None},
        violations=violations,
        artifact_sha256=artifact_sha256,
    )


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

    def should_tick(self, widget: dict) -> bool:
        # HTML é estático no backend; somente widgets Python com refresh precisam
        # acordar o sandbox periodicamente.
        return bool(widget.get('_dynamic_code')) and widget.get('_refresh_interval', 0) > 0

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
                "Você NÃO escreve o HTML: descreva o widget no campo 'brief' — um gerador dedicado "
                "transforma o briefing em HTML (iframe sandbox, sem rede/filesystem). "
                "Para botões de atalhos, ações ou apps prefira controls_deck_create (deck nativo); "
                "controle de mídia usa media_create, nunca HTML ou deck. "
                "NÃO use para mostrar temperatura (use weather), preços (use http_monitor), stats (use system_stats) ou timers (use timer)."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "brief": {
                        "type": "STRING",
                        "description": (
                            "Briefing COMPLETO do widget, em português (NÃO escreva HTML aqui): "
                            "o que o widget mostra; dados/textos EXATOS (títulos, itens, valores, datas); "
                            "interações (cliques, checkboxes, estados, o que acontece em cada ação); "
                            "direção estética sugerida (ex: terminal, minimal, retrô, elegante); "
                            "quantidade de itens/elementos. O gerador NÃO vê a conversa — "
                            "briefing incompleto = widget incompleto."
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
                            "Tamanho do iframe (ESCOLHA ANTES de escrever o HTML — os px reais de "
                            "cada size para o grid atual estão em ACTUAL WIDGET DIMENSIONS). "
                            "PADRÃO: 'large' para a maioria dos widgets ricos. "
                            "'small' (1 elemento simples), "
                            "'medium' (APENAS barra/texto horizontal de 1 linha — nunca use para listas ou múltiplos itens), "
                            "'tall' (lista vertical compacta), "
                            "'large' (padrão: hábitos, calendário, relógio, jogos, qualquer widget com mais de 1 linha), "
                            "'screen' (tela cheia: kanban, dashboard). "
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
                            "'immersive' (precisa da tela inteira — força mínimo 'screen'). "
                            "GATILHOS para 'immersive': 'dashboard completo', 'board de status', 'kanban', "
                            "'tela cheia', 'modo foco num único widget', 'visualizar X completo', "
                            "'demonstrar/explicar visualmente', 'tutorial', 'diagrama/fluxograma'. "
                            "Quando usar 'immersive', você TAMBÉM deve chamar layout_change_columns(4) se não estiver "
                            "em 4 colunas, e perguntar ao usuário sobre widgets existentes (ver TAMANHOS E GRID)."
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
                "required": ["brief", "label", "description", "intent"],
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
                "e passará por uma execução inicial isolada; o usuário aprovará manualmente "
                "antes de ele entrar no layout do device."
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

        # --- Camadas 1+2: vereditos distintos e somente após execução real ---
        candidate_id = uuid.uuid4()
        sandbox_run_id = uuid.uuid4()
        code_hash = _code_sha256(code)
        sandbox_result = validate(code)
        ast_passed = sandbox_result['checks']['ast_precheck']
        _emit_sandbox_verdict(
            candidate_id=candidate_id,
            sandbox_run_id=sandbox_run_id,
            stage='static_ast',
            outcome='passed' if ast_passed else 'rejected',
            is_terminal=not ast_passed,
            duration_ms=sandbox_result['stage_durations_ms']['static_ast'],
            violations=_sandbox_violations(
                sandbox_result['stage_violations']['static_ast'], prefix='ast_rejected',
            ),
            artifact_sha256=code_hash,
        )

        if ast_passed:
            restricted_passed = sandbox_result['checks']['restricted_python']
            _emit_sandbox_verdict(
                candidate_id=candidate_id,
                sandbox_run_id=sandbox_run_id,
                stage='restricted_python',
                outcome='passed' if restricted_passed else 'rejected',
                is_terminal=not restricted_passed,
                duration_ms=sandbox_result['stage_durations_ms']['restricted_python'],
                violations=_sandbox_violations(
                    sandbox_result['stage_violations']['restricted_python'],
                    prefix='restricted_python_rejected',
                ),
                artifact_sha256=code_hash,
            )

        if not sandbox_result['safe']:
            violations_str = '; '.join(sandbox_result['violations'])
            self.logger.warning(f"[AI_DYNAMIC] Código rejeitado: {violations_str}")
            return {
                'status': 'error',
                'message': f"Código rejeitado pelo sandbox: {violations_str}",
            }

        # --- Primeira execução: subprocesso isolado (Camada 3) ---
        self.logger.info("[AI_DYNAMIC] Sandbox OK — executando generate() em subprocesso isolado")

        runtime_started = time.perf_counter()
        try:
            initial_data = await execute_generate_isolated(code)
        except SandboxTimeout:
            _emit_sandbox_verdict(
                candidate_id=candidate_id,
                sandbox_run_id=sandbox_run_id,
                stage='isolated_runtime',
                outcome='timeout',
                is_terminal=True,
                duration_ms=int((time.perf_counter() - runtime_started) * 1000),
                violations=[],
                artifact_sha256=code_hash,
            )
            return {
                'status': 'error',
                'message': "Timeout: generate() não retornou em 3 segundos",
            }
        except SandboxError as exc:
            _emit_sandbox_verdict(
                candidate_id=candidate_id,
                sandbox_run_id=sandbox_run_id,
                stage='isolated_runtime',
                outcome='error',
                is_terminal=True,
                duration_ms=int((time.perf_counter() - runtime_started) * 1000),
                violations=_sandbox_violations([str(exc)], prefix='runtime_error'),
                artifact_sha256=code_hash,
            )
            return {
                'status': 'error',
                'message': f"Erro ao executar generate(): {exc}",
            }
        _emit_sandbox_verdict(
            candidate_id=candidate_id,
            sandbox_run_id=sandbox_run_id,
            stage='isolated_runtime',
            outcome='passed',
            is_terminal=True,
            duration_ms=int((time.perf_counter() - runtime_started) * 1000),
            violations=[],
            artifact_sha256=code_hash,
        )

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

        return {
            'status': 'success',
            'widget': widget,
            'telemetry_candidate_ids': [str(candidate_id)],
        }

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
            # Variantes responsivas são preenchidas sob demanda em mudanças de size.
            '_html_variants': {size: html},
            '_html_variant_active': size,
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

        self.logger.info(f"[AI_DYNAMIC] HTML widget criado: {widget_id} | size={size}")

        result: dict = {'status': 'success', 'widget': widget}

        # HTML é avaliado pelo seu próprio pipeline. Não há veredito de sandbox
        # Python neste caminho, e o único evento acadêmico sai após a validação.
        lint_warnings, _, _ = html_validations(html)
        autocritique_outcome = 'skipped'
        autocritique_findings: list[str] = []
        refinement_telemetry: dict | None = None
        if lint_warnings:
            self.logger.warning(f"[AI_DYNAMIC] Linter apontou: {lint_warnings}")
            # Auto-crítica CONDICIONAL: só quando o linter acusa (poupa cota do Gemini).
            (
                html,
                lint_warnings,
                autocritique_outcome,
                autocritique_findings,
                refinement_telemetry,
            ) = await self._maybe_autocritique(html, lint_warnings, label, widget)

        lint_warnings, dead, validations = html_validations(
            html,
            autocritique_outcome=autocritique_outcome,
            autocritique_findings=autocritique_findings,
        )
        # Avisos não-fatais (linter + comandos mortos) → texto do chat (não bloqueiam).
        issues: list[str] = list(lint_warnings)
        if dead:
            self.logger.warning(f"[AI_DYNAMIC] HTML com comandos inexistentes: {dead}")
            issues.append(
                "este widget tem botões ligados a comandos que NÃO existem e não vão funcionar "
                f"({', '.join(dead)}). Para atalhos que funcionam de verdade, peça um deck."
            )

        if issues:
            result['warning'] = "Atenção: " + " ".join(issues)

        candidate_raw = args.get('_telemetry_candidate_id')
        candidate_id = uuid.UUID(candidate_raw) if isinstance(candidate_raw, str) else candidate_raw
        candidate_id = emit_html_widget_generated(
            html=html,
            route=args.get('_telemetry_route', 'create'),
            widget_type='html',
            generation=merge_generation_evidence(
                args.get('_telemetry_generation'), refinement_telemetry,
            ),
            validations=validations,
            candidate_id=candidate_id,
        )
        result['telemetry_candidate_ids'] = [str(candidate_id)]

        return result

    async def _maybe_autocritique(
        self, html: str, lint_warnings: list[str], label: str, widget: dict
    ) -> tuple[str, list[str], str, list[str], dict | None]:
        """
        Auto-crítica CONDICIONAL: chamada só quando o linter já acusou problemas.
        Pede ao LLM para corrigir o HTML e SÓ aceita o resultado se ele REDUZIR o
        número de avisos. Atualiza o widget in-place e devolve também a evidência
        da tentativa para o evento final de HTML.

        Controlada por NEXUS_HTML_AUTOCRITIQUE: 'auto' (default, corrige quando o
        linter acusa) | 'off' (nunca). Mantida barata: 1 passada, gated pelo linter.
        """
        if os.getenv('NEXUS_HTML_AUTOCRITIQUE', 'auto').lower() == 'off':
            return html, lint_warnings, 'skipped', ['disabled_by_configuration'], None

        try:
            from llm import refine_html_widget  # lazy: evita ciclo de import com plugins
            refined, telemetry = await refine_html_widget(html, lint_warnings)
        except Exception as exc:
            self.logger.warning(f"[AI_DYNAMIC] auto-crítica indisponível: {exc}")
            return html, lint_warnings, 'error', [type(exc).__name__], None

        if not refined or refined == html:
            return html, lint_warnings, 'warning', ['no_improvement'], telemetry

        re_warnings, _, _ = html_validations(refined)
        if len(re_warnings) >= len(lint_warnings):
            self.logger.info("[AI_DYNAMIC] auto-crítica não reduziu avisos — mantendo original")
            return html, lint_warnings, 'warning', ['did_not_reduce_lint_findings'], telemetry

        self.logger.info(
            f"[AI_DYNAMIC] auto-crítica: {len(lint_warnings)}→{len(re_warnings)} avisos"
        )
        widget['html'] = refined
        widget['_dynamic_html'] = refined
        return refined, re_warnings, 'passed', [], telemetry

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

        # Execução isolada (Camada 3). O subprocesso revalida o código antes de
        # rodar — não é preciso validar de novo aqui. Timeout 2.5s para caber no
        # orçamento de 3s por widget do tick_loop (runtime.py) + overhead de spawn.
        try:
            new_data = await execute_generate_isolated(code, timeout=2.5)

            # Atualiza apenas os campos de valor — mantém campos internos
            widget_type = widget.get('type', 'stat')
            if widget_type == 'stat':
                widget['value'] = str(new_data.get('value', widget.get('value', '')))
                if 'unit' in new_data:
                    widget['unit'] = new_data['unit']
            else:
                widget['content'] = str(new_data.get('content', widget.get('content', '')))

            widget['_dynamic_error'] = None

        except SandboxTimeout:
            widget['_dynamic_error'] = "Timeout no on_tick (>2.5s)"
            self.logger.warning(f"[AI_DYNAMIC] Timeout on_tick: {widget['id']}")

        except SandboxError as exc:
            widget['_dynamic_error'] = str(exc)[:120]
            self.logger.warning(
                f"[AI_DYNAMIC] Erro on_tick {widget['id']}: {exc}"
            )

        return widget
