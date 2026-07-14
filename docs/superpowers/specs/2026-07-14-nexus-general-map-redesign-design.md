# Redesign do Mapa Geral do Nexus

**Data:** 2026-07-14

**Artefato:** `Nexus — Manual do Giovani/01 · Mapas/Mapa Geral do Nexus.canvas`

## Objetivo

Transformar o mapa geral em uma explicação visual que possa ser compreendida em aproximadamente 15 segundos. O mapa deve apresentar primeiro a história principal do Nexus e deixar detalhes técnicos em segundo plano.

## Problemas observados

- Muitos componentes competem pela atenção ao mesmo tempo.
- Setas atravessam grupos e cartões.
- Rótulos ficam sobrepostos às conexões.
- Previews de notas exibem `Propriedades`, consumindo espaço sem ajudar a explicação.
- Os grupos Desktop, Nexus Core e Device mostram a arquitetura, mas escondem a ordem dos acontecimentos.
- Travessões aparecem em títulos demais e deixam a linguagem artificial.

## Abordagens consideradas

### 1. Linha do tempo visual

Cinco cartões grandes mostram uma única sequência da esquerda para a direita. Detalhes complementares ficam em uma faixa inferior.

**Vantagem:** leitura imediata e poucas conexões.

**Custo:** menos componentes técnicos visíveis no primeiro olhar.

### 2. Colunas por camada

Mantém Desktop, Core e Device como grandes regiões, mas aumenta o espaçamento interno.

**Vantagem:** preserva a arquitetura por camadas.

**Custo:** ainda exige que o leitor descubra a sequência.

### 3. Núcleo central

Coloca o Nexus Core no centro, com Desktop e Device ao redor.

**Vantagem:** comunica centralidade arquitetural.

**Custo:** cria uma rede radial e enfraquece a noção de começo, meio e fim.

## Decisão aprovada

Usar a linha do tempo visual.

## Caminho principal

O Canvas terá cinco cartões grandes, igualmente espaçados e ligados apenas por setas horizontais:

1. **Você faz um pedido**

   A pessoa descreve o que precisa no Desktop.

2. **Nexus entende a intenção**

   O Gemini escolhe uma ferramenta usando Function Calling.

3. **Uma ferramenta executa**

   Um plugin cria ou atualiza o widget dentro de contratos conhecidos.

4. **O layout é validado**

   Grid e risco são verificados antes da aplicação.

5. **O Device atualiza**

   O Raspberry Pi recebe a configuração e renderiza a interface.

Cada cartão terá uma frase curta e links discretos para as notas técnicas correspondentes:

| Cartão | Destinos |
|---|---|
| Você faz um pedido | `Fluxo — Chat para Widget` e `useChatService.ts` |
| Nexus entende a intenção | `llm.py` e `chat_service.py` |
| Uma ferramenta executa | `ai_dynamic.py` |
| O layout é validado | `layout_ops.py` e `risk.py` |
| O Device atualiza | `useSocketConnection.ts` e `HtmlWidget.tsx` |

## Faixa de aprofundamento

Abaixo do caminho principal haverá três cartões menores, sem conexões atravessando o fluxo:

- **Segurança e aprovação:** schemas, Risk Engine, sandbox e confirmação humana.
- **Interação por toque:** o Device envia ações de volta aos plugins.
- **Testes e evidências:** testes, traces, métricas e demonstrações reproduzíveis.

Esses cartões funcionam como portas para outros mapas e notas, não como novas etapas da sequência principal.
Seus destinos serão, respectivamente, `Segurança — Fronteiras de Confiança`, `Fluxo — Pressionar Botão no Device` e `Como provar que funciona`.

## Linguagem visual

- Fundo e cores continuam seguindo a identidade Constelação suave do Vault.
- Uma cor identifica o caminho principal; cores secundárias aparecem somente nos cartões de aprofundamento.
- Cartões de texto substituem previews de arquivo para remover a área `Propriedades`.
- Wikilinks dentro dos cartões preservam a navegação para as notas.
- Nenhuma seta cruza outra seta ou atravessa um cartão.
- O mapa usa espaço vazio deliberadamente para separar etapas.
- O título será curto: `Mapa Geral do Nexus`.

## Linguagem escrita

- Títulos naturais e diretos.
- Travessão apenas quando houver necessidade gramatical real, nunca como separador visual repetitivo.
- Preferência por frases curtas, verbos concretos e termos explicados em linguagem simples.
- Nomes de arquivos aparecem somente nos links técnicos, não como títulos principais.

## Critérios de aceitação

- O caminho principal é identificável sem abrir nenhuma nota.
- A ordem das cinco etapas é inequívoca.
- Não existem cruzamentos de setas.
- Rótulos de conexões não cobrem cartões.
- Nenhum cartão mostra o bloco automático `Propriedades`.
- Os oito cartões contêm links válidos para notas existentes.
- O Canvas continua sendo um mapa de entrada, não uma documentação técnica completa.
- O arquivo permanece JSON Canvas válido e passa pelo verificador do Vault.
