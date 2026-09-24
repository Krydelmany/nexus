# Estúdio de Widgets do Nexus

> **Status:** documento histórico. O estúdio atual divergiu deste spec (duas abas Layout/Widgets, skins no inspetor e drag-and-drop no canvas). Use o código como fonte de verdade.

## Objetivo

Unificar as áreas desktop de Widgets e Skins em uma única experiência de composição, sem misturar suas regras de domínio. A nova página deve permitir entender o que está no device, selecionar uma instância real e então adicionar, redimensionar, personalizar, salvar ou remover com alvo e resultado explícitos.

A página tem um único trabalho: **compor a interface física de 800×480 do Nexus com segurança e clareza**.

## Decisões aprovadas

- A barra lateral terá somente a entrada `Widgets`; `Skins` deixa de ser uma página de primeiro nível.
- A página abre em `No device`, com o layout real como elemento principal.
- Um widget é selecionado diretamente no preview e editado por um inspetor lateral.
- `Catálogo` e `Skins` permanecem capacidades distintas dentro da mesma página.
- A biblioteca continua exibindo todas as skins quando não há um alvo selecionado.
- Quando há um widget compatível selecionado, a biblioteca prioriza as skins compatíveis e toda aplicação aponta explicitamente para aquela instância.
- A refatoração é visual e funcional: não será apenas um contêiner novo envolvendo as galerias atuais.

## Arquitetura da experiência

### Estrutura principal

A página `WidgetStudio` coordena três modos internos, preservando a seleção ao alternar entre eles:

1. `No device`: preview 800×480 e inspetor da instância selecionada.
2. `Catálogo`: widgets disponíveis, tamanhos válidos e estado de instalação.
3. `Skins`: biblioteca completa, filtros e contexto do alvo selecionado.

O estado compartilhado continua sendo `deviceWidgets`, atualizado pelo fluxo Socket.IO existente. O estúdio mantém apenas estado de interface: modo ativo, `selectedWidgetId`, filtros, operações em andamento e feedback local.

Ao carregar, o primeiro widget é selecionado quando existir. Se o widget selecionado desaparecer após uma atualização, a seleção avança para a primeira instância restante; com layout vazio, torna-se nula.

### Limites de domínio

- O catálogo continua criando e removendo instâncias por ações determinísticas, sem LLM.
- A biblioteca continua usando a API de skins e o sandbox de preview já existentes.
- Skins continuam válidas apenas para `media_player`, `system_monitor` e `button_grid`.
- Não haverá fusão entre persistência de skins, catálogo de plugins e contratos de widget.
- O backend recebe apenas uma ação estreita de redimensionamento direto, reutilizando `apply_layout_operation('reorder_widget')` para validar, compactar e registrar o layout.

## Layout e linguagem visual

### Composição

Em telas largas, `No device` usa uma grade assimétrica:

```text
┌──────────────────────────────────────────────────────────────┐
│ COMPOSIÇÃO · DEVICE 800×480                  ● Conectado     │
│ Seu device, por inteiro                                     │
│ [ No device ] [ Catálogo ] [ Skins ]                        │
├───────────────────────────────────────┬──────────────────────┤
│                                       │ Widget selecionado   │
│          PREVIEW 800×480              │ nome, tipo e estado  │
│                                       │ tamanho              │
│       seleção + signal trace ─────────│ aparência            │
│                                       │ ações                │
├───────────────────────────────────────┴──────────────────────┤
│ orientação contextual ou estado da última operação          │
└──────────────────────────────────────────────────────────────┘
```

De `760px` a `1099px`, o inspetor fica abaixo do palco. Abaixo de `760px`, os modos continuam acessíveis por uma faixa horizontal, o preview mantém a proporção e os controles passam a uma coluna. A página não depende de hover.

### Assinatura visual

O palco real é o hero funcional, sem banner decorativo. A célula selecionada recebe:

- contorno ciano/azul acompanhando sua geometria real;
- leve elevação, sem alterar o tamanho percebido;
- uma `signal trace` horizontal até a borda do palco;
- o mesmo marcador luminoso no cabeçalho do inspetor.

A linha existe para comunicar alvo, não como ornamento. Ela some no layout empilhado e com movimento reduzido.

### Tokens

O CSS do estúdio será escopado e receberá variáveis derivadas de `Theme`, como a tela de Métricas. A paleta de referência do tema escuro é:

- `Void` `#000000`: fundo;
- `Obsidian` `#1C1C1E`: superfície principal;
- `Graphite` `#2C2C2E`: controles secundários;
- `Nexus Blue` `#0A84FF`: seleção e ação primária;
- `Signal Cyan` `#64D2FF`: foco e contexto;
- `Success Green` `#32D74B`: confirmação real.

Os temas claro, escuro e mono continuam funcionando; previews externos ao iframe não usarão fundos escuros hardcoded.

### Tipografia

- `Outfit`: título da página, nomes de widgets e títulos de seção;
- `Inter`: descrições, botões e conteúdo operacional;
- `JetBrains Mono`: dimensões, coordenadas, contagens e estado do device.

## Modo `No device`

### Palco

`DeviceMiniature` será estendido para aceitar seleção controlada sem mudar o comportamento do preview usado no `RightPanel`. Quando `onSelectWidget` for fornecido, cada célula oferece um alvo de interação por mouse e teclado, rótulo acessível e estado selecionado.

Layout vazio mostra a moldura 800×480 com uma única orientação: `Adicione seu primeiro widget`, levando ao Catálogo.

### Inspetor

O inspetor mostra somente ações que existem para a instância selecionada:

- nome, tipo e estado visual atual;
- tamanho atual e opções suportadas pelo tipo;
- skin ativa ou aparência nativa;
- `Ver skins compatíveis` para tipos com skin;
- `Restaurar aparência nativa` quando houver `_skin_html`;
- `Salvar na biblioteca` para uma skin ativa ainda não salva;
- remoção da instância com confirmação temporária de três segundos.

O salvamento de skin sai do bloco duplicado do `RightPanel` e passa ao inspetor. O `RightPanel` permanece focado no acompanhamento do Assistente e no preview compacto do device.

Redimensionar só confirma após o backend aceitar a operação. Os tamanhos disponíveis vêm da mesma definição usada pelo catálogo; não são oferecidas variantes visualmente inválidas para o tipo.

## Modo `Catálogo`

O conteúdo funcional atual será preservado e redesenhado dentro da linguagem do estúdio:

- preview fiel;
- descrição curta;
- tamanhos válidos;
- estado instalado e instâncias existentes;
- adicionar, remover e criar Deck de Programas;
- feedback no próprio card.

Os dados do catálogo serão extraídos para um módulo compartilhado da página, permitindo que o inspetor reutilize nomes, compatibilidade, tamanhos e identificação de instâncias sem duplicar regras.

Não serão adicionados busca, ordenação ou categorias nesta etapa: o catálogo atual é pequeno e esses controles aumentariam a densidade sem resolver um problema presente.

## Modo `Skins`

### Biblioteca e alvo

- Sem seleção: exibe todas as skins e mantém os filtros por tipo.
- Widget compatível selecionado: abre com `Compatíveis` ativo, mostra o alvo no cabeçalho e permite alternar para `Todas`.
- Widget sem suporte selecionado: mostra a biblioteca completa e informa que aquele tipo usa aparência nativa; aplicar fica indisponível.
- O usuário nunca aplica uma skin no “primeiro widget do tipo”. O `widget_id` sempre vem da seleção explícita.

### Ações

- `Aplicar` aguarda `response.ok` e o status estruturado antes de confirmar.
- `Restaurar nativo` aguarda confirmação do backend.
- `Excluir da biblioteca` mantém confirmação temporária e explica que uma instância que já usa o HTML não muda até receber outra aparência.
- O detalhe da skin mantém preview grande e prompt de origem, mas vira um diálogo acessível com foco inicial, `Escape`, trap de foco, backdrop e devolução do foco.

## Estados e tratamento de erro

Toda mutação possui estado `idle`, `pending`, `success` ou `error` associado ao alvo. Operações concorrentes que poderiam afetar a mesma instância ficam bloqueadas; outras partes da página continuam navegáveis.

- Falha inicial de skins: estado de erro com `Tentar novamente`.
- Falha de atualização com dados existentes: mantém a biblioteca visível e mostra aviso de dados preservados.
- Falha ao aplicar, restaurar, salvar, excluir, redimensionar ou remover: mensagem explícita junto à ação; nenhum sucesso otimista.
- Layout/skins vazios: orientação com uma ação concreta, sem mensagens genéricas.
- Atualização Socket.IO é a fonte final para o estado exibido no palco.

## Movimento

O movimento é concentrado em momentos funcionais:

1. entrada coordenada de cabeçalho, palco e inspetor em até `360ms`;
2. troca de seleção em `180–220ms`, com contorno e signal trace;
3. transição curta de conteúdo entre modos;
4. pulso único após confirmação real de uma operação.

Não haverá animação ambiente em todos os cards. Hover continua com elevação máxima de `2px`. `prefers-reduced-motion` remove deslocamentos, traces animados, shimmer e transições não essenciais.

## Acessibilidade

- Modos usam semântica de tabs com `aria-selected`, roving focus e setas do teclado.
- Widgets no palco são selecionáveis por teclado com rótulo contendo nome, tipo e tamanho.
- Todo controle tem foco visível derivado de `Signal Cyan`.
- Feedback usa `aria-live` sem mover o foco automaticamente.
- Diálogos seguem o contrato de acessibilidade de `MetricsHelpDialog`.
- Cor nunca é o único indicador de seleção, sucesso, erro ou compatibilidade.
- `--ui-scale` continua respeitado em textos e controles.

## Componentes afetados

### Novos

- `apps/desktop/src/components/widget-studio/WidgetStudio.tsx`
- `apps/desktop/src/components/widget-studio/DeviceWorkspace.tsx`
- `apps/desktop/src/components/widget-studio/WidgetInspector.tsx`
- `apps/desktop/src/components/widget-studio/widgetCatalog.ts`
- `apps/desktop/src/components/widget-studio/widgetStudioState.ts`
- `apps/desktop/src/components/widget-studio/widget-studio.css`

### Refatorados

- `App.tsx`: carrega a página unificada e passa layout, conexão e ações.
- `Sidebar.tsx` e `types/desktop.ts`: removem a página de primeiro nível `skins`.
- `DeviceMiniature.tsx`: seleção opcional e controlada.
- `WidgetGallery.tsx`: vira o conteúdo do modo Catálogo e passa a usar CSS escopado/dados compartilhados.
- `SkinsGallery.tsx`: vira o conteúdo do modo Skins, recebe alvo explícito e corrige estados assíncronos.
- `RightPanel.tsx`: remove somente o fluxo duplicado de salvar skin.
- `useDesktopController.ts`: expõe redimensionamento direto com resultado estruturado.
- `api_routes.py`: adiciona endpoint direto e estreito de redimensionamento.

Os componentes podem ser subdivididos durante a implementação caso um arquivo concentre responsabilidades demais, mas não serão criadas abstrações fora deste fluxo.

## Fluxos de dados

### Selecionar e redimensionar

1. Usuário seleciona a instância no palco.
2. `WidgetStudio` atualiza `selectedWidgetId`.
3. Inspetor oferece apenas tamanhos permitidos pelo tipo.
4. Desktop envia `widget_id` e `size` ao endpoint direto.
5. Backend aplica `reorder_widget`, valida/compacta, persiste e emite `config_update`.
6. O socket atualiza o palco; só então a UI confirma.

### Aplicar skin

1. A biblioteca recebe o widget selecionado como alvo explícito.
2. Usuário escolhe uma skin compatível.
3. Desktop envia `skin_id` e `widget_id`.
4. Backend valida tipo e aplica a skin.
5. Resposta confirma a ação; `config_update` atualiza o palco.

### Salvar skin

1. Inspetor detecta `_skin_html` na instância selecionada.
2. Consulta de status identifica se o HTML já está salvo.
3. Usuário informa o nome quando necessário.
4. `POST /api/skins` salva ou devolve duplicata estruturada.
5. Inspetor mostra o nome persistido e a biblioteca é invalidada para novo carregamento.

## Testes e verificação

### Frontend

- helpers: reconciliação da seleção, compatibilidade de skin e tamanhos permitidos;
- navegação: a Sidebar abre uma única página Widgets e os três modos funcionam por mouse e teclado;
- palco: seleção correta e recuperação quando a instância desaparece;
- inspetor: redimensionar, salvar, restaurar e remover tratam sucesso e erro reais;
- catálogo: adicionar, duplicata, remoção e bloqueio durante geração;
- skins: lista, vazio, erro, dados preservados, filtro compatível e aplicação no `widget_id` selecionado;
- diálogo: foco, `Escape`, trap e devolução de foco;
- CSS: foco visível e reduced motion presentes.

### Backend

- endpoint de resize rejeita widget/tamanho inválido;
- resize usa a operação canônica e retorna o layout compacto;
- testes existentes continuam cobrindo skin em `button_grid`, rejeição em tipos não suportados e persistência da biblioteca.

### Verificação final

- Vitest direcionado durante a implementação e suíte desktop completa ao final;
- `npx tsc --noEmit` no desktop;
- `npm run lint` e `npm run build`;
- pytest direcionado para layout/API/stores quando o endpoint for adicionado;
- `git diff --check` e auditoria do diff;
- validação visual nos temas escuro, claro e mono, em viewport largo e estreito;
- confirmação explícita de qualquer aspecto que não puder ser validado no navegador.

## Fora de escopo

- editar código HTML da skin manualmente;
- gerar skins sem passar pelo fluxo atual do Assistente;
- drag-and-drop/reordenação do grid;
- criar novos tipos de widget ou ampliar os tipos compatíveis com skin;
- mudar o sandbox, os contratos de `postMessage` ou as fronteiras de segurança;
- busca, tags, favoritos ou marketplace de skins.
