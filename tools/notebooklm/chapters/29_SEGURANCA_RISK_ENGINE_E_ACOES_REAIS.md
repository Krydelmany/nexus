# 29 — Segurança, Risk Engine e Ações Reais

## Em uma frase

O Nexus trata a saída LLM como não confiável, combina análise/execução limitada de código, lint de HTML, classificação de risco e allowlists; nenhuma dessas camadas é isolamento absoluto.

## Conceitos básicos necessários

AST descreve sintaxe antes de executar; `RestrictedPython` reduz operações disponíveis; subprocesso separa processo; allowlist aceita somente identificadores conhecidos; CORS controla origens do navegador e token protege rota opt-in.

## Por que isso existe

O sistema gera interface e pode acionar recursos locais; sem fronteiras explícitas, um texto do modelo poderia virar ação de máquina ou código com privilégio indevido.

## Onde aparece no Nexus

`ast_sandbox.py`, `sandbox_child.py`, `html_lint.py`, `risk.py`, `nexus_auth.py`, `command_registry.py` e `plugins/system_actions.py` concentram essas decisões.

## Entrada → processamento → saída

Código dinâmico passa pela análise AST allow/deny e compilação `RestrictedPython`; `execute_generate_isolated` o entrega a processo filho com timeout e limite de memória. O `html_lint` é informativo/non-blocking: produz warnings, tenta auto-refinement e o sucesso continua, com os avisos anexados ao resumo/resposta; a renderização usa iframe `sandbox="allow-scripts"`. Para operação de layout/chat, `classify_risk` retorna LOW/MEDIUM/HIGH/CRITICAL e `is_auto_approved` autoriza somente LOW/MEDIUM. Ações `app`/`system` dependem de configuração permitida e comandos declarados.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Responsabilidade |
| --- | --- | --- |
| `services/nexus-core/ast_sandbox.py` | `execute_generate_isolated` | validação e execução isolada por processo |
| `services/nexus-core/sandbox_child.py` | child | processo de execução e limites |
| `services/nexus-core/html_lint.py` | linter HTML | APIs/padrões proibidos e qualidade básica |
| `services/nexus-core/risk.py` | `classify_risk` | nível de risco e autoaprovação |
| `services/nexus-core/nexus_auth.py` | auth/CORS | token `NEXUS_API_TOKEN` e origens |
| `services/nexus-core/command_registry.py` | Registry | comandos declarados para controles |
| `services/nexus-core/plugins/system_actions.py` | plugins `app`/`system` | ações reais whitelistadas |

## Chamado por / chama

`AiDynamicPlugin` chama a fronteira de sandbox; chat chama risco antes de devolver aprovação; a inicialização constrói o Registry a partir de `get_actions`; socket resolve namespace/action no plugin. As rotas usam autenticação/CORS quando configurados; `system_actions` lê somente as ações da store permitida.

## Estado e efeitos colaterais

Timeout mata/encerra a tentativa no child em vez de manter processo indefinido; memória limitada reduz abuso, mas não elimina riscos de plataforma. A aprovação pendente fica no desktop até decisão. Webhook, abertura de app, macro ou troca de perfil podem produzir efeito externo quando uma ação permitida é realmente acionada.

## Erros e caminhos alternativos

AST/compilação podem rejeitar conteúdo; timeout retorna falha. O linter não rejeita HTML: registra warnings, tenta refinamento e mantém sucesso/HTML original se a tentativa não melhorar. Token ausente é aceitável apenas se o recurso opt-in não foi configurado. Comando ausente no Registry é rejeitado na criação de deck, mas `button_press` não consulta o Registry: o handler tenta resolver plugin/ação e reporta erro quando aplicável.

## Fronteiras de confiança

Não descreva o sandbox como isolamento absoluto: AST, RestrictedPython, subprocesso, timeout e limite de memória são defesa em profundidade, não um contêiner de segurança total. Iframe, CORS e token também têm limites. Aprovação humana reduz risco de operação, mas não valida automaticamente o significado, a URL ou o efeito remoto de uma ação.

## Como modificar com segurança

Comece por teste de bypass antes de relaxar AST/lint. Não acrescente comando no prompt sem `get_actions`/Registry e validação no executor. Trate `system_actions.json` real como dado local sensível; versionar apenas o exemplo sem endpoint/segredo.

## Como provar que funciona

Rode testes de `test_ast_sandbox.py`, `test_risk.py`, lint e system actions; tente AST/API proibida, warnings/auto-refinement HTML, timeout e risco HIGH. **IMPLEMENTADO**: as camadas e símbolos citados constam no código. **NÃO VERIFICADO EM RUNTIME**: não houve sandbox hostil, webhook real, autenticação ou CORS em produção nesta tarefa.

## Limitações e partes não verificadas

Defesas são dependentes de versão/plataforma e não substituem isolamento de SO/contêiner quando exigido. Whitelist só é tão segura quanto sua configuração e as permissões da conta que executa o backend.

## Perguntas de revisão

1. Quais níveis recebem autoaprovação?
2. Por que timeout e memória não equivalem a isolamento absoluto?
3. Onde um novo comando de deck precisa aparecer?
