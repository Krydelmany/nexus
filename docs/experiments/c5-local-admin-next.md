# C5 — revisão A1 e plano de administração local

## Estado e evidências

- Checkpoint A1/A2.1/A2.2: `39babbc2a9abb2d76fbea3e845bd7f6737b5ceee`, branch
  `codex/c5-runtime-owner`, com [Assurance Linux aprovada](https://github.com/Krydelmany/nexus/actions/runs/34657715433).
  Isso substitui a antiga pendência de CI Linux da A2.2, não certifica alterações posteriores.
- A3 expõe localmente execução e consulta pelo socket/CLI. A revisão, publicação e
  CI do novo diff continuam separadas; não há afirmação de integração na main.
- A1 oferece processo residente fake, status e shutdown; A2 persiste schema 5,
  contratos, recibos e execução durável no host.
  Preparação/avaliação/aprovação online pertencem à Entrega B.

## Review da A1

| Prioridade | Achado na base | Correção nesta revisão |
|---|---|---|
| Alta | Listas/objetos em campos da resposta geravam `TypeError`; sucesso incompleto ou de outro comando era aceito | Validação estrutural e semântica, campos obrigatórios, correspondência de comando e instância |
| Alta | Timeout/reset depois do envio escapava sem explicar o resultado da operação | Erro `control-outcome-unknown`, sem repetição automática ou fallback offline |
| Alta | Construção do controle fora do cleanup, sinais instalados tarde e saída quebrada podiam abandonar encerramento seguro | Preflight de plataforma/comprimento, sinais antes do acquire, unwind protegido e retenção até retry explícito se close falhar |
| Alta | Cliente não validava caminho/permissões do endpoint; servidor se baseava em flags internas de ownership | Validação de lease emitido, diretório sem symlinks, ancestrais protegidos e socket privado em ambos os lados |
| Média | Remoção de socket antigo não comparava o inode observado antes/depois do probe | Recusa de conexão mais comparação de identidade sob lease, sem remover endpoint ativo |
| Média | Encerramento dependia da semântica de `Server.wait_closed()` da versão do Python | Tracking e drenagem explícita de handlers fora da resposta de shutdown |
| Média | Limite por semáforo ocorria depois de criar tasks de conexão | Admissão síncrona limitada a 16 handlers; excesso abortado sem task adicional |
| Média | `serve` emitia eventos sem iniciar/drenar writer | Writer cobre acquire/recuperação/close; falha de telemetria tem diagnóstico separado do resultado operacional |
| Média | Teste de prontidão podia bloquear em `stderr.read()` mesmo após timeout | Leitura limitada por bytes/deadline e cleanup de subprocesso com timeout |

Fontes: `services/nexus-core/package_lifecycle/control.py`,
`services/nexus-core/scripts/manage_package_lifecycle.py` e
`services/nexus-core/tests/test_package_control*.py`.

O canal permanece cooperativo entre processos confiáveis do mesmo UID. Credenciais
Unix não isolam código arbitrário que já execute como o usuário do host. O catálogo
persistido continua separado do status em memória; `ready` não afirma saúde física.

### Validação e limitações

As regressões portáveis reproduziram sete falhas antes das correções. A nova suíte
cobre também cancelamento repetido, cleanup compartilhado, retry após falha, saída
quebrada, sinais durante aquisição, limite de handlers e telemetria incompleta.

A tentativa ampliada no Windows registrou **120 passed, 28 skipped, 35 errors**.
Os 35 erros ocorreram na fixture de `test_package_execution.py`, na abertura do
repositório Linux antes dos cenários. Esse resultado não é uma regressão C4 aprovada.
Os testes de socket real, permissões, exclusão e subprocessos precisam de Linux.
Testes de UID por injeção não substituem um ensaio real com dois usuários.

Verificação final local do hardening A1 e A2.1: **146 passed, 18 skipped** na
seleção focada. Inclui 26 casos portáveis em `test_package_control_review.py` e
23 casos A2.1 portáveis, mais 3 integrações Linux, em `test_package_commands.py`. Os skips são integrações Linux; o
ensaio real de outro UID só é habilitado quando pytest executa como root. Comando executado
em `services/nexus-core`, pelo Python do virtualenv:

```text
python -m pytest tests/test_package_commands.py tests/test_package_control.py tests/test_package_control_review.py tests/test_package_owner_state.py tests/test_package_runner_cleanup.py tests/test_plugin_contracts.py tests/test_package_catalog.py tests/test_metrics.py tests/test_telemetry_schema.py -q -ra --tb=short
```

Também aprovados: `git diff --check` e os três exportadores
`export_plugin_contracts.py`, `export_capability_broker_schemas.py` e
`export_assurance_schemas.py`, todos com `--check`. O resultado final local não inclui
os 35 cenários C4 cuja fixture falhou na tentativa ampliada descrita acima.

## Gate de integração

1. Revisar o diff e publicar as correções mediante autorização de commit/push.
2. Executar a Assurance Linux com a nova suíte incluída e preservar o JUnit.
3. Exigir aprovação da regressão C4/owner, além dos testes novos.
4. Conferir desligamento IPC e SIGTERM, cliente ausente, endpoint inseguro e socket
   ativo/obsoleto. Completar ensaios de queda/sucessor, troca de inode e identidade
   real de outro UID quando o ambiente permitir; não ampliar alegações sem evidência.
5. Antes de afirmar compatibilidade entre versões, executar os testes de controle
   nas versões Python suportadas; o double portável não é essa matriz real.

## Entrega A2 — pedidos persistidos e execução idempotente

### A2.1 — contrato e migração explícita — implementada localmente

Adicionar modelos Python estritos para `activate`, `deactivate`, `rollback` e consulta
de pedido. Manter comandos em allowlist, respostas pequenas e leitura de resultado
sem reconciliação mutante.

Tabela proposta: `lifecycle_commands`, no mesmo SQLite do journal, com:

- `request_id` UUID estável escolhido pelo cliente e UID obtido do socket;
- comando, digest canônico do pedido e precondições;
- `operation_id` gerado pelo host, ligação com o journal;
- estado e resultado persistido, timestamps e validação de integridade.

A chave de deduplicação deve ser definida como `(caller_uid, request_id)` dentro da
identidade do repositório. Payload igual retorna o pedido existente; payload diferente
com a mesma chave é conflito. IDs fornecidos pelo cliente não concedem autoridade.

Precondições: revisão esperada do deployment, versão, digest do artefato e aprovação
exata conforme o comando. `rollback` deve identificar o alvo anterior esperado,
evitando restaurar uma versão diferente da que o operador revisou.

O schema **4 → 5** foi implementado. A matriz inclui criação nova e migrações históricas 1/2/3/4
até 5, preservando journal, identidade do repositório e cursores de exportação.
`serve` não faz migração automática. Não criar banco lateral ou journal concorrente.

Implementado em `package_lifecycle/commands.py` e `database.py`: deduplicação por
`(caller_uid, request_id)`, digest canônico, `operation_id`, limite de 128 pedidos
pendentes, consulta isolada por UID e validação fail-closed durante reconcile. O
recibo permanece `accepted`; nenhum método de A2.1 chama o runtime. A validação Linux
do checkpoint está vinculada ao SHA/CI no início deste documento.

### A2.2 — ponto único de execução e conclusão durável — implementada localmente

1. Autenticar e validar envelope antes de aceitar trabalho.
2. Persistir a identidade do pedido antes de efeitos; limitar pendências por raiz.
3. Revalidar precondições no ponto serializado em que a operação será executada.
4. Vincular intenção de deployment e pedido à operação do host. Hoje `_begin()`
   gera um UUID próprio: é necessário projetar essa ligação explicitamente.
5. Gravar resultado terminal na transação de conclusão correspondente, ou garantir
   reconstrução inequívoca pelo journal. Não deixar um sucesso persistido sem forma
   de recuperar a resposta após a queda do processo.
6. Consultar pedidos sem repetir a operação. Close recusa novos trabalhos e resolve
   os aceitos conforme seu estado; não apaga recibos ao encerrar.

Implementado em `PackageExecutionHost.execute_command()`: pedidos iguais no mesmo
processo compartilham uma task protegida por `shield`; precondições são revalidadas
sob `_op_lock`; início do recibo e intenção do deployment compartilham transação;
conclusão e resultado também. `_begin()` aceita o `operation_id` emitido no recibo.
Recuperação converte comandos incompletos em `interrupted`, mesmo quando o estado
físico recuperado coincide com o alvo solicitado. O boot nunca executa `accepted`.

As operações públicas C4 reutilizam ações internas, mas continuam sem recibos e com
as assinaturas anteriores. A3 encaminha apenas os comandos estritos pelo canal local;
a API interna não é exposta como despacho arbitrário de métodos.

Não adquirir `_op_lock` no dispatcher e depois chamar um método público que tenta
adquirir o mesmo lock. Reutilizar ações internas sob **uma única serialização**.
Não manter transação SQLite aberta durante safe state ou espera de subprocesso.

Após restart, pedido aceito mas não iniciado não deve executar às cegas. Intenção sem
conclusão segue a recuperação do runtime e recebe resultado interrompido/incerto,
conforme a evidência. Estado atual igual ao alvo não prova que um pedido terminou.
Idempotência administrativa não é garantia de efeito físico "exatamente uma vez".

### Aceite de A2

- Duplicatas sequenciais e concorrentes não provocam segunda atuação.
- Mesmo ID com outro payload falha sem efeitos.
- Revisão/aprovação/slot anterior obsoleto é recusado no ponto de execução.
- Perda da conexão depois do commit permite recuperar exatamente o resultado salvo.
- Crash antes da intenção, durante efeito e após conclusão não gera sucesso fictício.
- Falha de persistência bloqueia efeitos/conclusão conforme a fase; não vira sucesso.
- Reinício e migração preservam recibos, histórico e limites já existentes.
- Falha de telemetria não reclassifica uma operação persistida como não executada.

Validação local final A2.2: **152 passed, 38 skipped** na seleção focada, além de
`py_compile` e `git diff --check`. `test_package_command_execution.py` adiciona
integração Linux para sucesso/repetição, precondições, cancelamento do cliente,
shutdown concorrente, faults de storage e 12 combinações de `os._exit` antes/depois
dos commits de início e conclusão em activate/deactivate/rollback. O resultado acima
é histórico; a Assurance Linux posterior de `39babbc` foi aprovada.

## Entrega A3 — CLI de controle de versões aprovadas

- `activate`, `deactivate` e `rollback` com **`--online`** são encaminhados antes de
  criar/abrir `PackageRepository`. Sem a flag, os comandos C4 antigos continuam em
  manutenção offline e são recusados enquanto o owner está vivo. Não há autodetecção
  nem fallback; precondições/IDs fornecidos sem `--online` são recusados.
- `--expected-deployment-revision` é obrigatório online. Ativação e rollback exigem
  também `--version`, `--approval-id` e `--artifact-sha256` exatos. Para rollback,
  identificar a versão **anterior** revisada, não qualquer versão aprovada.
- `--request-id` aceita UUID canônico reutilizável; quando omitido, a CLI gera um.
  ID e payload completo são emitidos em JSON no stderr, com flush **antes do envio**.
  Repetir exige o mesmo ID e as mesmas precondições; outro payload é conflito.
- `command-status --request-id UUID` consulta pelo mesmo UID sem executar/reconciliar.
  O servidor obtém o UID exclusivamente de `SO_PEERCRED`. Pedidos carregam o ID
  efêmero da instância, impedindo envio acidental a um sucessor entre status e ação.
- Respostas validam instância, pedido, UID, digest e coerência do recibo/resultado.
  O protocolo v1 mantém um JSON por conexão e passa a limitar frames a **32 KiB**,
  incluindo recibos duráveis (até 16 KiB); admissão permanece limitada a 16 handlers.
- stdout contém `outcome`: `rejected`, `pending`, `completed` ou `uncertain`.
  Saídas: **0** concluído com sucesso; **1** rejeição/resultado de erro confirmado;
  **2** aceito/em execução; **3** resultado incerto/interrompido. `completed` não
  implica sucesso: uma precondição recusada também pode ter recibo terminal de erro.
- Timeout/perda/resposta inválida após envio orienta consultar o ID na mesma raiz.
  Não cancela trabalho aceito, não repete automaticamente e não inicia executor offline.
  Reinício mantém recibos terminais; trabalho incompleto segue a recuperação A2.2,
  sem sucesso inferido a partir do estado atual.

Exemplo (substituir os identificadores pelos valores revisados; revisão vem do
deployment no `catalog`, não da revisão do registro do pacote; ausência inicial = 0):

```bash
python scripts/manage_package_lifecycle.py --root /caminho/privado/store serve --fake-providers
# Em outro terminal, mesma raiz/UID:
python scripts/manage_package_lifecycle.py --root /caminho/privado/store catalog
python scripts/manage_package_lifecycle.py --root /caminho/privado/store activate --online \
  --package-id thermal-guardian-human --version 0.1.0 \
  --expected-deployment-revision REVISAO --approval-id UUID_APROVACAO \
  --artifact-sha256 SHA256_ARTEFATO --request-id UUID_PEDIDO
python scripts/manage_package_lifecycle.py --root /caminho/privado/store command-status --request-id UUID_PEDIDO
```

As evidências de aprovação e digest podem ser obtidas por `get`/`authorization` na
preparação offline. A3 não acrescenta concessão de grants nem aprovação por LLM.

### Verificação local A3 (2026-09-13)

Regressão ampliada em Linux/Python 3.12.14: **304 passed, 2 skipped**, 552,81 s,
com JUnit em `/tmp/nexus-a3-results.xml`. Comando executado em `services/nexus-core`:

```bash
.venv/bin/python -m pytest tests/test_package_control_commands.py \
  tests/test_package_control_online.py tests/test_package_control.py \
  tests/test_package_control_review.py tests/test_package_commands.py \
  tests/test_package_command_execution.py tests/test_package_execution.py \
  tests/test_package_execution_migration.py tests/test_package_runtime_owner.py \
  tests/test_package_owner_state.py tests/test_package_runner_cleanup.py \
  tests/test_package_catalog.py tests/test_package_migration.py \
  tests/test_plugin_contracts.py tests/test_metrics.py tests/test_telemetry_schema.py \
  -q -ra --junitxml=/tmp/nexus-a3-results.xml
```

Skips: ensaio real de outro UID exige root; teste de plataforma não suportada não
se aplica ao Linux. A tentativa inicial no sandbox foi recusada por
`unsafe-control-path` (`/tmp` remapeado para `nobody`); a rodada Linux passou fora
do sandbox, sem relaxar a proteção. Não houve uso de LLM, GPIO ou Pi.

Depois dos ajustes finais para ID vazio e falha sem recibo, a rodada focada de
`test_package_control_commands.py`, `test_package_control_online.py`,
`test_package_control.py` e `test_package_control_review.py` passou com
**82 passed, 1 skipped**, 43,73 s. Mesmo Python/Linux, com `-q -ra` e
`--junitxml=/tmp/nexus-a3-control-results.xml`; o skip é o ensaio que exige root.
Os cinco cenários online usam CLI/socket reais: versões/repetição/conflito/reinício,
timeout e consulta sem reexecução, queda abrupta e recibo interrompido, shutdown
concorrente e ausência de owner sem criação de armazenamento.

Os três exportadores de schemas passaram com `--check`; `git diff --check` também.
O diff inclui os novos testes no workflow Assurance, mas essa CI ainda não foi
executada para A3. A2.2 validada em CI e A3 validada localmente são evidências distintas.

## Sequência posterior

### Revisão online — implementação local de 2026-09-14

`review --online --package-id ID --version V --expected-package-revision N`
encaminha a revisão ao owner, sem abrir um repositório concorrente na CLI. O socket
valida UID e instância; o gate usa o lease vigente e exige a revisão esperada.
A resposta contém `PackageReview`, seu digest e o código UTF-8 completo, verificado
contra `backend_sha256`. A revisão inclui spec, perfil/suíte/binding e referências
por digest à evidência; não transmite o grant nem o manifesto completo da execução.

O frame medido para a referência humana tem 19.454 bytes com mensagem curta no
teste de contrato, abaixo do limite de 32 KiB. Material maior é recusado com
`review-response-too-large`, sem truncamento nem fallback automático. Nesse caso,
a revisão exige manutenção offline; transporte por partes ainda não foi implementado.
Backend que não seja UTF-8 recebe erro explícito. A CLI imprime JSON com o código
fonte em `backend_source`; o digest não substitui a inspeção humana.

Revisão não concede aprovação. Ela pode reconciliar/quarentenar material adulterado,
ao contrário do catálogo observacional. Uma revisão fica obsoleta quando o pacote
ou seu perfil muda; a futura aprovação online deverá revalidá-la.

Validação local: 11 testes de revisão, 6 testes CLI/socket e regressão de gate/controle/
administração com 125 passed e 1 skipped (ensaio de outro UID exige root). O workflow
inclui a nova suíte; CI do diff e aprovação/retirada online continuam pendentes.

### Unidades restantes

1. **Entrega B:** `stage` e `assess` online estão implementados localmente como primeira
   fatia. Ambos usam recibos duráveis; `stage` exige versão ausente e digest exato dos
   bytes capturados, e `assess` exige a revisão exata antes de iniciar o harness.
   Os eventos do journal usam o `operation_id` do recibo. A avaliação longa fica fora
   de transação SQLite e a conclusão revalida revisão, artefato e perfil. `approve`
   e `retire` online permanecem para a próxima fatia; nenhuma aprovação é
   inferida do resultado de `assess`.
   A validação local desta fatia passou com **15 testes** em
   `test_package_admin_commands.py`, **107 testes** na seleção de gate/repositório/admin,
   **58 testes** na seleção de controle e comandos online, incluindo CLI/socket real de
   `stage`/`assess`. Os 54 testes de exportação e comandos também passaram. A CI do
   diff local ainda não foi executada; os resultados históricos acima não a substituem.
2. **Scheduler e budgets:** deadlines monotônicos sem overlap/burst; definir escopo
   de limites persistidos antes de renovar ou reconstruir contadores.
3. **Lifespan:** ligar explicitamente ao aplicativo com startup/shutdown governados.
4. **Ensaio pareado:** B1 restrito ao harness e evidência B2 sem aprovação fictícia.

## Esforço e disciplina de execução

Estimativa histórica anterior à CI A2.2 e à implementação A3 (não representa trabalho
remanescente atual):

| Unidade | Esforço de engenharia estimado |
|---|---|
| Fechamento Linux da A1/A2.1 | 1–3 h |
| Validação/correção Linux da A2.2 | 1–3 h |
| A3: CLI e regressão ponta a ponta | 3–6 h |
| Total restante com reserva de aproximadamente 30% | 10–21 h |

Estimativas de esforço, não previsão de duração de uma execução de agente. O custo
monetário de IA exige tarifas/consumo real. A CI completa observada leva ~10 minutos;
planejar uma execução por fatia pronta e outra somente após correção relevante.
Não repetir a suíte completa para mudanças apenas documentais. Três ciclos de
correção sem resolver o mesmo bloqueio exigem reavaliação do desenho.

Validar o novo diff A3 em Linux antes de integrar. Scheduler e aprovação online não
entram como atalhos dentro dessas fatias.
