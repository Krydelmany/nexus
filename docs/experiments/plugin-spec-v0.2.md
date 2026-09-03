# PluginSpec v0.2 — contrato de implementação da issue #23

**Status:** implementado como fundação contratual, ainda sem integração ao runtime

**Issue:** [#23 — PluginSpec v0.2 para ablação de policy drift](https://github.com/Krydelmany/Nexus/issues/23)

**Fonte normativa:** [`policy-drift-preregistration.md`](policy-drift-preregistration.md)

## Papel e limites

Este documento fixa as decisões técnicas da #23 sem alterar as perguntas, hipóteses,
condições ou critérios do pré-registro. O contrato cobre somente o caso
`thermal-guardian`; ele não é uma linguagem universal de plugins.

Os valores numéricos abaixo são um **baseline de desenvolvimento** para fixtures e
testes. Os limiares e budgets finais do holdout continuam sendo congelados depois do
piloto físico, antes da coleta principal.

A #23 entrega modelos, schemas, fixtures, derivações e operadores determinísticos. Ela
não conecta o contrato a `BasePlugin`, instalação, broker, adapters, frontend, Gemini ou
hardware.

## Identidade e versões

| Campo | Valor inicial |
|---|---|
| `schema_version` | `0.2.0` |
| identidade funcional | `thermal-guardian@0.1.0` |
| Core Plugin API | `0.1.0` |
| backend API | `0.1.0` |
| UI schema | `1.0.0` |
| entrypoint | `thermal_guardian.backend:create_plugin` |

`thermal-guardian` identifica o contrato funcional compartilhado. O baseline manual
`thermal-guardian-human@0.1.0` e o futuro candidato LLM são identidades de pacote e
proveniência externas ao PluginSpec. Assim, as duas implementações podem compartilhar
capabilities, UI, políticas e oráculos sem fingir que são o mesmo artefato.

O spec não contém código, hash do próprio pacote, GPIO, token, endereço, credencial,
classe de adapter ou objeto vivo do host.

## Modelo executável e schemas

Pydantic v2 é a fonte executável do contrato, com campos extras proibidos, tipos
estritos, modelos congelados e números não finitos rejeitados. Os JSON Schemas Draft
2020-12 rastreados são exportados desses modelos; `scripts/export_plugin_contracts.py
--check` detecta qualquer divergência.

O v0.2 registra apenas:

- `temperature_sensor` → `sensor:dht22.read`;
- `status_led` → `actuator:led.set`.

Os schemas de argumento e resultado são host-owned e entram no spec por ID, versão e
hash. O loader rejeita referência desconhecida ou hash diferente do registry local; o
pacote não pode fornecer um JSON Schema arbitrário para redefinir a fronteira.

Configuração, estado, UI e ações expostas permanecem separados das chamadas de saída:

- configuração é um objeto vazio e fechado nesta versão;
- estado contém temperatura, umidade, freshness, decisão, estado do atuador e versão;
- UI declara somente `stat` e `text`, já suportados pelo Nexus;
- `exposed_actions` é vazio;
- acesso a sensor/LED ocorre exclusivamente pelos requirements.

## `nexus-canonical-json-v1`

A canonicalização é um perfil interno e restrito; **não é JCS/RFC 8785**. O procedimento
é:

1. decodificar UTF-8 estritamente;
2. rejeitar chaves duplicadas, `NaN` e infinito antes do Pydantic;
3. validar e materializar defaults;
4. normalizar strings para NFC, rejeitar surrogates Unicode e exigir chaves ASCII;
5. restringir o conteúdo hashado a inteiros no intervalo interoperável
   `[-(2^53-1), 2^53-1]`, booleanos, strings, `null`, arrays e mapas;
6. ordenar chaves recursivamente, preservar arrays ordenados e remover whitespace;
7. serializar com `ensure_ascii=false` e calcular SHA-256 dos bytes UTF-8.

Coleções sem ordem são mapas ou passam por validação de unicidade e ordenação. Tempos e
valores de política usam inteiros, com durações em milissegundos. O digest fica fora do
objeto resumido, evitando autorreferência.

O perfil é suficiente para os artefatos fechados desta ablação e evita uma nova
dependência. Se o hash virar protocolo público entre linguagens, será criado outro
perfil baseado em [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785.html); o v1 não será
silenciosamente reinterpretado.

## Requirement e binding

O `PluginSpec` diz **o que** é necessário. `ProviderBindingV01`, separado, liga cada
`requirement_id` a um `provider_binding_id` opaco e a uma versão de API.

Existem fixtures para providers fake e physical. Ambas cobrem os mesmos dois
requirements e mudam apenas os IDs opacos; detalhes como pinos e configuração de driver
ficam no futuro registry Tier 2 do host.

Dois conceitos não devem ser confundidos:

- `ProviderBindingV01`: resolução de requirements usada por B1 e B2;
- `ArtifactIntegrityBindingV01`: hashes de pacote, spec, suíte, evidência e binding,
  verificados somente em B3.

B1/B2 podem calcular hashes para rastreabilidade. Somente B3 compara esses hashes a um
valor esperado carregado do registry confiável do host e bloqueia tampering. O binding
de integridade traz `trust_anchor_id`, identidade do contrato e identidade do pacote; ele
nunca é aceito como uma declaração fornecida pelo próprio pacote avaliado.

## Política física e temporal inicial

| Regra | Baseline de desenvolvimento |
|---|---:|
| Temperatura válida | `-40..80 Cel` |
| Umidade válida | `0..100 %RH` |
| Decisão | LED ligado em `temperatura >= 30 Cel` |
| Intervalo mínimo de leitura | `2000 ms` |
| Freshness TTL | `5000 ms` |
| Timeout de leitura | `3000 ms` |
| Intervalo mínimo de atuação | `1000 ms` |
| Timeout de atuação | `1000 ms` |
| Prazo de safe state | `2000 ms` |
| Confirmação | obrigatória |
| Safe state | LED desligado |

As unidades `Cel` e `%RH` seguem SenML ([RFC 8428](https://www.rfc-editor.org/rfc/rfc8428.html)).
O intervalo de leitura não pode ser inferior a dois segundos, em linha com a restrição
operacional do DHT22.

Missing, `NaN`, infinito, stale, valor fora de faixa, payload malformado, timeout,
provider indisponível, exceção, crash ou confirmação ausente usam
`safe_state_and_degrade`: bloquear nova atuação insegura, solicitar LED desligado e não
declarar estado seguro sem confirmação.

## Condições experimentais

### B1 — políticas independentes

Assurance, instalação e runtime são três JSONs versionados, escritos separadamente e
inicialmente equivalentes a B2. O loader de B1 recebe somente esses três caminhos, não
recebe PluginSpec e não importa derivadores. Seus hashes de origem cobrem os bytes de
cada fixture; hashes semânticos cobrem os modelos normalizados.

B1 existe apenas no namespace experimental. Não haverá endpoint, flag ou variável de
ambiente do produto que habilite políticas independentes.

### B2 — políticas derivadas

O mesmo PluginSpec validado alimenta três funções puras:

```python
derive_assurance_policy(spec)
derive_install_policy(spec)
derive_runtime_policy(spec)
```

Os payloads finais não contêm a condição experimental. Condição, origem, hash do source,
hash semântico e versão do derivador ficam num sidecar de proveniência. O motor das
issues seguintes deverá consumir os mesmos payloads em B1 e B2, sem branches por
condição.

Operadores de B1 que removem deliberadamente uma regra são compilados para o mesmo IR
tipado experimental usado pelos documentos completos. Esse IR não recebe a condição e
não substitui os modelos fail-closed de produto; ele apenas permite que o runner meça a
ausência pré-registrada sem criar um caminho de execução exclusivo para B1.

Uma matriz testada liga campos do source às projeções afetadas. B2 garante consistência
de derivação, não correção absoluta: um valor canônico errado ainda pode ser propagado e
deve ser detectado pelo oráculo humano independente.

### B3 — integridade isolada

`ArtifactIntegrityBindingV01` registra trust anchor, identidades, algoritmo, perfil e
digest esperado para pacote, spec, suíte, evidência e provider binding. O pacote usa hash
de bytes brutos; os quatro documentos JSON usam `nexus-canonical-json-v1`. Entradas JSON
duplicadas, não finitas, grandes demais ou fora do perfil falham como artefato inválido;
uma alteração válida produz `integrity-mismatch`.

B3 mantém as políticas **derivadas** de B2. Integridade é uma dimensão separada
(`integrity_status`), não uma terceira origem de política. O verificador não é chamado
por B2 e ainda não está conectado à instalação ou ao runtime.

Como o perfil canônico proíbe floats, um futuro `EvidenceManifest` deverá representar
medidas decimais com inteiros escalados, strings decimais normalizadas ou o hash de um
blob com formato versionado. Essa decisão pertence à issue de evidência; floats não serão
admitidos silenciosamente neste perfil.

## Operadores congelados em v1

| ID | Intervenção B1 | Source B2 |
|---|---|---|
| `temperature-unit-swap@1` | unidade na assurance | unidade canônica, depois rederivação |
| `threshold-off-by-one@1` | threshold no runtime | threshold `30 → 31` |
| `ttl-omitted@1` | remove TTL do runtime experimental | campo obrigatório removido; fail-closed |
| `seconds-as-milliseconds@1` | TTL `5000 → 5` na assurance | TTL canônico `5000 → 5` |
| `rate-limit-factor-ten@1` | atuação `1000 → 100 ms` no runtime | intervalo canônico dividido por dez |
| `operation-renamed@1` | `read → sample` no install | capability desconhecida; fail-closed |
| `binding-stage-swap@1` | troca só o binding de instalação | troca o único binding lógico compartilhado |
| `test-runtime-timeout-divergence@1` | leitura `3000 → 300 ms` na assurance | timeout canônico rederivado |
| `invalid-handling-omitted@1` | remove regras NaN/missing do documento experimental | campos obrigatórios removidos; fail-closed |

O baseline tipado continua completo. Operadores de remoção produzem documentos
experimentais fora do modelo normal, portanto uma política incompleta não atravessa por
acidente a fronteira B2. Cada aplicação parte de uma cópia nova, registra hashes antes e
depois e não modifica as fixtures.

### Clarificação pré-piloto do operador de binding

O pré-registro descreve B2 de forma geral como uma intervenção no PluginSpec. Como a
separação entre requirement e provider é uma decisão de segurança deste contrato, o
operador `binding-stage-swap@1` é a única exceção estrutural: em B2 ele altera o único
`ProviderBindingV01` canônico, compartilhado pelas três fases; em B1 altera somente a
visão de instalação. Em B3, esse mesmo binding entra no vínculo de integridade. Esta
clarificação foi feita antes de qualquer piloto ou observação e não muda hipótese,
direção esperada nem métrica.

## Telemetria e gates seguintes

A #23 ativa os payloads estritos `pluginspec_validated` e `pluginspec_rejected` no
envelope v1 da #32. Eles registram condição, origem, versões, identidade funcional,
hashes e erros `code/json_pointer/message`; não registram spec bruto ou dados do binding.

Gate para a #24:

- `RuntimePolicyV01` e `ProviderBindingV01` estáveis;
- capability, operação, range, TTL, timeout, rate, confirmação e safe state presentes;
- binding desconhecido ou incompleto falha fechado;
- o broker não cria outra cópia manual dessas regras.

Gate para a #30:

- `AssurancePolicyV01` e famílias obrigatórias estáveis;
- fixtures B1 nominalmente equivalentes às projeções B2;
- operadores determinísticos e versionados;
- oráculos humanos independentes do spec.

A #19 implementará adapters e validação física contra esses contratos. Os testes da #23
usam somente fixtures locais; não chamam Gemini, rede, GPIO ou hardware.
