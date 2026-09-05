# Capability Broker v0.1 — fundação de runtime da issue #24

**Status:** fluxo local executável com pacote humano em subprocesso e fake adapters;
integração ao lifecycle e hardware ainda pendente

**Issue:** [#24 — Capability Broker e monitor de políticas em runtime](https://github.com/Krydelmany/Nexus/issues/24)

**Contrato de origem:** [`plugin-spec-v0.2.md`](plugin-spec-v0.2.md)

## Escopo desta implementação

O broker implementa a fronteira host-side entre um subprocesso de pacote e os
providers Tier 2. Ele recebe e devolve somente bytes JSON. A instância é ligada a um
`ActiveGrantV01` selecionado pelo host; o pacote nunca recebe adapter, GPIO, token, socket,
filesystem ou outro objeto interno.

Esta fatia inclui:

- protocolo request/response `0.1.0`, modelos Pydantic e JSON Schemas Draft 2020-12;
- tamanho, profundidade, UTF-8, UUID, chave duplicada, número não finito e inteiro seguro;
- grant imutável ligado ao hash do pacote, PluginSpec, ProviderBinding e RuntimePolicy;
- registry Tier 2 local com resolução por binding opaco e versão de API;
- `FakeDht22Adapter` e `FakeLedAdapter` determinísticos;
- validação de capability, operação, argumentos e resposta do provider;
- sequência, replay, budget por ciclo, budget por sessão, rate limit e timeout;
- freshness, unidade, faixa física, sequência do provider e decisão do LED;
- safe state direto no adapter do LED, sem passar pelo código do pacote;
- sinal idempotente de quarentena e telemetria `capability_request_decided`;
- benchmark local reproduzível com fake adapters;
- runner de subprocesso por ciclo, com snapshot do artefato verificado por hash;
- pacote manual `thermal-guardian-human@0.1.0` usando o protocolo do broker;
- ambiente mínimo, limites de processo/saída, deadline com kill e safe state em falha.

Não inclui instalação/ativação de pacotes, persistência de quarentena, UI do pacote,
adapters GPIO físicos ou providers remotos. Esses encaixes pertencem, respectivamente, às
issues #25, #26, #19 Fase B e #31. Portanto, esta fundação não deve ser descrita como
integração física concluída.

## Fluxo e fronteiras

```text
pacote em subprocesso identificado pelo host
  → bytes JSON limitados
  → parser estrito do protocolo
  → identidade/hash/grant + sequence/replay/budget
  → requirement do RuntimePolicy derivado
  → ProviderBinding aprovado
  → registry Tier 2
  → adapter curado com timeout
  → DTO host-owned + política física
  → resposta JSON limitada e telemetria sem argumentos/resultados
```

`cycle_id` não vem do pacote. O runner host fornece-o a `handle_bytes()` para que
o plugin não consiga escapar do budget inventando ciclos. A API do broker também não
depende de Socket.IO, pipe ou outro transporte; a integração futura pode trocar o canal
sem alterar o protocolo lógico.

## Canal do pacote humano

`package_runtime/SubprocessPackageRunner` nunca importa o backend no Core. Ele confere os
bytes do artefato contra o hash do grant, executa um snapshot temporário e troca frames
JSON Lines limitados com um bootstrap stdlib-only. Requests de capability são entregues ao
broker sem expor adapters ou bindings ao filho. O contexto contém somente identidade,
hashes, a próxima sequência host-owned e a decisão derivada necessária ao baseline. O host
reconcilia o resultado final com as respostas de sensor/atuador efetivamente observadas.

Cada ciclo usa um processo novo. Isso favorece término e recuperação determinísticos neste
checkpoint; overhead de spawn deve ser medido separadamente do overhead puro do broker.
Crash, timeout, excesso de saída e protocolo inválido acionam safe state no host. Detalhes,
limites e comando de demonstração estão em
[`thermal-guardian-human-v0.1.md`](thermal-guardian-human-v0.1.md).

## Request e grant ativo

Cada request contém UUIDs canônicos de request, correlação e grant; sequência crescente;
identidades e hashes do pacote/contrato; capability, operação e argumentos JSON. O broker
compara esses campos ao grant host-owned antes de resolver qualquer provider.

O grant valida internamente que:

- `pluginspec_sha256` corresponde ao `PluginSpecV02` materializado;
- `provider_binding_sha256` corresponde ao binding materializado;
- o binding cobre exatamente os requirements do spec;
- `RuntimePolicyV01` é a projeção determinística atual do spec.

O hash do pacote entra no grant a partir do futuro gate de instalação. O broker preserva
e compara esse valor, mas não substitui a verificação dos bytes do pacote feita por #25.

## Enforcement físico

Leituras DHT22 são aceitas somente com schema correto, unidade esperada, valores dentro
da faixa, timestamp monotônico não futuro, TTL válido e sequência crescente. Somente uma
leitura válida e fresca com temperatura acima do limiar autoriza `led.set(on=true)`.
`on=false` permanece disponível como transição segura.

Timeout, resposta malformada, reading inválida/stale, cancelamento ou confirmação ausente
tentam aplicar diretamente o safe state (`LED off`) dentro do prazo do PluginSpec. O ACK
do fake adapter prova somente confirmação do adapter, não observação elétrica independente.

## Violações e quarentena

Capability/operação não concedida, grant/identidade adulterados, replay, quebra da
sequência e incompatibilidade crítica de binding sinalizam quarentena imediatamente.
Outras violações sinalizam ao atingir o limiar host-owned. A transição ocorre uma vez e
gera um `QuarantineSignalV01`; chamadas posteriores falham fechado. O callback é o ponto
de integração para a persistência/lifecycle da #25.

Indisponibilidade operacional comum do provider não causa quarentena automática na
primeira ocorrência, mantendo a distinção prevista para providers locais/remotos.

## Telemetria

`capability_request_decided` registra identidades e hashes confiáveis, request/sequence,
capability/operação, binding opaco, decisão, razão, duração, bytes, safe state, contagem de
violações e sinal de quarentena. Argumentos, leituras, resultados e texto de exceções não
são registrados.

## Verificação

```bash
cd services/nexus-core
./.venv/bin/python scripts/export_capability_broker_schemas.py --check
./.venv/bin/python -m pytest tests/test_capability_broker.py -v
```

Benchmark local de desenvolvimento:

```bash
./.venv/bin/python scripts/benchmark_capability_broker.py \
  --iterations 1000 \
  --warmup 100 \
  --environment-label local-development
```

No Raspberry Pi 4, usar um label explícito e preservar a saída junto aos artefatos da
execução. Resultados do notebook/desktop não podem ser apresentados como overhead do Pi.

Após uma execução instrumentada, as decisões também aparecem no resumo de métricas:

```bash
./.venv/bin/python scripts/analyze_metrics.py \
  --input logs/metrics.v1.jsonl \
  --type capability_request_decided
```

## Próximo gate

O gate local #19-A — pacote humano → protocolo → broker → FakeAdapters — está concluído.
Antes de considerar a extensão integrada ao produto e ao experimento:

1. #30 reutiliza o protocolo no [runner local B1/B2](assurance-runner-v0.1.md), com evidência e oráculos;
2. #25 deve criar/revogar grants e persistir a quarentena;
3. #19-B deve trocar somente os providers por adapters físicos;
4. o benchmark deve ser coletado no Raspberry Pi.

A #26 pode expor o estado tipado na UI como ramo de apresentação, sem bloquear o experimento.
