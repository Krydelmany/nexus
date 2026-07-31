# Nexus — Recuperação de código no NotebookLM

**Status:** aprovado pelo usuário em 2026-07-31 após testes manuais controlados

## Problema observado

Os cinco dossiês integrais de código são arquivos Markdown. Cada arquivo do
repositório aparece dentro de uma cerca Markdown adaptativa. O visualizador do
NotebookLM encontra símbolos como `ConfigUpdatePayload`, mas o chat afirma que o
conteúdo entre as cercas não consta na fonte.

O experimento controlado separou o formato do conteúdo:

- uma sentença em prosa foi recuperada e citada;
- a mesma fonte não entregou ao chat o registro colocado dentro de uma cerca de
  código;
- linhas equivalentes representadas como texto simples foram recuperadas e
  citadas.

Portanto, o upload está íntegro, mas o formato dos dossiês não é confiável para a
recuperação semântica do produto.

## Evidência externa

A documentação do Google aceita fontes `.txt` e `.md`, recomenda selecionar as
fontes relevantes e mantém o limite de 50 fontes na conta gratuita. Relatos de
usuários descrevem truncamento de blocos de código e recomendam TXT ou DOCX. Um
caso de uso publicado em 2026 empacota código com Repomix em `--style plain` e o
divide por camadas lógicas antes de enviá-lo ao NotebookLM.

Referências:

- <https://support.google.com/notebooklm/answer/16215270>
- <https://www.reddit.com/r/notebooklm/comments/1srjs0u/notebooklm_as_codebase_documenter/>
- <https://developer.diverse-inc.com/entry/2026/06/08/090034>
- <https://repomix.com/guide/output>

Os relatos comunitários orientam a hipótese, mas os experimentos feitos no
notebook do Nexus são a evidência decisiva para esta correção.

## Desenho aprovado

Os 20 documentos explicativos e de navegação continuam em Markdown. Os cinco
dossiês integrais passam de `.md` para `.txt`, preservando os mesmos domínios:

1. backend core;
2. LLM, prompts e plugins;
3. device;
4. desktop e contratos;
5. testes e avaliação.

Cada arquivo será representado assim, sem cerca Markdown:

```text
================================================================================
ARQUIVO: packages/shared-types/src/index.ts
SHA-256: <hash>
BYTES: <quantidade>
LINGUAGEM: typescript
SUBSISTEMA: frontend/desktop-and-contracts
SNAPSHOT: worktree atual
INICIO DO CONTEUDO
L000001 | export interface ConfigUpdatePayload {
L000002 |     version: string
L000003 |     layout: DeviceLayout
L000004 | }
FIM DO CONTEUDO
FIM DO ARQUIVO: packages/shared-types/src/index.ts
================================================================================
```

Os marcadores ficam em português sem acentos nos identificadores estruturais e
incluem o caminho completo antes e depois do conteúdo. Cada linha original recebe
somente o prefixo determinístico `Lnnnnnn | `; o texto depois do separador permanece
inalterado. Isso melhora a busca por caminho/símbolo, impede que crases do próprio
código iniciem uma cerca Markdown e permite citar uma linha sem ambiguidade.

Não será adicionada dependência Repomix: o gerador atual já possui inventário,
allowlist, denylist, hashes, divisão e publicação atômica. Apenas o formato de
serialização muda para o equivalente plain-text.

## Contratos do gerador

- `source_names` aceita somente `.md` ou `.txt`.
- capítulos permanecem obrigatoriamente `.md`.
- dossiês permanecem obrigatoriamente `.txt`.
- partes geradas mantêm a extensão lógica original.
- nenhum dossiê `.txt` pode conter cercas Markdown geradas pelo empacotador.
- cada registro classificado aparece exatamente uma vez, com marcadores de início
  e fim e conteúdo integral numerado.
- se um dossiê exceder o limite, a divisão ocorre somente entre registros de
  arquivos completos; um arquivo individual acima do limite interrompe o build.
- o catálogo físico continua limitado a 45 fontes.
- segurança, UTF-8, hashes, freshness e publicação continuam sendo gates.

## Correção factual associada

O capítulo de contratos deve registrar a divergência observada no snapshot:
`ConfigUpdatePayload` declara `version` e `layout`, enquanto os broadcasts atuais
de `config_update` enviam apenas `layout`. O frontend funciona porque lê
`payload.layout`, mas o contrato declarado e o payload real não coincidem por
completo. Isso é `IMPLEMENTADO`, porém representa uma inconsistência atual; não
será descrito como contrato perfeitamente sincronizado.

## Operação e migração

O build continuará sendo `npm run notebooklm:build`. A nova publicação terá os
mesmos 25 ids lógicos, mas cinco nomes físicos mudarão de `.md` para `.txt`. Como
fontes locais são cópias estáticas, o operador deve remover todas as fontes do
snapshot anterior e subir todo o novo `current/upload`; misturar os formatos
antigo e novo produziria snapshots incompatíveis.

## Verificação

A correção exige:

- teste RED/GREEN do renderizador plain-text;
- teste de configuração mista `.md`/`.txt`;
- teste de partição que preserve `.txt`;
- teste estrutural proibindo cercas nos cinco dossiês;
- suíte completa do gerador;
- build end-to-end do pacote e checks do projeto;
- inspeção dos marcadores, hashes, fonte count e ausência do oráculo privado;
- novo teste manual no NotebookLM perguntando pelos campos de
  `ConfigUpdatePayload` e pelas chaves de `config_update`.

O teste manual do produto continua externo. O gerador poderá provar que o formato
é igual ao experimento que funcionou, mas não poderá declarar a recuperação do
NotebookLM como PASS antes do novo upload e da resposta citada.
