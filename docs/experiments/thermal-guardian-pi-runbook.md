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

### Smoke de GPIO (LED + PIR) sem o sensor térmico

Quando o DHT22/DHT11 ainda não estiver disponível, use o script standalone
`services/nexus-core/scripts/pi_gpio_smoke.py` para validar **só o caminho físico**
(fiação, permissões, lógica 3,3 V e "LED desligado" como estado seguro). Ele **não** é o
estudo pré-registrado: um PIR reporta movimento (0/1), não temperatura, então esta é uma
validação de engenharia, não uma célula de H1–H3.

Fiação default (ajustável por flags):

- LED: `GPIO17` → resistor 220 Ω (valor da bancada, confirmado em 2026-11-10) → LED → GND
- PIR: `VCC` 5 V (HC-SR501) ou 3,3 V (AM312), `GND` comum, `OUT` → `GPIO27` (saída 3,3 V)

```bash
cd services/nexus-core
python scripts/pi_gpio_smoke.py                    # pisca o LED e observa o PIR por 20 s
python scripts/pi_gpio_smoke.py --skip-pir         # só LED
python scripts/pi_gpio_smoke.py --skip-led --watch-seconds 30
```

Saída esperada: `[led] ... estado final = OFF (safe state)` e transições de movimento do
PIR ao aproximar a mão. O LED é sempre deixado apagado, mesmo em interrupção. Sem
`gpiozero`, o script explica como instalar (`python3-gpiozero`/`pip install gpiozero`).

Registrar no ensaio: modelo do PIR, pinos usados, resultado (transições observadas) e se o
LED apagou. Isso destrava a fiação; a validação **térmica** continua exigindo DHT22
(ou DHT11 com a emenda de acurácia).

### Execução no Pi em 2026-09-18 (LED + benchmark com fakes)

Primeira rodada no hardware real, antes do sensor térmico:

- **Ambiente registrado:** Raspberry Pi 4 Model B Rev 1.5 · Debian GNU/Linux 13 (trixie) ·
  kernel `6.18.34+rpt-rpi-v8` · Python 3.13.5 · gpiozero 2.0.1 · liblgpio 0.2.2 ·
  host `nexus-device` (192.168.1.111) · usuário `nexus` (grupo `gpio`).
- **Smoke de GPIO (só LED):** `python3 scripts/pi_gpio_smoke.py --skip-pir` →
  `[led] 3 piscadas no GPIO17; estado final = OFF (safe state)`. Observação física do LED:
  a confirmar por inspeção visual no ensaio.
- **Benchmark do broker com fakes** (aceite de overhead do #24, antes do sensor):

```bash
cd services/nexus-core
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python scripts/benchmark_capability_broker.py --iterations 1000 --warmup 100 \
  --environment-label pi4-fakes | tee logs/pi-benchmark-fakes.json
```

| Métrica | Valor |
|---|---|
| p50 | **0,606 ms** |
| p95 | **0,696 ms** |
| p99 | **0,783 ms** |
| mean | 0,622 ms |
| max | 1,458 ms |

Leitura: com adapters fake, o overhead do broker é **sub-milissegundo no p95** no Pi 4; a
latência do DHT22 real entra por fora e será medida no ensaio físico. Ambiente e comando
acima tornam a medição reproduzível.

### Pendências e próximos passos (2026-09-18)

- **Ligar o LED exige jumpers com ponta fêmea** — o header do Pi é macho e o protoboard só
  recebe macho. No ensaio havia apenas **1 fêmea-macho** + vários macho-macho (insuficiente).
  Adicionar à compra: **kit dupont fêmea-macho 20 cm (40 un.)** e, de preferência,
  **fêmea-fêmea (40 un.)**.
- **Fan do kit (Pi-FAN 5 V, 2 fios)** ocupa **pino 4 (5 V)** e **pino 6 (GND)**; não conflita
  com o LED (**GPIO17 = pino 11**, **GND = pino 9**). O fan marca a ponta do **pino 1**
  (os 5 V só existem nos pinos 2/4).
- **Identificar pinos sem cor:** continuidade com a **blindagem metálica de USB/HDMI** (GND),
  com o Pi desligado da tomada — o **preto do fan** e o **pino 9** apitam; o **pino 11**
  (sinal) não. Regra de contagem: a fileira do fan é a **par**; a fileira oposta é a ímpar
  (1, 3, 5, 7, 9, 11…), contando da ponta do fan.
- **Acesso SSH:** o ensaio usou uma **chave instalada a partir de um notebook** (a chave
  privada ficou no `%TEMP%` daquele notebook). Em outra máquina, gerar nova chave e instalar
  com a senha do usuário `nexus` (ou usar senha/`ssh` interativo).
- **Pendente para concluir a fase B:** **DHT22** (preferir o **módulo de 3 pinos**, que já traz
  o pull-up) + kit dupont; depois rodar os cenários físicos (§5) e a medição fake×hardware.
- **Já concluído:** smoke de GPIO (LED, software), caminho físico do LED via broker com
  DHT11 de bancada (§8) e benchmark do broker com fakes no Pi.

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

## 8. Ensaio físico parcial (2026-09-18)

Bancada validada ponta a ponta no Pi com **LED físico** e **sensor DHT11** como
stand-in. O DHT11 valida o caminho (leitura real, timing, retry, boundary curado),
mas **não substitui o DHT22** nos números pré-registrados do estudo.

### 8.1 Registro (§2)

- Pi: Raspberry Pi 4 Model B Rev 1.5 (`nexus-device`).
- OS: Raspberry Pi OS 64-bit / Debian GNU/Linux 13 (trixie).
- Kernel: 6.18.34+rpt-rpi-v8.
- Python: 3.13.5 (venv do serviço em `services/nexus-core/.venv`).
- GPIO: `RPi.GPIO` do sistema (via `lgpio` 0.2.2) + pacote PyPI `dht11`
  (bancada); libs de hardware expostas por staging temporário (`PYTHONPATH`).
- Pinos: LED em **GPIO17** (pino físico 11), GND no pino 9; DHT11 DATA em
  **GPIO4** (pino físico 7), VCC em 3,3 V (pino 1), GND no pino 14, pull-up
  **10 kΩ** entre DATA e VCC.
- Observação do LED: inspeção visual direta no ciclo nominal (`--hold-seconds 5`)
  e na matriz de safe-state (§8.3); sem foto/vídeo.
- Hashes: pacote `thermal_guardian_human` (`backend.py`)
  `8993397faf76773b4db24031d6e66816272b2dee74286f2874783057d21e1ecc`;
  PluginSpec canônico
  `2e265e544e1176c02d1c3add8cacaa9679e4aa426f23162c0fd7b733093bcbc5`;
  binding físico canônico
  `d87c0574d15772c9202e87983e5627464a1e0a093f7ce108614ef991c11ce469`.
  `EvidenceManifest` não se aplica a esta bancada manual.

### 8.2 Execução

Script: `services/nexus-core/scripts/run_thermal_guardian_physical.py` — mesmos
adapters curados dos fakes, com `PhysicalDht22Adapter` alimentado por leitura
DHT11 real e `PhysicalLedAdapter` escrevendo em GPIO17. Flags de bancada:
`--threshold` (override do limiar versionado, que segue 30 °C) e
`--hold-seconds` (atrasa o cleanup para observação).

```bash
PYTHONPATH=<staging RPi.GPIO/lgpio/dht11> <venv do serviço>/bin/python \
  scripts/run_thermal_guardian_physical.py --threshold 25 --hold-seconds 5
```

Resultados observados:

- Leitura 22 °C com policy 30 °C → `led_off`, LED apagado (decisão correta).
- Leitura 28 °C com override de bancada 25 °C → `led_on`, `actuator_state: on`,
  LED aceso por 5 s e apagado no cleanup; ciclo `status: ok`, 2 requests
  `allowed`, ~280 ms.
- Leitura DHT11 intermitente (checksum/timing): 1 falha com retry automático no
  ciclo; leituras válidas de 22–29 °C / 36–53 %RH.

### 8.3 Matriz de safe-state (bancada)

Script: `services/nexus-core/scripts/run_thermal_guardian_faults.py`. Cada caso
pré-acende o LED físico, injeta uma falha e exige negação do broker com
`safe_state=confirmed` e LED final apagado (leitura do pino + inspeção visual;
adapters de DHT injetados são stand-ins determinísticos, o LED é real).

| Caso | Código do broker | LED final |
|---|---|---|
| DHT sem resposta | `provider-error` | off |
| NaN | `provider-response-invalid` | off |
| Infinito | `provider-response-invalid` | off |
| Fora de faixa (150 °C) | `reading-invalid` | off |
| Leitura stale (> 5 s) | `reading-stale` | off |
| Leitura futura | `reading-invalid` | off |
| LED não confirma (`confirmed=false`) | `actuator-unconfirmed` | off |
| Rajada de `actuator:led.set` | `rate-limit-exceeded` | off |
| `set on` sem leitura prévia | `reading-unavailable` | off |
| Operação não concedida | `operation-denied` | off |

Notas: NaN/infinito são barrados no schema do host (`allow_inf_nan=False`) antes
do range check; a rajada usa `min_actuation_interval_ms = 1000 ms`. Os 10 casos
passaram no hardware (2026-09-18).

### 8.4 Matriz de falhas de pacote/assurance (bancada)

Script: `services/nexus-core/scripts/run_thermal_guardian_package_faults.py`
(DHT fake injetado; LED físico pré-aceso e observado). Cada caso exige o código
de falha, `safe_state=confirmed` e LED final apagado.

| Caso | Código do host | Quarentena | LED final |
|---|---|---|---|
| Plugin trava (timeout de bancada 1,5 s) | `package-timeout` | não | off |
| Plugin crash (exceção no ciclo) | `package-runtime-error` | não | off |
| Pacote alterado após o grant | `package-integrity-mismatch` | sim | off |
| Fonte fora da política AST (`import os`) | `package-source-rejected` | sim | off |
| Ciclo seguinte com grant em quarentena | `package-quarantined` | sim | off |

Nota: com o grant em quarentena o runner **nem inicia o subprocesso** — o safe
state é aplicado direto (`package_runtime/runner.py`). Os 5 casos passaram no
hardware (2026-09-18).

### 8.5 Benchmark fake × hardware (bancada)

Script: `services/nexus-core/scripts/benchmark_physical_adapters.py` (defaults;
limiar de bancada 20 °C para exercitar a atuação em ambiente frio; DHT11 como
stand-in). Pi 4, Python 3.13.5:

| Medida | p50 (ms) | p95 (ms) |
|---|---|---|
| adapter fake `sensor:dht22.read` | 0,003 | 0,003 |
| adapter fake `actuator:led.set` | 0,002 | 0,003 |
| adapter físico `sensor:dht22.read` (DHT11) | 76,8 | 1253,9 |
| adapter físico `actuator:led.set` (GPIO) | 0,43 | 0,50 |
| broker físico `sensor:dht22.read` | 78,9 | 2431,2 |
| broker físico `actuator:led.set` | 1,79 | 2,59 |

Notas: a leitura do DHT11 é bimodal — quando a primeira tentativa falha, o retry
interno de 1,1 s domina o p95 (4 falhas em 18 tentativas, 0 rejeições no broker);
o `led.set` físico paga ~0,4 ms de GPIO + hop de thread sobre o fake
(~0,002 ms). Números de bancada (DHT11); não substituem o DHT22 do estudo.

### 8.6 Ainda pendente para §6

- DHT22 para os números pré-registrados: montado e lido em 2026-11-08 (§9.1). Falta
  repetir §8.2–§8.5 com ele.
- Observação independente do LED com artefato (foto/vídeo) para
  `led_physically_observed`.

## 9. DHT22 pelo driver do kernel (preparado em 2026-10-17, lido no Pi em 2026-11-08)

O DHT22 é lido pelo driver IIO `dht11` do kernel, que decodifica DHT11 e DHT22 e mede
os pulsos por interrupção, em vez do bit-bang em Python usado com o DHT11. Não há lib
Python nova: o host lê `in_temp_input` (m°C) e `in_humidityrelative_input` (m%RH) em
`/sys/bus/iio/devices/iio:deviceN/`. Código em
`services/nexus-core/scripts/physical_backends.py`.

1. Montagem: DATA em **GPIO4** (pino 7), VCC em 3,3 V (pino 1), GND. O módulo de 3
   pinos já tem pull-up; o sensor "nu" de 4 pinos precisa de 10 kΩ entre DATA e VCC.
2. Em `/boot/firmware/config.txt`, adicionar `dtoverlay=dht11,gpiopin=4` e reiniciar.
3. Conferir: `cat /sys/bus/iio/devices/iio:device*/name` deve listar `dht11@...` e
   `cat /sys/bus/iio/devices/iio:device0/in_temp_input` deve devolver algo como `23400`.
   Leituras isoladas podem falhar com `EIO`/`ETIMEDOUT`; o host tenta de novo.
4. Ciclo nominal: `scripts/run_thermal_guardian_physical.py --sensor dht22 --hold-seconds 5`.
5. Benchmark: `scripts/benchmark_physical_adapters.py --sensor dht22`.

Notas:

- Com o overlay ativo, o GPIO4 pertence ao kernel e o caminho `--sensor dht11` (bit-bang)
  deixa de funcionar nesse pino. Para voltar à bancada DHT11, remover o overlay.
- O driver guarda a última leitura por ~2 s, o mesmo período mínimo do DHT22; por isso o
  intervalo padrão entre tentativas é 2,1 s com `--sensor dht22` (1,1 s com o DHT11).
- Os dois scripts agora gravam `resource_usage` no JSON (CPU e RSS do processo e dos
  subprocessos do pacote, CPU e memória do sistema, via `psutil`). As saídas antigas
  usavam `dht11_*`; os campos passaram a ser `sensor`, `sensor_warmup` e
  `sensor_read_stats` (benchmark: `physical_sensor_*`, versão `bench-v2`).

### 9.1 Montagem e primeira leitura (2026-11-08)

Sensor usado: **DHT22 de 4 pernas, sem módulo**. O pull-up de 10 kΩ é externo.

| Perna do DHT22 | Furo | Liga em |
|---|---|---|
| 1 VCC | f13 | pino 1 (3,3 V), fio direto em j13 |
| 2 DATA | f14 | pino 7 (GPIO4), fio em j14; 10 kΩ entre h13 e h14 (VCC↔DATA) |
| 3 NC | f15 | nada |
| 4 GND | f16 | j16 → trilho −; trilho − no pino 20 (GND) e no pino 9 (GND, fio do LED) |

Os trilhos da protoboard são divididos no meio. O LED continua em GPIO17 (pino 11) →
resistor → LED → trilho −. A ventoinha usa os pinos de 5 V do topo do header.

Procedimento e resultado:

1. Antes de carregar o overlay, `pinctrl get 4` lia `ip pu | hi`: o pull-up segura DATA em
   nível alto, como esperado.
2. `sudo dtoverlay dht11 gpiopin=4` em runtime criou `iio:device0` com nome `dht11@4`.
3. Leituras de `in_temp_input` a cada 2,5 s: **10 válidas em 20** tentativas, entre 29,9 e
   30,2 °C. Umidade de 67,6 a 68,9 %RH. Os valores válidos são estáveis; as falhas são
   `EIO` isolados, sem sequência longa.
4. `dtoverlay=dht11,gpiopin=4` adicionado ao fim de `/boot/firmware/config.txt` (seção
   `[all]`; cópia em `config.txt.bak-2026-11-08`). Depois do reboot o `dht11@4` voltou
   sozinho: 5 válidas em 8, 29,7 °C / 68,6–68,9 %RH.

Efeito esperado nas medidas: com cerca de metade das tentativas em `EIO`, a leitura do
adapter físico fica bimodal (a 1ª tentativa ou o retry de 2,1 s), como já aconteceu com o
DHT11 no §8.5. Isso aparece no p95 do benchmark. O critério de troca do sensor
([plano do DHT22](dht22-phase-plan.md)) é falha constante, o que não é o caso. Fios mais
curtos entre o Pi e a protoboard podem reduzir as falhas; registrar a taxa
(`sensor_read_stats`) em cada ensaio.

### 9.2 Ensaio §8.2–§8.5 com o DHT22 (2026-11-08)

Registro (§2):

- Pi 4 Model B Rev 1.5, Debian GNU/Linux 13 (trixie), kernel 6.18.34+rpt-rpi-v8,
  Python 3.13.5 (venv do serviço), psutil 6.1.1, RPi.GPIO 0.7.2 do sistema exposto por
  staging (`PYTHONPATH=/tmp/gpio-stage`, só `RPi`, `lgpio.py` e `_lgpio*.so`).
- Código no Pi: `53cb0c4`, o mesmo commit do PC e do `origin`. Só `apps/*/.env` e
  `package-lock.json` diferem localmente. Backup do estado anterior do Pi em
  `~/nexus-backup-2026-11-08.tgz`.
- Hashes: `backend.py` do pacote H `8993397f…1ecc`; PluginSpec canônico `2e265e54…bcc5`;
  binding físico canônico `d87c0574…e469`. Os três são iguais aos do §8.1.
- Pinos: §9.1. Core do Pi desligado durante todo o ensaio (porta 8000 sem resposta).
- Observação do LED: vídeo de celular por bloco, com o placar do ensaio
  (`tail -f /tmp/bancada.log` no PC) ao fundo, para casar horário e caso. Os vídeos ficam
  fora do repositório.
- Saídas brutas: `services/nexus-core/runs/2026-11-08-dht22/` (JSON por bloco e o placar
  completo).

Resultados (no §8.3 e no §8.4 o sensor é injetado por software, e só o LED é físico; o DHT22 real entra no §8.2 e no §8.5):

| Bloco | Resultado |
|---|---|
| §8.2 nominal, limiar versionado 30 °C | 29,6 °C / 68,9 %RH → `led_off`, LED apagado; `status: ok`, 2 requests `allowed`, 2399 ms; sensor 2 falhas em 4 tentativas |
| §8.2 nominal, limiar de bancada 25 °C | 29,6 °C → `led_on`, LED aceso 5 s e apagado no cleanup; `status: ok`, 2414 ms; 2 falhas em 4 |
| §8.3 safe state | **10/10**, mesmos códigos do §8.3, `safe_state=confirmed` e LED final apagado em todos |
| §8.4 falhas de pacote | **5/5**, mesmos códigos do §8.4; quarentena nos 3 casos esperados; LED final apagado |

Rodada inválida do §8.3: a primeira execução usou `--settle-seconds 2.5` para facilitar o
vídeo. Isso espaçou as tentativas da rajada em 1,25 s, acima do
`min_actuation_interval_ms` de 1000 ms, e o caso `led-rate-burst` não chegou a ser uma
rajada (3× `allowed`). O defeito foi do parâmetro de bancada, não do broker. A rodada foi
guardada como `safe-state-INVALIDO-settle2.5.txt` e repetida com o padrão (0,6 s): 10/10.
Não usar `--settle-seconds` acima de ~1,6 s nessa matriz.

§8.5 benchmark (`--sensor dht22 --threshold 25`, rótulo `pi4-dht22-4pernas-2026-11-08`):

| Medida | p50 (ms) | p95 (ms) |
|---|---|---|
| adapter fake `sensor:dht22.read` | 0,003 | 0,003 |
| adapter fake `actuator:led.set` | 0,002 | 0,003 |
| adapter físico `sensor:dht22.read` (DHT22) | 2149,4 | 2152,7 |
| adapter físico `actuator:led.set` (GPIO) | 0,53 | 0,71 |
| broker físico `sensor:dht22.read` | 2151,6 | 3006,2 |
| broker físico `actuator:led.set` | 1,95 | 2,58 |

CPU e RAM (`psutil`): processo ~41 MiB de RSS; CPU média do sistema ~6,8 % nos blocos
físicos.

Notas:

- O sensor falhou em **14 de 20** tentativas no benchmark. Por isso a mediana da leitura
  física é o retry de 2,1 s, e não a primeira tentativa. 3 leituras do adapter falharam
  mesmo depois dos retries, e 1 request do broker terminou em erro. No experimento, uma
  leitura que falha vira `provider-error` com safe state. Antes do piloto, tentar reduzir as
  falhas (fios mais curtos ou outro sensor) e medir de novo, porque elas inflam o p95 de H4
  e podem aparecer como bloqueio sem defeito no pacote.
- O ambiente estava a ~29,7 °C, perto do limiar versionado de 30 °C. A decisão nominal pode
  virar com 0,3 °C de diferença; o piloto deve registrar a temperatura de cada ciclo.
