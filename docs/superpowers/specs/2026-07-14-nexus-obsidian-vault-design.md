# Design — Vault Obsidian do Nexus

**Data:** 2026-07-14  
**Status:** aprovado para planejamento  
**Vault:** `C:\Users\giovani\Documents\Nexus — Manual do Giovani`  
**Projeto-fonte:** `C:\Users\giovani\Documents\Programming\nexus`

## 1. Contexto

O Nexus já possui documentação técnica madura dentro do repositório, mas Giovani precisa de um ambiente pessoal para aprender o sistema, reconstruir o raciocínio por trás das decisões e preparar a defesa do TCC. Esse ambiente precisa considerar TDAH e dislexia: baixo estímulo, textos curtos, orientação visual e sessões com resultado concreto.

O vault será separado do repositório. Ele não substitui `AGENTS.md`, `CLAUDE.md`, os documentos em `docs/` nem o código. Sua função é transformar essas fontes em entendimento pessoal verificável.

O vault acadêmico existente, `Giovani Vault`, serve apenas como referência de configuração e plugins. Nenhuma nota pessoal, acadêmica ou profissional será copiada para o novo vault.

## 2. Objetivos

O vault deve permitir que Giovani:

1. abra o Obsidian e identifique em poucos segundos uma única pergunta de estudo;
2. siga um comportamento do Nexus do pedido do usuário até o efeito no device;
3. associe explicações a arquivos, funções, testes e métricas reais;
4. registre o que ainda não entende sem poluir a documentação oficial;
5. evolua de “não entendo” para “consigo explicar sem consultar”;
6. prepare respostas curtas e sustentadas por evidências para a banca;
7. reaproveite notas maduras em documentação pública ou site no futuro.

## 3. Fora do escopo da primeira versão

- Criar um site de documentação.
- Versionar ou sincronizar o vault com Git.
- Publicar o conteúdo.
- Copiar toda a documentação técnica do repositório.
- Documentar cada arquivo ou linha do Nexus.
- Instalar uma grande coleção de plugins.
- Criar o tema blueprint; ele fica registrado como tema alternativo futuro.
- Automatizar a análise do código ou manter notas sincronizadas em tempo real.

## 4. Princípios de design

### 4.1 Uma pergunta por vez

A página inicial exibe uma pergunta atual, a fonte principal a consultar e uma ação clara para começar. Mapas, progresso e listas existem, mas não disputam a atenção na abertura.

### 4.2 Um artefato visível por sessão

Cada sessão de aproximadamente 25 minutos deve atualizar uma nota ou um Canvas. “Estudar o backend” não é uma tarefa válida; “explicar como o HTML chega ao iframe” é.

### 4.3 Evidência antes de confiança

Toda explicação relevante aponta para código, teste, log, métrica ou documento-fonte. Uma nota não se torna verde apenas porque foi lida.

### 4.4 Links, não cópias

O repositório é a fonte de verdade técnica. O vault armazena interpretações, perguntas e mapas, usando links absolutos para os arquivos locais do projeto e a propriedade `source_path` para rastreabilidade.

### 4.5 Beleza por consistência

A identidade visual vem de tipografia legível, espaçamento, uma cor de ação, ícones consistentes e uma constelação discreta. Não haverá animações contínuas nem painéis densos.

## 5. Direção visual aprovada

### 5.1 Layout: Foco primeiro

A direção escolhida foi **A — Foco primeiro**.

A abertura contém:

- marcador “uma pergunta por vez”;
- pergunta atual em destaque;
- arquivo ou fluxo principal;
- ação “Iniciar sessão”;
- próximo passo;
- atalho discreto para o mapa relacionado.

O Canvas geral não abre automaticamente. Ele fica a um clique de distância.

### 5.2 Estilo: Constelação suave

A direção escolhida foi **B — Constelação suave**.

- Fundo escuro neutro e sem excesso de painéis.
- Azul do Nexus reservado para ações e estado ativo.
- Pontos e conexões sutis apenas em áreas de destaque.
- Tipografia sem serifa para leitura; fonte monoespaçada apenas para caminhos e símbolos de código.
- Largura de leitura limitada e espaçamento vertical aumentado.
- Cores nunca serão o único indicador de estado; cada cor acompanha um rótulo textual.

O estilo **C — Caderno técnico/blueprint** será documentado como tema futuro, não habilitado na primeira versão.

## 6. Arquitetura de informação

```text
Nexus — Manual do Giovani/
├── 00 · Hoje/
├── 01 · Mapas/
├── 02 · Fluxos/
├── 03 · Componentes/
├── 04 · Segurança/
├── 05 · Evidências/
├── 06 · Decisões/
├── 07 · TCC & Banca/
├── 08 · Glossário/
├── 09 · Diário/
├── 90 · Referências/
├── 99 · Caixa de Entrada/
└── _Sistema/
    ├── Anexos/
    ├── Templates/
    └── Temas/
```

### 6.1 Responsabilidade das pastas

| Pasta | Responsabilidade |
|---|---|
| `00 · Hoje` | Dashboard, pergunta atual e início da sessão. |
| `01 · Mapas` | Canvases gerais e mapas específicos. |
| `02 · Fluxos` | Comportamentos completos, do gatilho ao efeito. |
| `03 · Componentes` | Arquivos, classes e serviços centrais. |
| `04 · Segurança` | Riscos, fronteiras de confiança e camadas de proteção. |
| `05 · Evidências` | Testes, métricas, experimentos e resultados. |
| `06 · Decisões` | Razões, alternativas e consequências arquiteturais. |
| `07 · TCC & Banca` | Narrativa da tese, pitch e perguntas difíceis. |
| `08 · Glossário` | Conceitos explicados em linguagem simples. |
| `09 · Diário` | Registro de cada sessão curta. |
| `90 · Referências` | Artigos, links e material externo. |
| `99 · Caixa de Entrada` | Captura rápida ainda não classificada. |
| `_Sistema` | Templates, anexos, snippets e material operacional. |

## 7. Sistema de notas

### 7.1 Propriedades mínimas

As notas usarão somente as propriedades necessárias ao dashboard e à rastreabilidade:

```yaml
type: component | flow | security | evidence | decision | tcc | glossary | study-session
area: desktop | device | backend | llm | shared | tcc
understanding: unknown | partial | explainable
risk: none | low | medium | high | critical
source_path: caminho absoluto para a fonte principal no projeto Nexus
reviewed_at: YYYY-MM-DD
```

Campos sem sentido para um tipo de nota podem ser omitidos. Não haverá pontuação numérica de domínio.

### 7.2 Estados de entendimento

- **Não entendo:** ainda não consegue descrever o papel da parte estudada.
- **Parcial:** reconhece o fluxo, mas depende da nota ou possui dúvidas materiais.
- **Consigo explicar:** consegue explicar em voz alta, responder perguntas e apontar evidências.

### 7.3 Template de componente

Responde:

- o que este componente faz em uma frase;
- o que entra e o que sai;
- quem o chama e o que ele chama;
- que estado altera;
- quais riscos e falhas importam;
- quais testes ou métricas o sustentam;
- o que ainda não está entendido;
- quais perguntas a banca poderia fazer.

### 7.4 Template de fluxo

Responde:

- objetivo, entrada e saída;
- caminho feliz em etapas curtas;
- caminhos de erro;
- fronteiras de confiança;
- componentes participantes;
- evidências;
- teste de explicação em menos de dois minutos.

### 7.5 Template de sessão

Registra:

- pergunta escolhida;
- o que foi entendido;
- evidência consultada;
- o que continua incerto;
- artefato atualizado;
- próxima pergunta concreta.

Notas de decisão, glossário e evidência usam versões menores desses três formatos, sem criar novos sistemas paralelos.

## 8. Fluxo diário

```text
Abrir Hoje
  → escolher a pergunta exibida
  → seguir o comportamento no código
  → atualizar uma nota ou Canvas
  → explicar em voz alta
  → registrar evidência e próxima dúvida
  → encerrar a sessão
```

O dashboard não tenta gamificar o estudo. Ele mostra apenas:

- pergunta atual;
- fonte principal;
- próximo passo;
- notas com entendimento parcial;
- notas que precisam de revisão;
- acesso discreto aos mapas.

## 9. Recursos do Obsidian

### 9.1 Recursos nativos habilitados

- Canvas
- Properties
- Bases
- Graph View
- Backlinks e outgoing links
- Templates
- Bookmarks
- File Recovery

O Graph View será auxiliar. Os Canvases são os mapas explicativos oficiais do vault.

### 9.2 Plugins comunitários

Somente quatro plugins ficam habilitados na primeira versão:

| Plugin | Uso |
|---|---|
| Templater | Criar notas consistentes com data, título e cursor inicial. |
| Dataview | Gerar listas de perguntas, revisões e entendimento parcial. |
| Homepage | Abrir `00 · Hoje/Hoje.md` ao iniciar. |
| Icon Folder | Reforçar orientação visual na árvore de arquivos. |

As versões já presentes em `Giovani Vault` serão copiadas para o novo vault, evitando dependência de download durante a criação. Apenas os diretórios dos quatro plugins aprovados serão reutilizados; configurações e conteúdo pessoal do vault antigo não serão copiados.

O conteúdo principal não depende de JavaScript executado pelo Dataview. Sem plugins comunitários, notas, links, templates básicos e Canvases continuam acessíveis.

## 10. Conteúdo inicial

### 10.1 Canvases

1. `Mapa Geral do Nexus.canvas`
2. `Fluxo — Widget HTML.canvas`
3. `Segurança — Fronteiras de Confiança.canvas`

O mapa geral mostra as cinco camadas atuais: device, desktop, comunicação, backend e LLM. Cada nó importante abre uma nota real.

### 10.2 Fluxos

1. `Fluxo — Chat para Widget`
2. `Fluxo — Widget HTML em Dois Estágios`
3. `Fluxo — Pressionar Botão no Device`
4. `Fluxo — Tick Loop`
5. `Fluxo — Troca de Perfil`

### 10.3 Componentes

As primeiras notas de componente cobrem:

1. `useChatService.ts`
2. `useSocketConnection.ts`
3. `chat_service.py`
4. `llm.py`
5. `layout_ops.py`
6. `plugins/ai_dynamic.py`
7. `risk.py`
8. `ast_sandbox.py`
9. `sandbox_child.py`
10. `HtmlWidget.tsx`

Essas notas serão baseadas no código presente no momento da criação, não em descrições antigas da conversa.

### 10.4 Segurança, TCC e glossário

O pacote inicial inclui:

- mapa das camadas do sandbox Python;
- fronteiras do HTML gerado e do iframe;
- aprovação humana e Risk Engine;
- pitch de 30 segundos;
- contribuição científica em uma frase;
- banco inicial de perguntas difíceis;
- glossário com os termos técnicos centrais;
- primeira nota de sessão de estudo.

## 11. Integração com o repositório

Cada nota técnica inclui:

- propriedade `source_path`;
- link local “Abrir no projeto” no formato `file:///C:/Users/giovani/Documents/Programming/nexus/...`;
- seção `Evidências` com arquivo, símbolo e teste quando aplicável;
- data `reviewed_at`.

O vault pode explicar o código com palavras diferentes, mas não redefine contratos, portas, plugins ou fluxos. Quando houver divergência, o código e a documentação-fonte vencem.

Nenhum conteúdo de `.env`, chave de API, token, segredo ou arquivo de credencial será copiado ou linkado como material de estudo.

## 12. Tratamento de falhas e envelhecimento

- Ausência de um plugin comunitário não impede a leitura das notas.
- Consultas Dataview ficam em blocos separados do conteúdo essencial.
- Links internos quebrados serão detectados na verificação estrutural.
- Caminhos de código inexistentes serão corrigidos antes da entrega.
- Notas antigas aparecem no dashboard como “precisa revisar” com base em `reviewed_at`.
- A Caixa de Entrada impede que uma descoberta interrompa a sessão atual.
- Conteúdo incompleto recebe `understanding: unknown` ou `partial`; não serão usados placeholders silenciosos.

## 13. Acessibilidade cognitiva e leitura

- Frases curtas e uma ideia por parágrafo.
- Títulos frequentes e listas pequenas.
- Sem blocos longos de texto na página inicial.
- Largura de leitura limitada.
- Espaçamento vertical e altura de linha ampliados.
- Fonte sem serifa legível; monoespaçada apenas para código.
- Cores acompanhadas por texto.
- Sem movimento contínuo.
- Callouts reservados para risco, evidência, dúvida e resposta da banca.

## 14. Verificação

### 14.1 Estrutural

- Todos os arquivos JSON de configuração devem ser válidos.
- Todos os arquivos `.canvas` devem ser JSON Canvas válido.
- Todos os links internos e anexos devem resolver.
- Todos os `source_path` iniciais devem existir no repositório.
- Nenhum segredo deve estar presente no vault.

### 14.2 Funcional

- Homepage abre `Hoje.md`.
- Templater cria cada tipo principal de nota.
- Dataview lista notas parciais e revisões pendentes.
- Cada Canvas abre suas notas vinculadas.
- O vault permanece navegável com plugins comunitários desabilitados.

### 14.3 Visual

- Revisar `Hoje.md`, os três Canvases e os três templates no Obsidian.
- Conferir legibilidade em tema escuro e claro.
- Conferir que a constelação é decorativa e não compete com a pergunta atual.
- Conferir que nenhuma tela exige rolagem horizontal.

## 15. Critérios de aceitação

O vault está pronto quando:

1. existe em `C:\Users\giovani\Documents\Nexus — Manual do Giovani`;
2. abre diretamente na página `Hoje`;
3. apresenta uma pergunta, uma fonte e um próximo passo sem painel denso;
4. contém a estrutura de pastas aprovada;
5. contém os três templates, três Canvases e o conteúdo inicial definido;
6. mantém links verificáveis para o projeto Nexus;
7. funciona de forma degradada sem plugins comunitários;
8. não contém dados do `Giovani Vault` nem segredos do Nexus;
9. passa pelas verificações estrutural, funcional e visual;
10. permite concluir uma sessão curta registrando evidência e próxima dúvida.

## 16. Decisões adiadas

- Tema blueprint como alternativa selecionável.
- Repositório Git próprio para o vault.
- Sincronização entre dispositivos.
- Site gerado a partir das notas maduras.
- Automação de atualização baseada em mudanças do código.
- Métricas de estudo e gamificação.
