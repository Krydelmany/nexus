# Procedimento — candidato LLM congelado (preparação da #27)

Documento de **preparação** da #27: fixa procedimento, orçamento de reparo, proveniência e
regra de congelamento **antes** de qualquer síntese. Não implementa o pipeline nem produz
candidato: a síntese e o congelamento só acontecem depois que o pacote humano e o fluxo
físico estiverem validados (#25 → #19-B), conforme o escopo ativo.

> **Frase que este documento não pode contradizer:** a IA entrega um candidato ao **mesmo
> gate humano**; ela não aprova a própria evidência, não escolhe/remove testes obrigatórios
> e não recebe caminho de instalação privilegiado.

## 1. Papel e recorte

- Objetivo: produzir **um** candidato `thermal-guardian` para a comparação pareada B1×B2.
- Reuso: depois de instalada, a mesma versão executa e é reinstanciada **sem nova chamada de LLM**.
- Fora do recorte: catálogo universal, múltiplos plugins/LLMs, geração de driver, download de
  dependência arbitrária, criação automática de capability/grant.

## 2. Regras invioláveis

1. A IA **não** aprova a própria evidência; a aprovação é humana e explícita (gate #25).
2. A IA **não** escolhe nem remove os cenários obrigatórios do host.
3. Testes ocultos de avaliação **nunca** entram no contexto do gerador.
4. O LLM **não** é o único oráculo de correção — a suíte do host decide.
5. Capability nova exige adaptador Tier 2 curado **fora** do código gerado.
6. Falha preserva a versão ativa; nunca deixa artefato parcialmente instalado.
7. **Reparo que muda o pacote invalida toda evidência anterior** e exige recomputar hashes e
   repetir a suíte.
8. Nenhuma chamada de LLM durante trials, recuperação ou reuso do estudo #28.

## 3. Procedimento (ordem fixa)

1. **Classificar** o pedido: widget/layout existente · HTML efêmero · **plugin novo** · ambíguo ·
   impossível · perigoso. Reusar widget manualmente **sem** LLM.
2. **Coletar requisito** sem inventar fonte/binding/permissão; perguntar quando faltar dado.
3. Gerar **`PluginSpec`** (v0.2) **antes** da implementação; validar contrato e reduzir
   capabilities ao mínimo necessário.
4. Gerar backend, UI declarativa, fixtures e documentação, no mesmo formato do pacote humano.
5. Rodar lint, validação estática e sandbox (subprocesso isolado, sem rede/filesystem).
6. Executar os **cenários obrigatórios** do host via `assurance` (inclui fault injection).
7. Fornecer **diagnóstico estruturado** (fatos, nunca instrução para burlar política) ao gerador.
8. Permitir **no máximo 2 reparos**; cada reparo recomputa hashes e repete a suíte completa.
9. Mostrar a **revisão** de #26 (spec, capabilities, bindings, política, evidência).
10. Instalar **somente** pelo gate da #25, após aprovação humana.

## 4. Orçamento de reparo

- Limite rígido: **2 reparos** por candidato; sem loop recursivo.
- Todo reparo invalida `EvidenceManifest` anterior (`plugin_spec`/backend/UI/fixtures) e reinicia
  a contagem de evidência; o candidato só é elegível com evidência **do pacote final**.
- Se o orçamento se esgotar: registrar o candidato como reprovado e **não** congelar.

## 5. Proveniência (registrar por geração)

| Campo | Descrição |
|---|---|
| `model` / `provider` | identificador e versão do modelo usado |
| `prompt_sha256` / `PROMPT_VERSION` | hash do prompt e versão vigente |
| `params` | temperatura, top_p, seed, limites de tokens |
| `response_sha256` / `raw_response` | resposta bruta versionada (fora do runtime) |
| `created_at` | data/hora UTC |
| `tokens_in` / `tokens_out` / `cost` | custo da síntese |
| `repairs[]` | motivo e diff-resumo de cada reparo |
| `human_interventions[]` | quando e por quê uma pessoa interveio |

Chaves de telemetria (taxonomia #32): separar `classification`, `creation`, `repair`,
`review`, `reuse` e `runtime`.

## 6. Congelamento

- Após revisão e aprovação, **congelar um único candidato por hash** (artefato + `PluginSpec`
  + suíte + evidência).
- O mesmo conjunto de bytes é reusado em **todas** as condições do #28; nenhuma nova síntese
  entre trials nem durante recuperação.
- Alteração de comportamento ⇒ nova versão, nova evidência; nunca editar o congelado.

## 7. Pipeline × estado atual (lacunas)

| Etapa | Existe hoje | Lacuna |
|---|---|---|
| Classificar rota `plugin_new` | Roteamento de chat/tools (`tool_selection.py`, `chat_service.py`) | **Não existe** classificação para "plugin novo" nem a rota |
| `PluginSpec` + validação | `plugin_contracts/` (v0.2, canonical, B1 fixtures, B2 derivação) | Gerador de spec a partir de linguagem natural |
| Gerar backend/UI/fixtures | `reference_packages/thermal_guardian_human` (manual) | **Não existe** gerador de pacote |
| Lint/estático/sandbox | Sandbox de widgets e subprocesso de pacote (`package_runtime/`) | Encadear a suíte do host no artefato gerado |
| Cenários + fault injection + evidência | `assurance/` (`runner.py`, `evidence.py`, manifesto) | Ligar ao candidato gerado e ao diagnóstico |
| Reparos ≤2 com invalidação | Não existe (há `tool_coverage_repair` só para tools de chat) | Loop de reparo de **pacote** com recomputação de hashes |
| Revisão | `PluginsPanel` + projeção de review (PR #47) | Nada (UI pronta) |
| Instalação | Gate #25 (`package_lifecycle/gate.py`) + execução C4 | Nada (fluxo pronto) |
| Métricas | Telemetria (#32) + `analyze_metrics.py` | Campos específicos de síntese/reparo |

## 8. Critérios de saída (quando a implementação acontecer)

- [ ] Rota coberta por pedidos positivos, vagos, impossíveis e perigosos.
- [ ] Capability inexistente → pergunta, alternativa segura ou recusa (nunca inventa).
- [ ] `PluginSpec` inválido bloqueia geração/instalação.
- [ ] Capabilities solicitadas são mínimas.
- [ ] Pacote valida no mesmo formato do fixture manual.
- [ ] Diagnóstico de falha contém fatos, não instrução para burlar política.
- [ ] Máximo de 2 reparos, sem loop recursivo; hashes/manifesto correspondem à última saída.
- [ ] Reprovação não afeta a versão ativa.
- [ ] DHT22 + LED sintetizado **sem** driver nem GPIO direto.
- [ ] Reuso do plugin instalado não chama a IA.
- [ ] Métricas registram rota, modelo, prompt, tokens, custo, latência, tentativas, cenários,
      violações e decisão humana.

## 9. Bloqueio e próximo passo

- **Bloqueado por**: pacote humano e fluxo físico validados (#25 → #19-B). Hoje o Pi está
  disponível, mas **sem DHT22/LED**; ver `thermal-guardian-pi-runbook.md`.
- **Próximo passo de código** (quando destravado): implementar a classificação da rota e o
  gerador de `PluginSpec`, com fakes, antes de qualquer síntese real.
- Orçamento, modelo/versão e parâmetros só são fixados imediatamente antes da síntese e
  registrados no cabeçalho deste documento por emenda.
