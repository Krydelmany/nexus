# Nexus — North Star do TCC (escopo congelado)

> **Filtro único.** Antes de construir, testar ou consertar QUALQUER coisa, pergunte:
> *"Isso serve à frase da tese E a um dos 2 domínios?"* Se não → **corta**.
> Este documento vence qualquer ideia nova que apareça no meio do caminho.

---

## 1. Frase da tese (a afirmação que vamos defender)

> *Um painel IoT cujo motor de **UI generativa** — orquestrado por um LLM via **componentes
> nativos validados** (não HTML cru) — **reconfigura e adapta** a interface em tempo real ao
> **perfil do usuário**, demonstrado em **dois domínios contrastantes** (educação infantil e
> acessibilidade para idosos), rodando em **hardware real** (Raspberry Pi).*

Defensável, falsificável, escopada e nova.

## 2. Posicionamento (onde isso se encaixa na literatura)

Campo: **Generative UI / Generative Interfaces for LLMs** (área ativa 2025-2026).
**Diferencial vs estado da arte:** a maioria dos trabalhos (Google GenUI, GenerativeGUI, etc.)
gera markup/HTML cru OU roda em chat na nuvem. O Nexus combina 4 coisas que ninguém junta:
1. componentes **nativos** validados (server-driven, não "LLM pinta pixels");
2. em **hardware IoT físico** (Pi), não browser na nuvem;
3. com **adaptação por perfil** de usuário;
4. provado em **2 domínios contrastantes** com estudo de usuário.

## 3. Os 2 domínios — CONFIRMADO ✓ (validar com a coordenadora)

> **Educação (A) + Acessibilidade (B).** Escolhido por: força acadêmica (acessibilidade
> adaptativa tem lacuna de pesquisa documentada), impacto social, e contraste máximo
> lúdico↔acessível — o melhor palco pra provar a adaptação por perfil.

### Domínio A — Educação (criança / professor) · perfil `joao-8`
- **Hero demo:** o professor pede em linguagem natural e o painel monta a tela da atividade —
  com visual lúdico, cores e linguagem de criança.
- **Hero widgets/ações (3-5, só estes):**
  1. Timer/cronômetro lúdico de atividade *(já existe)*
  2. Rotina/checklist visual da aula *(widget de lista nativo — a construir)*
  3. Explicador visual de UM conceito *(ai_dynamic HTML — uso BOM: visual, não controle)*
  4. Placar/contador de pontos (gamificação) *(stat nativo)*
  5. Deck de atalhos do professor *(deck nativo — já existe)*

### Domínio B — Acessibilidade (idoso / baixa visão) · perfil `maria-75`
- **Hero demo:** a MESMA frase ("preciso de um lembrete de remédio") gera uma interface
  **completamente diferente** — fontes enormes, alto contraste, ≤3 elementos.
- **Hero widgets/ações (3-5, só estes):**
  1. Lembrete/relógio grande de remédio *(texto/nota nativo — a construir)*
  2. Timer de cozinha grandão *(já existe)*
  3. Controle de mídia simplificado, 1-2 botões enormes *(deck/media — já existe)*
  4. Clima/temperatura simples *(já existe)*
  5. Botão de ajuda/emergência *(deck → webhook via system_actions Tier 2)*

> **Vinheta de "alcance" (NÃO é alvo de avaliação):** produtividade/dev (perfil `ana-pro`) — o
> deck + system_actions aparecem na defesa só pra mostrar que o motor generaliza. Não gasta esforço.

## 4. Fora do escopo (explícito — é o que para o whack-a-mole)
- ❌ Widget por caso isolado (poema, etc.).
- ❌ Perseguir cada quebra de HTML cru / "perfeição" do HTML.
- ❌ Segurança exaustiva além dos 2 tiers básicos.
- ❌ "Cobrir todo mundo" criando mais widgets.

## 5. O que vamos MEDIR (a avaliação = o que vira capítulo)
- **Estudo de usuário pequeno (N=6-10) por domínio** (padrão da área).
- Instrumentos: **SUS** (usabilidade) + **NASA-TLX** (carga mental).
- **Métricas do sistema (já logadas em `metrics.jsonl`):** tempo de tarefa, taxa de
  coerção/quebra de widget, acerto de tool-call, **correção da adaptação por perfil**, latência.
- (Opcional, forte) **comparação multi-modelo** (Gemini vs Claude vs local) como capítulo.

## 6. Motor já pronto (NÃO se reconstrói — só se usa)
Orquestração LLM + function calling · command registry + deck nativo + validação (fim dos
botões fake) · perfis adaptativos no prompt · auto-fit + dimensões cientes de coluna ·
segurança (token + CORS + sandbox + memória + 2 tiers).

## 7. Decisões
- [x] **Par de domínios: Educação + Acessibilidade** ✓
- [ ] Adaptação nativa por perfil (tema global: fonte/contraste) além do HTML do LLM — **P1, próximo passo**.
- [ ] Onde mora a whitelist do `system_actions` (arquivo vs `.env`).
- [ ] Modelo para orquestração rápida (Fase 3).
