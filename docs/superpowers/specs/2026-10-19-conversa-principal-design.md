# Conversa Principal — desenho (2026-10-19)

## Por quê

O assistente do Nexus errava pedidos simples quando a conversa tinha mais de uma
mensagem. Os logs reais (`logs/llm_trace.log`, set–out/2026) mostraram a causa:
uma camada de regras por palavra (`tool_selection.py`, `typesafe_router.py` e o
"contrato do turno" em `chat_service.py`, ~2.300 linhas) decidia antes do modelo
quais tools ele podia ver e depois trocava chamadas do modelo por chamadas
"determinísticas". Cada conserto abria o erro seguinte (16 commits no roteador
desde julho). Exemplos: a skin do Cara de Barro (19/10), o deck que virou skin do
Media Player (17/09) e "2 widgets aleatórios" que não criou nada (18/10).

A referência de produto é a conversa principal do Muse (Meta): o assistente
entende o pedido pela conversa inteira, age, vê o resultado e responde o que
aconteceu de verdade.

## Decisões

1. **O modelo entende; o código valida.** Saem a seleção de tools por regex, o
   roteador TypeSafe, o contrato de cobertura, as chamadas determinísticas e os
   planos pendentes de tela cheia. Ficam todas as travas de segurança: risco e
   aprovação humana (`risk.py`, propostas), preflight de geometria, guarda de
   remover+recriar, lote transacional, validação de widgets e comandos, sandbox.
2. **Catálogo completo em todo turno.** As 9 tools de layout viram 3
   (`layout_edit_widget`, `layout_arrange`, `layout_undo`); com as 13 dos plugins
   são 16, o teto do OpenCode Go. `conversation/tools.py` expande cada chamada
   nas operações internas de sempre, então execução, risco e telemetria não mudam.
3. **Laço curto com fatos do host** (`conversation/agent.py`). O executor roda
   num rascunho; o resultado de cada chamada (ok, FALHOU, ignorado, o painel
   resultante e se precisa de aprovação) volta ao modelo como mensagem `tool`, e o
   modelo continua até responder sem pedir mais nada — a resposta final sempre é
   escrita já sabendo o resultado. No máximo 3 rodadas com tools; esgotadas logo
   após uma ação, uma rodada só de texto (sem tools, resultados em texto) escreve a
   frase final. `__last_added__` vale no turno inteiro (criar numa rodada e editar
   na seguinte). É o mesmo padrão da síntese de plugins de botão.
4. **Memória do turno.** O payload traz `history_entry`: a resposta mais um
   "[Registro do Nexus — ...]" com o que foi feito (inclusive o tema pedido). O
   Desktop envia isso no lugar do texto exibido no turno seguinte. Com aprovação
   pendente, vêm também as versões "aprovado" e "recusado".
5. **O gerador do estágio 2 recebe o pedido inteiro** (as últimas falas da
   pessoa), não só a última frase.
6. **Prompt 4.x**: princípios curtos no lugar da escada de remendos
   (regras fixas de ~5.200 para ~1.900 tokens; system prompt de ~6.100 para ~2.600).
   4.0.0 foi a versão medida no teste cego; 4.1.0 acrescenta "termine todos os itens
   do pedido composto" e "para corrigir um valor, edite o cartão".
7. **Um fluxo só** (`conversation/pipeline.py`) para `/api/chat` e o stream;
   `chat_service.py` virou fachada.

## Medição

`scripts/eval_conversation.py` + `scripts/conversation_set.json` (35 cenários,
20 de calibração e 15 cegos, categorias da Tabela 1 do relatório), congelado por
hash antes das mudanças. Ver `docs/experiments/conversation-eval.md`.

## Fora deste trabalho

- Reorganizar os ~40 arquivos soltos da raiz do backend em pacotes: muda
  imports em muitos testes e em código que outra sessão está editando; fica
  para depois do merge.
- Heurísticas de resize de HTML por palavra (`_is_geometry_only_request` etc.)
  continuam no executor: decidem custo do estágio 2, não intenção.
- Gemini não foi testado ao vivo (créditos esgotados): o adapter recebe os
  turnos do laço como texto marcado, coberto por teste unitário.
