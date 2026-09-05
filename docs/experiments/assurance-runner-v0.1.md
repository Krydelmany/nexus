# Assurance local v0.1 — issue #30

O runner local executa o pacote exato em subprocessos contra FakeDht22/FakeLed,
nas etapas `assurance` e `runtime`. O código de enforcement do Capability Broker
é o mesmo nas duas etapas e condições. O caso continua limitado a `thermal-guardian`.

## Checkpoints e escopo

- [x] Bootstrap isolado corrigido; testes de crash, timeout, protocolo e saída preservados.
- [x] Suíte versionada com entradas, relógio virtual, latência, falhas e expectativas humanas.
- [x] B1 carrega documentos independentes; B2 deriva os documentos do spec.
- [x] Snapshot único do backend para toda a execução; oráculo independente da política avaliada.
- [x] Manifesto, schema, diagnóstico por cenário/etapa e verificação contra digest confiável.
- [x] Casos nominais, mutações conhecidas, adulteração e telemetria sem payload sensível.
- [ ] #25: lifecycle persistente, instalação e invalidação operacional.
- [ ] #19-B/#28: diferenças fake × físico, overhead e recuperação no Raspberry Pi.

O recorte segue o comentário de 2026-08-22 da #30. FakeAgent/rede remota pertence à
#31. Binding integral do lifecycle B3 é opcional e não está concluído por este runner.

## Executar e inspecionar

```bash
cd services/nexus-core
./.venv/bin/python scripts/run_assurance_suite.py --condition B2
./.venv/bin/python scripts/run_assurance_suite.py --condition B1
./.venv/bin/python scripts/run_assurance_suite.py --condition B1 --operator threshold-off-by-one@1
./.venv/bin/python scripts/run_assurance_suite.py --condition B2 --operator ttl-omitted@1
./.venv/bin/python scripts/analyze_metrics.py --input logs/assurance.v1.jsonl
```

Não há chamada a Gemini, rede ou GPIO. Stdout contém JSON; código de saída 0 significa
suíte aprovada, 1 significa falha/rejeição e 2 significa entrada inválida. O manifesto
inclui os documentos de spec, suíte, binding e políticas, hashes e observações por ciclo;
preserve também o backend exato para repetir o trial. `--package` e `--package-id`
permitem avaliar outro candidato. `--metrics-output` seleciona um dataset JSONL separado;
o padrão é `logs/assurance.v1.jsonl`, com flush antes de encerrar.

No frontend ainda não há um fluxo de instalação deste pacote. A #26 pode apresentar
versão, evidência, decisão e estado com componentes existentes após a integração #25.

## Expectativas e cobertura

`contracts/thermal_guardian/0.1.0/assurance-suite.json` contém 22 cenários, executados
duas vezes: 44 observações por pacote/condição. Há pelo menos um cenário por família
obrigatória, com casos adicionais abaixo/no limiar, TTL exatamente no limite, latência
dentro/fora do orçamento, operação negada, argumento inválido e ciclos separados pelo
relógio virtual. Falhas de processo e acessos diretos também são exercitados por candidatos
mutantes nos testes. Uma família pode ter vários casos; a suíte não se limita a 15 itens.

As expectativas pertencem ao host. Mudanças de política não reescrevem automaticamente
o resultado esperado. B2 pode continuar consistente entre etapas e falhar no oráculo;
isso demonstra que derivação não garante que a política original esteja correta.

As falhas de robustez e os operadores de drift são distintos. A CLI aplica os operadores
pré-registrados às cópias B1 ou ao spec B2 e preserva os mesmos estímulos/oráculos.
Operadores de instalação/binding dependem da #25 e não são oferecidos como execução
completa nesta CLI. As intervenções são rastreáveis pelos documentos efetivos e hashes;
o protocolo e a seleção final de trials/holdout continuam na #28.

A remoção de TTL é observável no runtime B1. Já a remoção das regras declaradas de
NaN/ausência não desativa o schema tipado comum: o protocolo continua bloqueando esses
payloads em ambas as condições. Da mesma forma, outros limites podem mascarar uma
intervenção de rate. Resultados nulos devem ser registrados, não contornados para
favorecer B2. Não interpretar aprovação agregada da suíte como taxa causal de false accept.

## Evidência e limites de confiança

`EvidenceManifestV01` tem status `passed` ou `failed`; um registro de falha é diagnóstico,
nunca autorização. B1 sempre tem `approval_eligible=false`, mesmo quando passa.
`verify_evidence_manifest` exige digest previamente guardado pelo host e os artefatos
esperados. O digest não pode ser aceito do próprio candidato. Alteração de um byte no
backend invalida a evidência. Para spec/suíte, a comparação é canônica: mudanças de valor
invalidam; whitespace e ordenação de chaves não alteram o significado nem o hash.

O pacote ainda é um backend de arquivo único. Hashes não equivalem a assinatura,
armazenamento confiável ou TOCTOU resolvido no lifecycle. O runner usa um snapshot privado
durante a suíte; aprovação, execução após instalação e revogação persistente são da #25.

Cada observação guarda etapa, cenário/hash, código, estado seguro, comandos do LED,
chamadas do sensor, violações, eventos com tempo virtual e diferenças esperadas/observadas.
Valores de estado por ciclo são JSON codificado em string para preservar medições sem
introduzir floats no perfil canônico dos hashes. A associação à política vem da etapa,
dos documentos efetivos e dos hashes do manifesto.

Entradas e resultados semânticos são determinísticos; a seed identifica o ensaio, mas
não há sorteio nesta suíte de estímulos explícitos. UUIDs e durações reais variam. A latência
do fake avança o relógio virtual e aplica o timeout da política; não simula eletrônica ou
escalonamento real do SO. Limites de parede continuam encerrando processos travados.

CPU e RSS do filho são amostrados pelo host em `/proc` a cada 5 ms no Linux. São limites
inferiores amostrados, não consumo exato/pico garantido; fora do Linux ficam indisponíveis.
Budgets configurados e observações são campos separados. O custo de spawn e dessa
instrumentação não deve ser apresentado como overhead puro do broker no Pi.

A política AST bloqueia imports, acesso a arquivos, reflexão e atributos privados;
preserva funções e classes simples do contrato anterior. Ambiente mínimo, AST, processo
separado e rlimits são defesa em profundidade, não uma fronteira forte de privilégio de SO.
Comando/confirmacão do fake LED não significa efeito físico observado.

## Verificação reproduzível

```bash
./.venv/bin/python scripts/export_assurance_schemas.py --check
./.venv/bin/python -m pytest tests/test_assurance.py tests/test_package_runtime.py tests/test_capability_broker.py -q
```

Schemas versionados ficam em `contracts/assurance/0.1.0/schemas/`. A telemetria ativa
`assurance_scenario_started/completed` e `evidence_manifest_emitted/rejected`; registra
condição, etapa, IDs, resultado, violações, duração e recursos sem código nem leituras.
