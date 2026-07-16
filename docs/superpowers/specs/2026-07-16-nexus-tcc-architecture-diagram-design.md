# Diagrama de Arquitetura Geral do Nexus para o TCC

**Data:** 2026-07-16

**Status:** aprovado para implementação, com refinamento visual validado

## Objetivo

Criar a primeira figura arquitetural do TCC: uma visão geral, acadêmica e autoexplicativa dos principais componentes do Nexus e das relações entre eles.

A figura deve permitir que orientadores e leitores entendam, em poucos segundos:

1. quais elementos fazem parte da plataforma;
2. por que o Nexus Core ocupa o centro da arquitetura;
3. como usuário, Desktop, LLM e Raspberry Pi se relacionam;
4. onde ficam persistência e observabilidade;
5. quais tecnologias sustentam cada componente, sem transformar a figura em documentação de implementação.

O fluxo detalhado de uma solicitação será apresentado posteriormente em uma segunda figura. Esta figura não deve tentar explicar a ordem completa de execução.

## Público e contexto de uso

O público principal é formado por:

- orientadora e outros professores;
- banca avaliadora;
- leitores do capítulo de arquitetura;
- pessoas técnicas que ainda não conhecem o projeto.

A figura será inserida no Word e posteriormente exportada no PDF final do TCC. Ela também poderá ser reutilizada nos slides da defesa.

## Nível de abstração

O nível aprovado é **conceitual com tecnologias**.

A figura mostra responsabilidades e tecnologias principais, mas não inclui:

- nomes de arquivos ou funções;
- portas de desenvolvimento;
- endpoints;
- nomes de eventos Socket.IO;
- lista completa de plugins;
- estruturas internas de código;
- detalhes do sandbox;
- sequência completa do pipeline de chat.

Esses assuntos pertencem a figuras específicas ou ao texto do capítulo.

## Composição aprovada

A composição escolhida é **Orquestrador central**.

### Organização espacial

- **Usuário:** fora do limite da plataforma, à esquerda.
- **Aplicação Desktop:** dentro da plataforma, à esquerda.
- **Nexus Core:** dentro da plataforma e no centro, como elemento dominante.
- **Aplicação Device:** dentro da plataforma, à direita.
- **Google Gemini:** acima do Nexus Core e fora do limite da plataforma, identificado como serviço externo.
- **Persistência:** abaixo do Nexus Core e dentro da plataforma.
- **Observabilidade:** abaixo do Nexus Core e dentro da plataforma.

Um contorno tracejado, identificado como `Plataforma Nexus`, delimita os componentes controlados pelo sistema. Usuário e Gemini ficam fora desse contorno.

## Conteúdo dos componentes

### Usuário

Título:

`Usuário`

Descrição:

`Objetivo e decisão`

### Aplicação Desktop

Título:

`Aplicação Desktop`

Descrição:

`Conversa com o sistema, apresenta mudanças e recebe aprovações.`

Tecnologia:

`React 19 + TypeScript`

### Nexus Core

Título:

`Nexus Core`

Descrição principal:

`Orquestra a interface reconfigurável.`

Responsabilidades:

- interpreta a intenção com o LLM;
- aciona plugins e comandos validados;
- controla layout, risco e perfis.

Tecnologia:

`Python + FastAPI + Socket.IO`

### Aplicação Device

Título:

`Aplicação Device`

Descrição:

`Exibe widgets e recebe interações na tela física.`

Tecnologia:

`Raspberry Pi + React 19`

### Google Gemini

Título:

`Google Gemini`

Descrição:

`Interpretação de linguagem natural e Function Calling.`

Identificação:

`Serviço externo`

### Persistência

Título:

`Persistência`

Descrição:

`Layouts, perfis e skins`

Tecnologia:

`JSON local`

### Observabilidade

Título:

`Observabilidade`

Descrição:

`Eventos, traces e métricas`

Tecnologia:

`JSON Lines`

## Relações

| Origem | Destino | Direção | Rótulo |
|---|---|---|---|
| Usuário | Aplicação Desktop | usuário → Desktop | `Pedido e aprovação` |
| Aplicação Desktop | Nexus Core | bidirecional | `REST, SSE e Socket.IO` |
| Nexus Core | Aplicação Device | bidirecional | `Configuração e interação` |
| Nexus Core | Google Gemini | bidirecional | `Gemini API e Function Calling` |
| Nexus Core | Persistência | bidirecional | `Estado` |
| Nexus Core | Observabilidade | Core → observabilidade | `Telemetria` |

As linhas devem ser ortogonais ou retas, sem cruzamentos. Os rótulos não podem ficar sobre caixas ou setas.

## Direção visual

O acabamento será acadêmico, limpo e adequado à impressão:

- fundo branco;
- formato horizontal;
- tipografia Arial;
- linhas com espessura uniforme;
- cantos levemente arredondados;
- sem sombras, gradientes, ícones decorativos ou efeitos tridimensionais;
- espaços amplos entre os componentes;
- uma função visual por caixa;
- tecnologias exibidas em rótulos discretos;
- contraste suficiente para impressão e projeção;
- diferenças entre componentes perceptíveis também em escala de cinza.

### Cores

- Nexus Core: azul-marinho suave;
- Desktop: azul-claro;
- Device: verde-azulado claro;
- Gemini: âmbar claro;
- Persistência e observabilidade: cinza;
- Usuário: branco com contorno neutro;
- conexões e textos: azul-acinzentado escuro.

O Nexus Core recebe maior contraste e área, mas não deve parecer um banner ou painel visualmente pesado.

## Refinamento visual aprovado

A composição `Orquestrador central`, o conteúdo dos componentes e a paleta permanecem inalterados. A revisão final trata somente de microdetalhes:

- remover fundos brancos dos rótulos das relações;
- posicionar cada rótulo em uma área livre, próximo à respectiva seta;
- manter todo o contorno tracejado da plataforma visível;
- colocar `Plataforma Nexus` acima do contorno, sem encobrir os traços;
- ampliar e regularizar os vãos entre Usuário, Desktop, Nexus Core e Device;
- alinhar setas e conectores ao centro vertical dos componentes;
- aproximar `Gemini API e Function Calling` da conexão vertical;
- centralizar `Orquestra a interface reconfigurável.` dentro do Nexus Core, em 18 px;
- usar títulos em peso 700, subtítulos e rótulos em 600 e descrições em 400;
- elevar como um único bloco os três marcadores e as três responsabilidades do Nexus Core, preservando o alinhamento ponto–frase;
- manter as tecnologias em rótulos discretos dentro dos componentes;
- manter Arial com fallbacks `Helvetica, sans-serif`.

Os três pares ponto–frase do Nexus Core devem permanecer na mesma linha visual. Nenhum marcador pode ser deslocado independentemente de sua frase.

Para evitar que os marcadores pareçam encostados ou soltos junto à borda esquerda do Nexus Core, somente esses três pares devem ser deslocados 14 px para a direita: marcadores de `x=731` para `x=745` e frases de `x=754` para `x=768`. As coordenadas verticais e todos os demais componentes do diagrama permanecem inalterados.

## Formato e entregáveis

### Arquivo mestre

`SVG`

O SVG será criado com:

- `viewBox` proporcional e responsivo;
- formas, linhas e textos vetoriais;
- fonte Arial com fallbacks compatíveis;
- nenhum recurso externo;
- nenhuma imagem raster embutida;
- texto selecionável quando o software de destino preservar essa capacidade.

### Arquivo de compatibilidade

`PNG`

O PNG será renderizado a partir do SVG em alta resolução, com largura mínima de 3200 pixels e fundo branco.

### PowerPoint

Não será o formato mestre desta primeira versão. Poderá ser criado futuramente se houver necessidade de edição manual por caixas e setas durante a preparação dos slides.

## Inserção no Word

O SVG deve ser inserido diretamente como imagem vetorial, ocupando a largura útil da página.

O título não ficará dentro da figura. A numeração e a legenda serão controladas pelo Word.

Legenda sugerida:

> **Figura X — Arquitetura geral do Nexus e comunicação entre seus principais componentes.**
>
> Fonte: elaboração própria.

Se a instituição exigir legenda em uma única linha:

> **Figura X — Arquitetura geral do Nexus e comunicação entre seus principais componentes. Fonte: elaboração própria.**

## Arquivos planejados

Os entregáveis ficarão em:

```text
docs/tcc/figures/
├── arquitetura-geral-nexus.svg
├── arquitetura-geral-nexus.png
└── README.md
```

O `README.md` registrará:

- objetivo da figura;
- legenda recomendada;
- capítulo sugerido;
- significado das cores e relações;
- instruções curtas para inserção no Word;
- origem do PNG a partir do SVG.

## Verificação

### Estrutural

- SVG parseável como XML.
- `viewBox` presente.
- Todos os componentes e relações definidos nesta especificação presentes.
- Ausência de recursos externos e imagens raster.
- PNG gerado a partir do SVG.

### Visual

- Nenhum texto cortado ou sobreposto.
- Nenhuma conexão cruza outra conexão.
- Rótulos não encostam nas caixas.
- Leitura confortável na largura de uma página do Word.
- Nexus Core identificado como centro sem comprimir os demais elementos.
- Usuário e Gemini claramente externos à plataforma.
- Persistência e observabilidade claramente internas.

### Compatibilidade

- Abrir o SVG em navegador.
- Inserir o SVG no Word ou, se a automação do Word não estiver disponível, abrir no LibreOffice Writer ou PowerPoint para verificar a importação.
- Conferir o PNG em resolução integral.
- Renderizar uma versão de teste em escala de cinza para verificar a distinção dos blocos.

## Critérios de aceitação

O diagrama estará pronto quando:

1. comunicar a arquitetura geral sem depender do texto do capítulo;
2. destacar o papel central do Nexus Core;
3. diferenciar claramente plataforma, usuário e serviço externo;
4. permanecer legível quando inserido na largura útil do Word;
5. evitar detalhes técnicos próprios de diagramas específicos;
6. passar pelas verificações estrutural, visual e de compatibilidade;
7. ser entregue em SVG e PNG;
8. usar linguagem acadêmica clara e consistente com a tese do Nexus.

## Decisões adiadas

- criação de uma versão PowerPoint editável;
- variação vertical para página em retrato;
- versão simplificada para slides;
- segunda figura com o fluxo completo de uma solicitação;
- figuras específicas para segurança, sandbox e aprovação humana.
