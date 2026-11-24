# Checklist de Bancada no Raspberry Pi 4 (Pré-banca)

Roteiro enxuto para executar no Raspberry Pi 4 usando a branch `fix/pre-banca-local`,
sem alterar nenhum artefato congelado do holdout de 2026-11-09.

> **Regra de execução dos comandos:** todos os blocos abaixo assumem que o terminal está
> na **raiz do repositório** (`~/nexus` ou pasta equivalente). Nenhum bloco depende de um
> `cd` executado no bloco anterior.
>
> **Escopo honesto da autenticação e da latência:**
> - **Latência medida aqui:** cobre **`Core → Device`** (do broadcast `config_update` no Core
>   até a confirmação pós-paint `layout_render_ack` no Device, **sem inferência de LLM**).
> - **Operador no Desktop:** `VITE_NEXUS_TOKEN` é configurado em tempo de build/ambiente do
>   Desktop e identifica a **instalação/estação configurada**, não um login interativo por sessão.

---

## 1. Receber a branch no Pi e conferir artefatos congelados

> **Pré-requisito:** a branch `fix/pre-banca-local` é local até o usuário aprovar explicitamente
> o `git push` (ou enviar um `git bundle`/patch). Só execute os comandos abaixo **após** o
> usuário confirmar que a branch foi publicada no remoto ou transferida ao Pi.

No Raspberry Pi (`ssh nexus@<ip-do-pi>`), a partir da **raiz do repositório**:

```bash
# Se enviada ao remoto após aprovação do usuário:
git fetch origin
git checkout -B fix/pre-banca-local origin/fix/pre-banca-local

# (Alternativa sem push: após copiar fix-pre-banca.bundle ao Pi)
# git fetch ~/fix-pre-banca.bundle fix/pre-banca-local:fix/pre-banca-local
# git checkout fix/pre-banca-local
```

Conferir que **nada congelado foi alterado** (da raiz do repositório):

```bash
sha256sum services/nexus-core/reference_packages/thermal_guardian_llm/thermal_guardian/backend.py
# Esperado: de91d018e679e3daca093e9a28fe092869e3df23f312d9a6c9d3d1211725b32e

sha256sum services/nexus-core/contracts/thermal_guardian/0.1.0/holdout-suite.json
# Esperado: cf2e6600db8f90b90714e411d5557a16e63e5fd2799dd92fb89f4c28c25cf040

git status --short \
  services/nexus-core/runs/2026-11-09-holdout/ \
  services/nexus-core/contracts/thermal_guardian/0.1.0/holdout-suite.json \
  services/nexus-core/contracts/thermal_guardian/0.1.0/plugin-spec.json \
  services/nexus-core/scripts/physical_backends.py
# Esperado: saída vazia
```

Reconstruir tipos compartilhados e o app Device (da raiz do repositório):

```bash
npm run build --workspace=shared-types
npm run build --workspace=device
```

---

## 2. Medir latência **`Core → Device`** (Pi + smartphone, sem LLM)

> **Avisos antes de rodar a sonda:**
> - **Backup automático e proteção contra sobrescrita:** o script salva o layout original em disco
>   antes do aquecimento (por padrão em `<output>.layout-backup.json`, ex.:
>   `services/nexus-core/runs/2026-11-e2e/e2e-wifi.layout-backup.json`, ou em `--backup-layout`),
>   imprime o caminho em `stderr` e no JSON final, **recusa sobrescrever** um arquivo de backup já
>   existente e **recusa iniciar** se o painel já estiver em modo sonda (`__e2e_probe_text__`).
> - **Timers e widgets ativos:** enquanto a sonda substitui temporariamente o painel pelo widget
>   de teste, **timers ativos (timer/pomodoro/cronômetro) param** até o layout original ser
>   restaurado ao final. Não rode com um timer importante em andamento.

1. Subir o Core e o Device no Pi (`nexus-tcc` ou `npm run start:pair`).
2. Conectar **exatamente 1 Device** (`http://<ip-do-pi>:5173` no smartphone; fechar qualquer
   outra aba de Device aberta, pois o script exige exatamente 1 Device conectado).
3. Confirmar na barra superior que o status é **Conectado** e rodar **25 iterações** (Wi-Fi),
   a partir da **raiz do repositório**:

```bash
mkdir -p services/nexus-core/runs/2026-11-e2e

services/nexus-core/.venv/bin/python services/nexus-core/scripts/measure_e2e_latency.py \
  --base-url http://127.0.0.1:8000 \
  --runs 25 \
  --warmup 3 \
  --label pi4-smartphone-wifi \
  --output services/nexus-core/runs/2026-11-e2e/e2e-wifi.json
```

> - Se `NEXUS_OPERATOR_TOKENS` ou `NEXUS_API_TOKEN` estiver ativo no `.env`, passar `--token "<token>"`.
> - O script aplica uma sonda visual limpa com `skip_history=True` (não polui o undo) e valida
>   explicitamente a restauração do layout original ao terminar.
> - Se também houver teste em cabo/USB, repetir trocando `--label pi4-cabo` e
>   `--output services/nexus-core/runs/2026-11-e2e/e2e-cabo.json` (cada `--output` usa um arquivo
>   de backup distinto; se quiser repetir o mesmo `--output` depois de conferir o painel, informe
>   outro `--backup-layout` ou mova o backup anterior).

**Restauração manual em caso de queda ou `Ctrl+C` no meio da medição** (da raiz do repositório):

```bash
services/nexus-core/.venv/bin/python services/nexus-core/scripts/measure_e2e_latency.py \
  --base-url http://127.0.0.1:8000 \
  --restore-backup services/nexus-core/runs/2026-11-e2e/e2e-wifi.layout-backup.json
```

*(Se a autenticação estiver ativa, acrescente `--token "<token>"`.)*

---

## 3. Checagem controlada de bancada do DHT22 (uma variável por vez)

> **Regras:**
> - **Não alterar** `retries=3`, `interval=2,1 s` nem `read_timeout_ms=3000` em `plugin-spec.json`.
> - **Segurança elétrica:** antes de tocar em qualquer fio ou resistor na protoboard, execute
>   **`sudo poweroff`**, aguarde os LEDs de atividade apagarem e **tire o Raspberry Pi da tomada**.
> - **Log do kernel (`dmesg`):** salve o `dmesg` de cada condição em arquivo próprio **antes**
>   de executar `sudo poweroff`, pois o buffer de `dmesg` é apagado ao reiniciar.

### 3.1 Preparação de ambiente (parar Core e conferir `/tmp/gpio-stage`, da raiz do repositório)

1. Parar o Nexus Core para liberar o GPIO17:

```bash
nexus-tcc parar
curl -s http://127.0.0.1:8000/health || echo "Core parado OK"
```

2. Conferir o driver IIO do DHT22:

```bash
cat /sys/bus/iio/devices/iio:device*/name
# Esperado: dht11@...
```

3. Como `/tmp` é apagado quando o Pi reinicia/desliga, verificar e recriar `/tmp/gpio-stage` se necessário:

```bash
if [ ! -d /tmp/gpio-stage/RPi ]; then
  mkdir -p /tmp/gpio-stage
  cp -r /usr/lib/python3/dist-packages/RPi /tmp/gpio-stage/
  cp /usr/lib/python3/dist-packages/lgpio.py /tmp/gpio-stage/
  cp /usr/lib/python3/dist-packages/_lgpio*.so /tmp/gpio-stage/
fi
PYTHONPATH=/tmp/gpio-stage services/nexus-core/.venv/bin/python -c "import RPi.GPIO, lgpio; print('gpio-stage OK')"
```

### 3.2 Protocolo controlado (3 condições, 1 variável física por vez, 3 repetições cada)

Todos os blocos abaixo rodam diretamente a partir da **raiz do repositório**:

1. **Condição A — Baseline atual** (montagem atual: fios atuais + pull-up `10 kΩ`):
   ```bash
   mkdir -p services/nexus-core/runs/2026-11-dht22-check
   for r in 1 2 3; do
     PYTHONPATH=/tmp/gpio-stage services/nexus-core/.venv/bin/python \
       services/nexus-core/scripts/benchmark_physical_adapters.py \
       --sensor dht22 --threshold 25 --environment-label "pi4-dht22-baseline-r${r}" \
       > "services/nexus-core/runs/2026-11-dht22-check/A-baseline-r${r}.json" \
       2> "services/nexus-core/runs/2026-11-dht22-check/A-baseline-r${r}.err"
   done
   dmesg | grep -i dht | tail -n 30 > services/nexus-core/runs/2026-11-dht22-check/A-baseline-dmesg.txt
   ```

2. **Condição B — Somente fios mais curtos** (manter pull-up `10 kΩ`):
   - Depois de salvar `A-baseline-dmesg.txt`, executar `sudo poweroff` e **tirar o Pi da tomada**.
   - Trocar apenas os jumpers do DHT22 (GPIO4 / pino 7, VCC 3,3 V, GND) por fios mais curtos.
   - Religar o Pi, entrar na **raiz do repositório**, refazer o passo **3.1** (parar Core se iniciou + recriar `/tmp/gpio-stage`) e rodar:
   ```bash
   mkdir -p services/nexus-core/runs/2026-11-dht22-check
   for r in 1 2 3; do
     PYTHONPATH=/tmp/gpio-stage services/nexus-core/.venv/bin/python \
       services/nexus-core/scripts/benchmark_physical_adapters.py \
       --sensor dht22 --threshold 25 --environment-label "pi4-dht22-fios-curtos-r${r}" \
       > "services/nexus-core/runs/2026-11-dht22-check/B-fios-curtos-r${r}.json" \
       2> "services/nexus-core/runs/2026-11-dht22-check/B-fios-curtos-r${r}.err"
   done
   dmesg | grep -i dht | tail -n 30 > services/nexus-core/runs/2026-11-dht22-check/B-fios-curtos-dmesg.txt
   ```

3. **Condição C — Somente troca do pull-up para `4,7 kΩ`** (ou dois de `10 kΩ` em paralelo = `5 kΩ`, mantendo os mesmos fios da Condição B):
   - Depois de salvar `B-fios-curtos-dmesg.txt`, executar `sudo poweroff` e **tirar o Pi da tomada**.
   - Trocar apenas o resistor pull-up entre VCC (3,3 V) e DATA.
   - Religar o Pi, entrar na **raiz do repositório**, refazer o passo **3.1** e rodar:
   ```bash
   mkdir -p services/nexus-core/runs/2026-11-dht22-check
   for r in 1 2 3; do
     PYTHONPATH=/tmp/gpio-stage services/nexus-core/.venv/bin/python \
       services/nexus-core/scripts/benchmark_physical_adapters.py \
       --sensor dht22 --threshold 25 --environment-label "pi4-dht22-pullup-4k7-r${r}" \
       > "services/nexus-core/runs/2026-11-dht22-check/C-pullup-4k7-r${r}.json" \
       2> "services/nexus-core/runs/2026-11-dht22-check/C-pullup-4k7-r${r}.err"
   done
   dmesg | grep -i dht | tail -n 30 > services/nexus-core/runs/2026-11-dht22-check/C-pullup-4k7-dmesg.txt
   ```

4. Anotar em `services/nexus-core/runs/2026-11-dht22-check/notas.txt`: comprimento dos fios em A vs B, valor exato do resistor em C e temperatura ambiente aproximada.

---

## 4. Arquivos para devolver ao grupo (RT e Artigo)

- `services/nexus-core/runs/2026-11-e2e/e2e-wifi.json` (e `e2e-cabo.json`, se executado; os arquivos `*.layout-backup.json` ficam como segurança local)
- `services/nexus-core/runs/2026-11-dht22-check/A-baseline-r*.json` / `.err` e `A-baseline-dmesg.txt`
- `services/nexus-core/runs/2026-11-dht22-check/B-fios-curtos-r*.json` / `.err` e `B-fios-curtos-dmesg.txt`
- `services/nexus-core/runs/2026-11-dht22-check/C-pullup-4k7-r*.json` / `.err` e `C-pullup-4k7-dmesg.txt`
- `services/nexus-core/runs/2026-11-dht22-check/notas.txt`
- O commit SHA exato da execução (`git rev-parse HEAD`)
