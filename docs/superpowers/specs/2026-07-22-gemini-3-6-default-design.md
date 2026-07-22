# Gemini 3.6 Flash como modelo padrão

## Objetivo

Disponibilizar o modelo estável `gemini-3.6-flash` no seletor do Nexus e usá-lo como padrão para novas execuções do backend.

## Alterações

- Adicionar `gemini-3.6-flash` ao início de `GEMINI_MODELS`, com o rótulo `3.6 Flash`.
- Alterar `_DEFAULT_MODEL` de `gemini-3.5-flash` para `gemini-3.6-flash`.
- Manter `_FALLBACK_MODEL` como `gemini-3.5-flash`, preservando uma rota de recuperação independente.
- Preservar todos os modelos já listados.
- Atualizar o comentário que documenta a escolha do modelo padrão.

## Fluxo afetado

`GET /api/model` passará a listar o Gemini 3.6 Flash e retornará esse modelo como atual ao iniciar o processo sem uma seleção posterior. `POST /api/model` continuará usando a validação existente de `GEMINI_MODELS`.

## Verificação

Um teste unitário deve comprovar que:

- `gemini-3.6-flash` está disponível com o rótulo correto;
- o modelo inicial é `gemini-3.6-flash`;
- o fallback permanece `gemini-3.5-flash`;
- os modelos anteriores continuam disponíveis.

Depois, executar o teste direcionado e a suíte relevante do backend.

## Fora de escopo

- Remover modelos antigos.
- Alterar o formato da API ou do seletor do desktop.
- Fazer uma chamada real e faturável ao Gemini.
