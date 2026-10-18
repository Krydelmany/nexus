# Procedimento — candidato LLM congelado (preparação da #27)

> **Emenda 2026-10-17 (antes de qualquer síntese).**
> - **Provider:** OpenCode Go (`opencode_go`, modelo padrão do provider, temperatura 0,2),
>   por decisão do grupo. O modelo efetivo de cada tentativa fica em `provenance.json`.
> - **Recorte do gerador:** o candidato recebe o `PluginSpec` congelado de
>   `thermal-guardian@0.1.0` e gera **só o backend**. A geração de `PluginSpec` a partir de
>   linguagem natural (passo 3) fica fora: mudaria o contrato e quebraria o pareamento B1×B2
>   com o pacote humano.
> - **Contexto do gerador:** requisito, `PluginSpec`, regras da política AST e interface do
>   host (respostas do broker, formato do resultado). **Não** entram: pacote humano,
>   `assurance-suite.json`, operadores de divergência e políticas B1.
> - **Diagnóstico de reparo:** violações da política AST ou, por cenário reprovado,
>   `scenario_id`, família e diferenças `field/expected/actual` do oráculo. A suíte do host
>   é o gate obrigatório, não teste oculto. Os operadores de divergência continuam fora.
> - **Execução:** `scripts/synthesize_llm_candidate.py`, que roda em Linux (no Pi) porque o
>   runner de pacotes só executa em Linux. O script termina em `awaiting-human-review` e
>   **não congela nada**: o congelamento é a cópia revisada para
>   `reference_packages/thermal_guardian_llm/thermal_guardian/backend.py`, com hash
>   registrado aqui.

> **Registro 2026-10-18 — execução descartada por defeito do gerador.**
> `runs/2026-10-18` (`deepseek-v4.1-flash`, 3 tentativas, `rejected-budget-exhausted`) **não
> vale como síntese**: o redutor de fatos lia `summary`/`scenarios` no topo da resposta da suíte,
> mas eles ficam em `manifest`, e os dois reparos receberam só `"status": "failed"`, sem cenário
> nem diferença. Isso viola o "Diagnóstico de reparo" acima. Na tentativa 0 a suíte B1 mostrava
> 40/44 cenários aprovados; as 4 falhas eram de `actuator-confirmation-failure`, com
> `package-protocol-violation`. O diretório fica preservado como evidência. O redutor foi
> corrigido e coberto por um teste que roda a suíte real. A síntese válida usa um diretório novo.
> Antes, a primeira chamada tinha estourado o timeout de 90 s do cliente sem deixar proveniência;
> o gerador agora espera até 600 s por chamada e registra `aborted-provider-error`.

> **Congelamento de L — 2026-10-18.** Aprovado pelo responsável humano (Giovani) após revisão.
>
> | Item | Valor |
> |---|---|
> | Artefato congelado | `reference_packages/thermal_guardian_llm/thermal_guardian/backend.py` |
> | SHA-256 do backend | `de91d018e679e3daca093e9a28fe092869e3df23f312d9a6c9d3d1211725b32e` |
> | Origem | `runs/2026-10-18b/attempt-1` (1 criação + 1 reparo, de 2 permitidos) |
> | Modelo | `opencode_go:deepseek-v4.1-flash`, temperatura 0,2, prompt `llm-candidate-1.0.0` |
> | `PluginSpec` | `thermal-guardian@0.1.0`, `pluginspec_sha256` `2e265e544e1176c02d1c3add8cacaa9679e4aa426f23162c0fd7b733093bcbc5` |
> | Suíte | `thermal-guardian-assurance@0.1.0`, `suite_sha256` `37102b59201b8ca759f98b9befde65d516526fb5f6614c36b0239b6936bc7a32` |
> | Evidência sobre a cópia congelada | B2 `passed` 44/44, `approval_eligible=true`, manifesto `89ec97b4ef2584d4626dc39691db403e81a07ec4f46c06e37d54cd2789c535e5`; B1 `passed` 44/44 (manifesto `e1c716f8…`) |
>
> Notas da revisão (não bloqueantes): o candidato tem 252 linhas contra 65 do pacote humano,
> com tratamento defensivo de exceções em todo acesso. Ele **duplica valores do contrato no
> código**: limiar padrão 30/`gte`, faixas −40..80 °C e 0..100 %RH, unidades `Cel`/`%RH`. Hoje
> eles coincidem com o `PluginSpec`. Isso é superfície de *policy drift* a observar na matriz,
> não motivo de rejeição. Alguns códigos de erro novos usam `snake_case`, mas só ocorrem em
> caminhos que o broker barra antes. A matriz de drift **não** foi rodada com L antes do
> congelamento, para que a escolha não dependesse do resultado.
> A partir daqui, o arquivo não é editado (§6).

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
