# Checklist de Bancada no Raspberry Pi 4 (Pré-banca)

Roteiro enxuto para rodar no Raspberry Pi 4 com o código da branch `fix/pre-banca-local`,
sem alterar nenhum artefato congelado do holdout de 2026-11-09.

---

## 1. Atualizar a branch no Pi e conferir artefatos congelados

No Raspberry Pi (`ssh nexus@<ip-do-pi>`), dentro da pasta do repositório:

```bash
git fetch origin
git checkout fix/pre-banca-local
git pull --ff-only origin fix/pre-banca-local
```

Conferir que **nada congelado foi alterado**:

```bash
sha256sum services/nexus-core/reference_packages/thermal_guardian_llm/thermal_guardian/backend.py
# Esperado: de91d018e679e3daca093e9a28fe092869e3df23f312d9a6c9d3d1211725b32e

git status --short services/nexus-core/runs/2026-11-09-holdout/   services/nexus-core/contracts/thermal_guardian/0.1.0/holdout-suite.json
# Esperado: saída vazia
```

Se houve mudança em `packages/shared-types` ou `apps/device`, reconstruir antes de subir:

```bash
npm run build --workspace=shared-types
npm run build --workspace=device
```

---

## 2. Medir latência ponta a ponta (Pi + smartphone)

1. Subir o Core e o Device no Pi (modo pair: `nexus-tcc` ou `npm run start:pair`).
2. Abrir `http://<ip-do-pi>:5173` no smartphone (ou na tela 800×480, se disponível) e confirmar que a barra superior mostra **Conectado**.
3. Criar a pasta de saída e rodar **25 iterações** (Wi-Fi; se possível, repetir em cabo/USB com outro rótulo):

```bash
mkdir -p services/nexus-core/runs/2026-11-e2e

cd services/nexus-core
.venv/bin/python scripts/measure_e2e_latency.py   --base-url http://127.0.0.1:8000   --runs 25   --warmup 3   --label pi4-smartphone-wifi   --output runs/2026-11-e2e/e2e-wifi.json
```

> Se `NEXUS_OPERATOR_TOKENS` ou `NEXUS_API_TOKEN` estiver ativo no `.env`, passar `--token "<token>"`.
> O script restaura automaticamente o layout original ao terminar.

Se também houver teste em cabo/USB, repetir trocando `--label pi4-cabo` e `--output runs/2026-11-e2e/e2e-cabo.json`.

---

## 3. Checagem rápida de bancada do DHT22 (sem alterar retries nem contrato)

> **Não alterar** `retries=3`, `interval=2.1 s` nem `read_timeout_ms=3000` em `plugin-spec.json`.

1. **Parar o Nexus Core** antes da bancada para liberar o GPIO17:

```bash
nexus-tcc parar
# Conferir que a porta 8000 não responde:
curl -s http://127.0.0.1:8000/health || echo "Core parado OK"
```

2. Na protoboard: encurtar os fios dupont do DHT22 (GPIO4 / pino 7) e, se disponível, testar resistor pull-up de **4,7 kΩ** (ou dois de 10 kΩ em paralelo = 5 kΩ) entre VCC (3,3 V) e DATA.
3. Conferir que o driver IIO continua ativo e rodar 1 repetição do benchmark original para comparar a taxa de `EIO` antes/depois:

```bash
cat /sys/bus/iio/devices/iio:device*/name
mkdir -p services/nexus-core/runs/2026-11-dht22-check

cd services/nexus-core
PYTHONPATH=/tmp/gpio-stage .venv/bin/python scripts/benchmark_physical_adapters.py   --sensor dht22   --threshold 25   --environment-label pi4-dht22-fios-curtos   > runs/2026-11-dht22-check/benchmark.json   2> runs/2026-11-dht22-check/benchmark.err
```

4. Anotar em `runs/2026-11-dht22-check/notas.txt` qual resistor pull-up e comprimento de fio foram usados e o retorno de `dmesg | grep -i dht | tail -n 20`.

---

## 4. Arquivos para devolver ao grupo (RT e Artigo)

Enviar de volta (ou commitar na branch):

- `services/nexus-core/runs/2026-11-e2e/e2e-wifi.json` (e `e2e-cabo.json`, se executado)
- `services/nexus-core/runs/2026-11-dht22-check/benchmark.json`
- `services/nexus-core/runs/2026-11-dht22-check/benchmark.err`
- `services/nexus-core/runs/2026-11-dht22-check/notas.txt`
- O commit SHA da execução (`git rev-parse HEAD`)
