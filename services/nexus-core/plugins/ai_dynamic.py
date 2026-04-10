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
