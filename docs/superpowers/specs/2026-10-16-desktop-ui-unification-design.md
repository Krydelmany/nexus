# Desktop: linguagem única de interação — design

Data: 2026-10-16 · Escopo: `apps/desktop` (+ `services/nexus-core` nos ciclos B e D)

## Objetivo

O desktop misturava implementações paralelas do mesmo padrão: três botões de "limpar" com
animações diferentes, seis diálogos com estilos próprios, quatro formas de feedback, carregamentos
em texto e duas telas (Suporte/Logs) em estilo inline legado. O objetivo é uma linguagem única de
confirmação, diálogo, feedback e carregamento, sem mudar o comportamento do Core.

Regra de construção: cada componente compartilhado nasce junto do primeiro consumidor real. Nada
de infraestrutura antes do uso.

## Ciclos (cada um entregável sozinho)

| Ciclo | Itens | Nasce aqui |
|---|---|---|
| A. Interações rápidas | skip link, limpar, biblioteca | `TrashIcon` + `ConfirmButton`, toggle animado |
| B. Estúdio: tamanhos e skins | prévia de tamanhos, aba Skins | `WidgetSizeMiniature`, chips de alvo, prévia simulada pelo Core |
| C. Diálogos e feedback | modais, feedbacks, perfil | `Dialog`, `ConfirmDialog`, `Notice`, perfil expandido |
| D. Telas restantes | skeletons, Suporte, Atividade | `Skeleton`, Suporte e Atividade novos, diário no Core |

## Ciclo A

1. **Skip link.** Continua existindo (acessibilidade, WCAG "contornar blocos"). O flash no F5 vinha
   do CSS carregado via JS; o estilo que esconde o link agora também é inline no `index.html`.
2. **Limpar.** `TrashIcon` (corpo + tampa articulada, a do "Limpar todos os widgets") e
   `ConfirmButton` (arma no 1º toque, confirma no 2º, vermelho suave, pop de armado). Os três
   botões (`ChatPanel`, `RightPanel`, `WidgetStudio`) o usam; cada um mantém o dono do seu estado
   de confirmação. O `WidgetInspector` troca só o ícone. A barra de contagem regressiva do
   "Limpar conversa" saiu (o visual de referência não a tinha).
3. **Biblioteca.** Rótulo fixo ("Biblioteca") com `aria-expanded`, para o botão não mudar de
   largura sob o mouse. A rail anima a largura (cortina) em vez de sumir por `hidden`.

## Ciclo B

- **Tamanhos.** `WidgetMiniature` limitava a 2 colunas e escalava cada widget para o próprio
  quadrado, então todos pareciam iguais. `WidgetSizeMiniature` desenha cada tamanho numa mini-grade
  4×4 na mesma escala. No hover (detalhe da biblioteca e inspetor), o palco mostra o painel como
  o Core o deixaria. O resize real recompacta a grade e recusa o que não cabe, então a prévia vem
  de uma simulação do próprio Core: `POST /api/widget/resize/preview` (não persiste nem
  transmite). Tamanhos que não cabem aparecem marcados ("não cabe") e indisponíveis.
- **Aba Skins.** Fica, como biblioteca de gestão (todas as skins, prompt de criação, exclusão).
  O alvo vira chips (um por widget que aceita skin); o `<select>` nativo, que abria a paleta do
  SO fora do tema, saiu. "Gerenciar skins" virou "Ver todas as skins".

## Ciclo C

- `Dialog` único (foco preso, Esc só no diálogo do topo, retorno de foco, portal no `body`) com
  painel **opaco** (`--nx-panel`). A causa do "vidro estranho" dos modais era usar
  `--studio-surface` (= `s1`, `rgba(255,255,255,0.045)`) como fundo. Migrados: skin-detail, config
  HTML, ajuda das métricas (painel lateral), deck de apps, revisão de código e perfil.
  `ConfirmDialog` substitui o `confirm()` nativo de excluir perfil.
- `Notice` (aviso em linha) e o toast do Estúdio compartilham ícone e tom; erro anuncia como
  `alert`, o resto como `status`.
- Perfil: "Personalizar mais" abre um painel à direita (480 → 920px, centralizado) com a prévia do
  device; abaixo de 980px o painel entra empilhado.

## Ciclo D

- **Skeletons** (`Skeleton`, `SkeletonRegion`, `PageSkeleton`, `DialogSkeleton`) no lugar dos
  "Carregando…" do App, perfil, skins (grade e prévias), diálogo da skin, deck de apps,
  provedores e plugins. Métricas já tinha o seu.
- **Suporte:** estado do Core, do dispositivo e do provedor de IA; "Copiar diagnóstico" (sem
  conversas nem conteúdo de widgets); link para abrir issue com o diagnóstico; problemas recentes;
  respostas rápidas.
- **Atividade** (antes "Logs"): linha do tempo por dia com autor (Você, Assistente, Dispositivo,
  Sistema), pedidos ao assistente (o que foi pedido, o que foi feito, aprovação automática ou não,
  risco, modelo reserva, duração), problemas, filtros com contagem, busca, ao vivo e limpar.
  - Backend: `activity_log.py` (JSONL em `logs/activity.jsonl`, teto de 500 eventos compactado em
    lotes, separado da telemetria de pesquisa), `GET /api/activity`, `DELETE /api/activity` e o
    evento de socket `activity_event`. O autor vem de um contextvar (`acting_as`).
  - Fontes: `layout_store.save_layout` (toda mudança nomeada, inclusive desfazer/refazer; ticks e
    estado interativo ficam de fora), `_record_llm_call` e as falhas do LLM, aprovação e recusa de
    propostas, skins salvas/excluídas, provedor/modelo/perfil/aparência do dispositivo, conexão do
    dispositivo, ações de sistema do dispositivo (abrir app, webhook, macro) e início do Core.
  - Privacidade: o pedido ao assistente é guardado truncado (110 caracteres no detalhe), em
    arquivo local ignorado pelo git. O relatório de Suporte nunca inclui prompts.

## Fora de escopo

Mudar contratos do device, o sandbox ou os tiers de segurança; alterar prompts.
