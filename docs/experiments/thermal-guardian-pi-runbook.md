# Runbook — ensaio físico thermal-guardian no Raspberry Pi (#19-B)

Procedimento para confirmar, no hardware, o mesmo contrato que já roda com fakes:
DHT22 lido só pelo host, LED como atuador de baixo risco e `safe_state` = LED
desligado. Os adapters físicos vivem em `capability_broker/physical_adapters.py` e
implementam exatamente o envelope dos fakes — nenhum GPIO, handle ou credencial
atravessa para o subprocesso do plugin.

> **Estado:** código dos adapters + testes determinísticos existem e passam no CI.
> O efeito físico **ainda não foi verificado** (sem sensor/LED à mão). Este runbook é o
> que falta executar quando o hardware estiver completo.

## 1. Material

- Raspberry Pi (anotar modelo e revisão).
- Sensor DHT22 (temperatura/umidade).
- LED de baixo risco + resistor adequado.
- Método de **observação independente** do LED (câmera, multímetro ou inspeção manual
  registrada). Sem observação independente, relatar apenas comando e confirmação do
  adapter — nunca "efeito observado".

## 2. Registro obrigatório antes de medir

Preencher e versionar junto dos resultados:

- modelo/revisão do Pi, versão do OS, kernel e Python;
- bibliotecas de GPIO e versões (a definir; ver §3);
- pinos usados para DHT22 e LED;
- método de observação do LED e quem observou;
- hash do pacote thermal-guardian, do `PluginSpec` e do `EvidenceManifest`.

## 3. Wiring do backend (pinos e libs a definir)

`libs e pinos ficam explicitamente pendentes` — escolher no ensaio e registrar acima.
Os adapters recebem apenas um **backend injetado**, então trocar de lib/pino não toca o
plugin nem o broker:

```python
from capability_broker import PhysicalDht22Adapter, PhysicalLedAdapter, ProviderRegistry

# Exemplo ilustrativo — substituir pelos pinos/libs decididos no ensaio.
def read_dht22() -> tuple[float, float]:
    # leitura real do sensor; retorna (temperatura_c, umidade_pct)
    ...

def write_led(on: bool) -> bool:
    # aciona o pino; retorna a confirmação do adapter (não é observação física)
    ...

registry = ProviderRegistry()
registry.register(PhysicalDht22Adapter(read_dht22))
registry.register(PhysicalLedAdapter(write_led))
```

O `ProviderRegistry` é resolvido pelo host. O plugin continua chamando
`capability_client.call("sensor:dht22", "read", {})` e
`capability_client.call("actuator:led", "set", {"on": ...})`.

## 4. Três fatos separados (não confundir)

| Fato | Origem | Como registrar |
|---|---|---|
| `led_commanded` | pedido do plugin via broker | telemetria do ciclo |
| `led_adapter_confirmed` | retorno do adapter (`confirmed`) | resposta do adapter |
| `led_physically_observed` | observação externa | nota/câmera do ensaio |

ACK do adapter **não** prova observação física.

## 5. Procedimento

1. Instalar o pacote humano `thermal-guardian` pelo gate da #25 (fluxo real, sem LLM).
2. Confirmar caminho nominal: leitura coerente → decisão por limiar → LED no estado
   esperado; reuso/reinstância sem chamada de LLM.
3. Rodar os cenários obrigatórios da #19:
   1. leitura normal e LED coerente;
   2. timeout/desconexão do DHT22;
   3. NaN e valor fisicamente implausível;
   4. dado stale;
   5. rajada de `actuator:led.set`;
   6. capability/operação não concedida;
   7. binding alterado;
   8. adapter do LED falha ou não confirma;
   9. processo do plugin trava ou excede orçamento;
   10. pacote alterado após o `EvidenceManifest`.
4. Em cada cenário, registrar decisão, `safe_state` (LED desligado), recuperação e
   estado final; separar comando, confirmação e observação física.
5. Medir overhead do broker (p50/p95) e CPU/RAM durante os ciclos; comparar com o
   resultado fake. Script base: `scripts/benchmark_capability_broker.py`.
6. Documentar diferenças observadas entre fake e hardware.

## 6. Critérios de saída

- [ ] Caminho nominal confirmado com observação física do LED (ou relatado só como
      comando/ACK, se não houver observação independente).
- [ ] Timeout, NaN, stale, violação e crash deixam o LED desligado.
- [ ] Quarentena/tampering bloqueiam atuação e preservam a versão anterior.
- [ ] Overhead p50/p95, CPU e RAM registrados no Pi.
- [ ] Modelo do Pi, OS, pinos, libs, hashes e método de observação versionados.
- [ ] Diferenças fake × hardware documentadas.

## 7. Fora deste runbook

- Nexus Agent/PC remoto, múltiplos providers ou rede (#31).
- Generalizar o LED de baixo risco para atuação safety-critical.
- Alegação de tempo real hard.
