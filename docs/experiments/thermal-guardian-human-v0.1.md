# thermal-guardian-human v0.1 — pacote manual e canal local

**Status:** pacote manual executável em subprocesso contra FakeAdapters

**Issues relacionadas:** #19 Fase A e #24

## Objetivo do checkpoint

Este pacote é o baseline humano prévio à síntese. Ele lê DHT22, decide localmente pelo
limiar derivado do `PluginSpec` e solicita a atuação do LED exclusivamente pelo Capability
Broker. Nenhum módulo do pacote é importado pelo processo principal do Nexus.

O artefato atual é o arquivo único
`reference_packages/thermal_guardian_human/thermal_guardian/backend.py`. O grant recebe o
SHA-256 dos bytes exatos desse arquivo; o runner relê, confere e copia esses mesmos bytes
para um diretório temporário antes do spawn. A estrutura instalável e o hash do pacote
completo serão formalizados pelo lifecycle da #25.

## Fronteira do subprocesso

O host inicia um processo novo para cada ciclo e envia um frame `cycle.start` com apenas:

- identidade e hashes necessários ao protocolo do broker;
- limiar e comparação provenientes da `RuntimePolicyV01` ativa.

Não atravessam a fronteira: binding concreto, GPIO, adapter, token, credencial, Socket.IO,
contexto do Core ou variáveis de ambiente como `GEMINI_API_KEY`.

O filho envia requests `CapabilityRequestV01` por JSON Lines. O host encaminha os bytes ao
mesmo `CapabilityBroker` usado pelos testes unitários e devolve `CapabilityResponseV01`.
Ao final, o bootstrap emite um único `cycle.result`; o host valida o estado com
`ThermalGuardianState` e reconcilia contagem, negativas, leitura e estado do atuador com
as respostas tipadas que ele próprio observou. O pacote não consegue mascarar uma negativa
do broker como sucesso nem declarar um estado físico diferente da confirmação recebida.

Limites host-owned cobrem tamanho por frame, saída total, quantidade de frames, tamanho do
artefato, deadline e memória. Timeout mata o processo. Crash, overflow, protocolo inválido
ou integridade divergente acionam o safe state diretamente no adapter do host; falhas de
integridade/protocolo sinalizam quarentena imediatamente e crashes recorrentes seguem o
limiar do broker.

Como cada ciclo usa um processo novo, o próximo número de sequência também vem do broker.
Ciclos que compartilham o mesmo broker são serializados no host; reiniciar o filho não
reinicia a proteção contra replay.

## Comportamento do baseline

1. solicita `sensor:dht22.read`;
2. se a resposta for negada, retorna estado `blocked` após o safe state do broker;
3. compara temperatura com o limiar recebido da política ativa;
4. solicita `actuator:led.set` com o resultado da decisão;
5. só relata sucesso quando o broker devolve confirmação tipada do atuador.

Uma leitura fria produz `led_off`; uma leitura no limiar ou acima produz `led_on`. Resposta
stale, inválida, ausente, timeout ou falha de confirmação nunca é apresentada como sucesso.

## Limite de segurança

O subprocesso, o diretório temporário, o ambiente mínimo e os `rlimits` são defesa em
profundidade, não uma fronteira forte de privilégio. O filho ainda roda como o mesmo usuário
do Core. A #30 adicionou uma política AST restrita e builtins mínimos, com imports e
reflexão bloqueados, sem transformar Python em isolamento forte de SO. O experimento
prova mediação dos efeitos que passam pelo broker; não prova confinamento universal de
código hostil. Uma fronteira de SO mais forte permanece trabalho futuro.

## Como executar

```bash
cd services/nexus-core
./.venv/bin/python scripts/run_thermal_guardian_fake.py \
  --temperature 31 \
  --humidity 55
```

A saída mostra o estado retornado pelo pacote, as chamadas observadas nos FakeAdapters e
as decisões do broker. Esse comando não chama Gemini, rede ou GPIO.

Verificação determinística:

```bash
./.venv/bin/python -m pytest \
  tests/test_package_runtime.py \
  tests/test_capability_broker.py -q
```

O teste cobre caminho quente/frio, provider indisponível, confirmação ausente, segredo no
ambiente do host, crash, timeout, tampering, excesso de saída e quarentena idempotente.

## Próximos gates

- #30 reutiliza `SubprocessPackageRunner` e o protocolo para [fault injection e evidência](assurance-runner-v0.1.md);
- #25 substitui o grant efêmero pelo lifecycle persistente e pacote instalável;
- #26 projeta `ThermalGuardianState` na UI 800×480;
- #19 Fase B troca somente os providers fake pelos adapters físicos e mede no Raspberry Pi.
