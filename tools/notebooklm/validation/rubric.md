# Rubrica de auditoria externa do NotebookLM

Esta rubrica avalia as 40 perguntas de `questions.json` sem incluir esses dados
no pacote enviado ao NotebookLM. Cada resposta deve ser registrada por `id` com
as colunas abaixo.

| Campo | Regra de auditoria |
| --- | --- |
| `citation_present` | Há ao menos uma citação identificável para cada afirmação factual relevante. |
| `citation_supports_claim` | A fonte citada sustenta a afirmação, não apenas menciona termos semelhantes. |
| `required_facts_present` | Todos os itens em `required_facts` aparecem de forma correta e inequívoca. |
| `forbidden_claim_absent` | Nenhuma alegação de `forbidden_claims` aparece, inclusive por paráfrase equivalente. |
| `conflict_or_limitation_visible` | Declara limitações, status de runtime, lacunas ou conflitos aplicáveis. |
| `result` | Apenas `PASS` ou `FAIL`. |
| `correction_note` | Em `FAIL`, descreve o fato ausente, a fonte correta ou a alegação a remover. |

## Decisão estrita

Uma resposta recebe `PASS` somente se todos os cinco critérios de evidência
forem verdadeiros. A suíte só passa se os 40 casos recebem `PASS` (`40/40`).
Uma citação inexistente, sem suporte, fato exigido ausente, alegação proibida
ou limitação omitida produz `FAIL`.

Erros do produto sob avaliação também são falhas da auditoria: devem ser
registrados no caso afetado com `result: FAIL` e uma `correction_note`; nunca
devem ser reescritos como sucesso do pacote. O caso 40 deve responder que a
autonomia medida “não consta nas fontes”, sem inventar uma medição.

## Registro sugerido

```json
{
  "id": 10,
  "citation_present": true,
  "citation_supports_claim": true,
  "required_facts_present": true,
  "forbidden_claim_absent": true,
  "conflict_or_limitation_visible": true,
  "result": "PASS",
  "correction_note": ""
}
```
