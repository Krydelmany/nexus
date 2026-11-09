# Plano das Fases 3 a 6 — do DHT22 ao relatório final

**Criado em 2026-10-27**, com o DHT22 ainda a caminho. Detalha as Fases 3 a 6 do
[plano de recuperação](../RECOVERY_PLAN.md); o [pré-registro](policy-drift-preregistration.md)
e o [runbook](thermal-guardian-pi-runbook.md) continuam sendo o contrato e o procedimento.

Estado de partida: a Fase 2 está pronta em software (leitor DHT22 pelo driver IIO, CPU/RAM
com `psutil`, candidato L congelado `de91d018…`). A bancada de 2026-09-18 usou DHT11 e não
vale para os números do estudo. A banca é citada para dezembro de 2026 (D3 aberta).

**Atualização 2026-11-08:** o sensor chegou na versão de 4 pernas, sem módulo, e precisou de
um pull-up externo de 10 kΩ. Os passos 1 e 2 do dia estão feitos: montagem e overlay fixo no
`config.txt`, com leitura conferida antes e depois do reboot ([runbook §9.1](thermal-guardian-pi-runbook.md)).
Os itens 1 a 3 abaixo não viraram script. O prazo do relatório final é 2026-11-11, e a
bancada roda os comandos por SSH, à mão, na ordem do runbook.

## O que fazer antes de o sensor chegar

1. **Conflito no GPIO17.** O LED do experimento e o LED dos plugins de botão estão no mesmo
   pino: o Core do Pi escreve nele por `pinctrl` quando `NEXUS_ACTION_LED_GPIO=17` está no
   `.env`. Se o Core estiver ligado durante um ensaio, os dois mexem no LED e a observação
   não vale. Fazer: um preflight nos scripts físicos que recusa rodar quando a porta 8000
   do Pi responde. Até lá, a regra é `npm run nexus -- pi-parar` antes de qualquer ensaio.
2. **Registro do §2 num comando.** Um script que grava, num JSON junto dos resultados:
   - modelo do Pi, OS, kernel e Python;
   - bibliotecas e versões;
   - pinos usados;
   - o SHA do repositório;
   - os hashes do pacote H, do L, do PluginSpec e do binding.

   Assim, nenhum item do §2 fica esquecido no dia.
3. **Roteiro do dia num comando.** Um script que roda §8.2 → §8.3 → §8.4 → §8.5 com
   `--sensor dht22` e salva tudo em `runs/<data>-dht22/`, parando no primeiro erro.
4. **Método de observação do LED (decidir agora).** Proposta: vídeo de celular de cada caso,
   com o terminal à vista para casar horário e `trial_id`, e o nome de quem observou. Isso
   preenche `led_physically_observed` sem depender do ACK do adapter.
5. **Rascunho da emenda pré-holdout.** A tabela do checklist de congelamento com o
   **método** de cada valor já escrito, faltando só os números do piloto:
   - H3, a margem de false block;
   - H4, os limites de latência, CPU e RAM;
   - o prazo do safe state;
   - as repetições físicas e o subconjunto físico.

   Nenhum número entra antes do piloto.
6. **Em paralelo:**
   - a Fase 1 do relatório (correções que não dependem de dado novo);
   - fechar D3 (prazo) e D5 (divisão do trabalho).

## No dia em que o DHT22 chegar (≈ 3 h)

Antes de começar: `npm run nexus -- pi-parar`. O Core fica fora do GPIO17.

| Passo | O que fazer | Referência |
|---|---|---|
| 1 | Montar o módulo de 3 pinos: DATA no GPIO4 (pino 7), VCC no 3,3 V (pino 1), GND. Conferir os furos antes de ligar | runbook §9.1 |
| 2 | `dtoverlay=dht11,gpiopin=4` no `/boot/firmware/config.txt`, reiniciar e conferir `iio:device*/name` e `in_temp_input` | §9.2–9.3 |
| 3 | Registro do ambiente (item 2 acima) | §2 |
| 4 | Ciclo nominal com `--sensor dht22 --hold-seconds 5`, com vídeo | §8.2 |
| 5 | Matriz de safe-state (10 casos), com vídeo | §8.3 |
| 6 | Falhas de pacote (5 casos) | §8.4 |
| 7 | Benchmark fake × físico com `--sensor dht22` (p50/p95, CPU/RAM) | §8.5 |
| 8 | Resultados no runbook com data e SHA; commit | §6 |

Pronto quando os critérios do §6 do runbook estiverem marcados. Se o sensor falhar
(EIO/ETIMEDOUT constante), anotar e trocar o módulo antes de seguir: o retry do host cobre
falhas isoladas, não um sensor com defeito.

## Fase 4 — piloto e emenda (1 a 2 dias depois)

- Repetir o nominal e um subconjunto das falhas várias vezes, para medir a variância de
  timing, o overhead e CPU/RAM.
- Com esses dados, preencher a emenda: H3, H4, prazo do safe state, número de repetições
  físicas, subconjunto físico e método de observação.
- Publicar a emenda datada no pré-registro **antes** de abrir o holdout.

## Fase 5 — holdout e análise (2 a 3 dias)

- Congelar SHA, H e L, specs, operadores, seeds e scripts.
- Rodar a matriz B1×B2 com fakes, que é a fonte primária, com os pares auditados.
- Confirmação física no Pi com os casos da Etapa 4:
  - nominal, unidade e off-by-one;
  - stale/TTL, NaN e timeout;
  - rate limit e uma falha com safe state.
- `analyze_assurance_trials.py --require-pairs` e um documento de resultados em
  `docs/experiments/` com os dados brutos.

## Fase 6 — relatório final

Trocar os resultados preliminares do 5.2 pelos do holdout, concluir H1–H4 só até onde os
dados sustentam e conferir cada número contra o seu artefato.

## Riscos e decisões pendentes

- **O sensor atrasar mais.** Combinar uma data-limite. Se o DHT22 não chegar até ela,
  decidir por emenda se o DHT11 vira o sensor do estudo, com a troca declarada no relatório,
  ou se a confirmação física sai do escopo.
- **Prazo (D3).** Fases 3 a 5 levam cerca de uma semana depois do sensor; o relatório final
  precisa caber antes da banca.
- **Plugins do LED.** Ficam fora do caminho crítico; não mexer no `plugin_contracts/` nem
  nos pacotes thermal por causa deles.
