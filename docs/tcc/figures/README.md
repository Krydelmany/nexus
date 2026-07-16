# Figuras do TCC

## Arquitetura geral do Nexus

### Arquivos

- `arquitetura-geral-nexus.svg`: arquivo mestre vetorial.
- `arquitetura-geral-nexus.png`: exportação em alta resolução, 3600×2000 pixels.

### Objetivo

A figura apresenta os principais componentes da plataforma Nexus e suas relações. O Nexus Core aparece no centro porque concentra a orquestração do LLM, os plugins, o controle do layout, o Risk Engine e os perfis de usuário.

O diagrama é uma visão de arquitetura. O fluxo detalhado de uma solicitação, o sandbox e a aprovação humana devem ser explicados em figuras específicas.

### Capítulo sugerido

Capítulo `Arquitetura do Nexus`, seção `Visão geral do sistema`.

### Legenda recomendada

> **Figura X — Arquitetura geral do Nexus e comunicação entre seus principais componentes.**
>
> Fonte: elaboração própria.

### Inserção no Word

Para preservar a legibilidade dos textos, use preferencialmente uma seção em A4 paisagem:

1. Crie uma nova seção no Word.
2. Em **Layout → Orientação**, selecione **Paisagem**.
3. Use margens de 2,5 cm.
4. Acesse **Inserir → Imagens → Este Dispositivo**.
5. Selecione `arquitetura-geral-nexus.svg`.
6. Mantenha a proporção original e ajuste a largura para aproximadamente 24 a 24,5 cm.
7. Use a legenda do Word fora da imagem.
8. Exporte o documento para PDF e confira a nitidez em zoom de 200%.

O diagrama também cabe em uma página A4 retrato com largura entre 15,5 e 16 cm, mas os textos secundários ficam menores. Se o regulamento não permitir páginas em paisagem, considere criar futuramente uma variação vertical simplificada.

Se o Word não importar o SVG corretamente, use `arquitetura-geral-nexus.png`.

### Significado visual

- azul-marinho: Nexus Core;
- azul-claro: aplicação Desktop;
- verde-azulado: aplicação Device no Raspberry Pi;
- âmbar: serviço externo Google Gemini;
- cinza: persistência e observabilidade;
- contorno tracejado: limite da plataforma Nexus.

As cores não são o único indicador: cada componente possui título, descrição e tecnologia.

### Relações

- usuário → Desktop: pedido e aprovação;
- Desktop ↔ Nexus Core: REST, SSE e Socket.IO;
- Nexus Core ↔ Device: configuração e interação;
- Nexus Core ↔ Google Gemini: Gemini API e Function Calling;
- Nexus Core ↔ persistência: estado;
- Nexus Core → observabilidade: telemetria.

### Geração

O PNG foi renderizado diretamente do SVG com fundo branco. O SVG não depende de fontes, scripts, imagens ou recursos externos.

Os rótulos das relações foram posicionados em áreas livres e não possuem fundo opaco, preservando a leitura das setas e do limite tracejado da plataforma.
