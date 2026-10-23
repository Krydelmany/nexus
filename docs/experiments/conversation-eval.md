# Avaliação das conversas (Cap. 5.1) — 2026-10-19

Mede se o assistente faz o que a pessoa pediu, conversa inteira, no caminho real do
chat. Serve à decisão D4 do [`RECOVERY_PLAN.md`](../RECOVERY_PLAN.md): os números do
Cap. 5.1 do relatório (35 cenários, 99,0%, 945 tokens, ~1,1 s) não tinham artefato no
repositório; estes têm.

## O que é medido

- **Conjunto:** [`scripts/conversation_set.json`](../../services/nexus-core/scripts/conversation_set.json),
  35 cenários com a divisão do relatório: 20 de calibração e 15 cegos, nas categorias e
  quantidades da Tabela 1 (12 criação, 8 layout, 3 diálogo, 3 fallback, 9 multiturno).
  Os cegos B10–B15 reproduzem conversas reais que falharam (`logs/llm_trace.log`,
  set–out/2026): a skin do Cara de Barro, o deck que virou skin, a troca do deck pelo
  player, "2 widgets aleatórios", "o mesmo tema no deck" e a correção de duração.
- **Congelamento:** SHA-256 do arquivo (fins de linha normalizados) em
  [`conversation_set.sha256`](../../services/nexus-core/scripts/conversation_set.sha256),
  `e0a922a2491f…`, gravado **antes** de qualquer mudança no chat. O runner recusa rodar
  os cegos se o arquivo mudar.
- **Critério:** o resultado no painel (widgets, tamanhos, posições, tema aplicado e o
  pedido que chegou ao gerador de tema) e o texto mostrado — não o nome das tools.
  Assim a mesma suíte mede o código antes e depois da troca das tools. Um cenário
  passa se todos os turnos e a verificação final passam.
- **"Disse que fez e não fez":** turno cujo texto afirma uma mudança (criei, apliquei,
  removi...) sem o painel ter mudado.
- **Caminho:** `chat_service.process_chat_request`, turno a turno, num `NexusContext`
  isolado. É real: prompt, seleção/catálogo de tools, execução dos plugins num rascunho,
  risco. É substituído, para repetir e baratear: o gerador de HTML/skin (estágio 2)
  devolve um HTML fixo e guarda o pedido; a rede do clima e do HTTP monitor responde
  com dados fixos; telemetria e diário ficam desligados. Propostas que pedem
  aprovação humana são aprovadas como se a pessoa clicasse.
- **Ambiente:** PC (WSL2, Ubuntu, Python 3.14.4), OpenCode Go com
  `deepseek-v4.1-flash`, sem provider de reserva, 3 rodadas completas.

Runner: [`scripts/eval_conversation.py`](../../services/nexus-core/scripts/eval_conversation.py).
Resultados brutos (todas as respostas, chamadas, operações e tempos) nesta pasta:
[`conversation-eval/`](conversation-eval/).

## Versões medidas

| Rótulo | Código | Prompt | Situação dos cegos |
|---|---|---|---|
| antes | `fc7bd69` (integracao/2026-10-07), roteador por palavras | 3.19.2 | cegos de verdade |
| 4.0.0 | Conversa Principal (`feat/conversa-principal`, ainda sem commit) | 4.0.0 | **cegos de verdade** — primeira medida depois das mudanças |
| final | 4.0.0 + "sempre ver o resultado e continuar" + `__last_added__` no turno inteiro | 4.1.0 | **já vistos**: as mudanças vieram da análise dos erros da 4.0.0 |

O código das três medições estava sem commit; o `git_sha` não foi gravado porque o
runner rodou no WSL, que não lê o caminho do worktree do Windows. O commit que
contiver este documento é a referência do código "final".

## Resultados

| Categoria | antes | 4.0.0 | final |
|---|---|---|---|
| Criação de widgets nativos | 33/36 (91,7%) | 30/36 (83,3%) | 35/36 (97,2%) |
| Operações de layout e grade | 18/24 (75,0%) | 24/24 (100,0%) | 24/24 (100,0%) |
| Diálogos puros e conversação | 9/9 (100,0%) | 9/9 (100,0%) | 9/9 (100,0%) |
| Fallbacks e comandos inválidos | 9/9 (100,0%) | 9/9 (100,0%) | 9/9 (100,0%) |
| Desambiguação em múltiplos turnos | 18/27 (66,7%) | 23/27 (85,2%) | 25/27 (92,6%) |
| **Calibração (20)** | 57/60 (95,0%) | 60/60 (100,0%) | 60/60 (100,0%) |
| **Teste cego (15)** | 30/45 (66,7%) | 35/45 (77,8%) | 42/45 (93,3%)* |
| **Total (35 × 3)** | 87/105 (82,9%) | 95/105 (90,5%) | 102/105 (97,1%)* |

\* cegos já vistos; não é medida de generalização.

| Medida por turno (129 turnos) | antes | 4.0.0 | final |
|---|---|---|---|
| Tokens de entrada (média) | 9.424 | 11.999 | 16.555 |
| Tokens de entrada (P95) | 13.941 | 13.884 | 27.503 |
| Tokens de saída (média) | 351 | 284 | 297 |
| Tempo do LLM, média (ms) | 4.371 | 3.827 | 4.508 |
| Tempo do LLM, P50 (ms) | 3.250 | 3.382 | 3.765 |
| Tempo do LLM, P95 (ms) | 12.179 | 6.784 | 9.541 |
| Chamadas ao LLM por turno (média) | não medido (≥ 1) | 1,70 | 1,80 |
| Disse que fez e não fez | 0/129 | 0/129 | 0/129 |

Tempo do LLM = soma das chamadas do turno ao orquestrador, sem o estágio 2 (gerador
de HTML, substituído aqui) e sem a renderização no device.

## O que mudou entre as versões

- **antes → 4.0.0.** Os erros do "antes" vinham do roteador: "muda o nome do timer"
  só recebia a tool de criar timer (L05, 0/3); "manda o relógio pra baixo", "troca o
  deck pelo player pronto" e "o mesmo tema no deck" falhavam por tools escondidas ou
  briefing trocado (B04, B12, B14, 0/3). Todos passaram na 4.0.0 (3/3).
- **Regressão da 4.0.0.** Pedidos com dois itens ("relógio grande **e** a bateria",
  "monitor **com** tema", "2 aleatórios") ficaram pela metade: o DeepSeek faz um item
  por vez e o laço parava quando a primeira ação dava certo. O roteador antigo forçava
  a cobertura; por isso B03 passava antes.
- **4.0.0 → final.** O modelo passou a sempre ver o resultado e continuar até
  responder; `__last_added__` passou a valer entre rodadas (criar numa e editar na
  seguinte). Sobraram 3 falhas em 105 (B02, B13 e B15, uma vez cada).
- **Custo.** O laço gasta mais tokens (média 9,4k → 16,6k por turno), porque cada
  rodada reenvia prompt, tools e histórico. Em compensação o system prompt caiu de
  ~6.100 para ~2.600 tokens, as tools de 22 para 16, e a cauda de latência caiu
  (P95 12,2 s → 9,5 s).

## Limitações

- Os cegos foram escritos pelo mesmo autor das mudanças e a partir de falhas reais
  conhecidas: medem as falhas observadas, não generalização ampla.
- Depois da 4.0.0 os cegos foram analisados; a versão final não tem medida cega. Para
  o relatório, use a 4.0.0 como número cego **ou** escreva 15 cenários cegos novos
  (de preferência pela outra pessoa da dupla), congele o hash e rode a final neles.
- Um provider e um modelo; 3 rodadas com o mesmo modelo não são observações
  independentes.
- O estágio 2 (gerador de HTML) foi substituído; a qualidade visual dos temas não
  entra aqui. Rodou no PC (WSL), não no Raspberry Pi.

## Para o relatório (texto sugerido, revisar antes de usar)

- **3.4 / 5.1 — método:** "A acurácia foi medida pelo resultado no painel: um cenário
  passa quando, ao fim da conversa, os widgets, tamanhos, posições e temas
  correspondem ao pedido e o texto não afirma mudança que não ocorreu. Os 35 cenários
  (20 de calibração e 15 cegos) foram congelados por hash antes das alterações e
  executados três vezes no caminho real do chat, com o gerador de HTML substituído
  por um stub."
- **4.x — motor de conversa:** trocar a "seleção conservadora de ferramentas"
  (`tool_selection.py`) pelo catálogo completo com três tools de layout e pelo laço em
  que o host devolve o resultado de cada ação ao modelo antes da resposta final.
- **5.1 — números:** os 945 tokens e ~1,1 s não são reproduzíveis com o código atual;
  substituir pelas tabelas acima, dizendo o que é tempo do LLM e o que ficou fora.

## Como repetir

```bash
cd services/nexus-core
NEXUS_LLM_PROVIDER=opencode_go NEXUS_LLM_MODEL=deepseek-v4.1-flash NEXUS_LLM_FALLBACK_PROVIDER= \
  python scripts/eval_conversation.py --split all --runs 3 --label <rótulo>
```

Chama o LLM real (custo): rodar só com autorização. `--split calibration` serve para
iterar sem tocar nos cegos.
