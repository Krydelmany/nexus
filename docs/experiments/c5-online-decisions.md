# C5 — aprovação e retirada pelo owner residente

Primeira entrega do [plano após o catálogo](plugin-next-steps.md): implementação
local de `approve --online` e `retire --online`. Não encerra C5 nem habilita
administração web, avaliações concorrentes ou ciclos automáticos.

Este registro descreve a primeira fatia isolada. A implementação posterior de
[avaliações longas](c5-long-assessments.md) acrescenta concorrência e migração
explícita para o schema 6; as verificações abaixo são o checkpoint anterior.

## Comportamento

Os dois comandos usam o socket local existente, validam instância/UID e submetem
um `LifecycleAdminRequest` durável. A CLI não abre o repositório e não tenta o modo
de manutenção se o owner estiver ausente. Revisão esperada é obrigatória online;
flags de precondição/pedido são recusadas no modo offline.

Aprovação exige o digest da revisão que o operador inspecionou. Sob a serialização
do host, o gate confere a revisão e revalida bytes, evidência e perfil antes de
conceder o grant. Aprovação não seleciona uma versão para execução. Retirada recusa
a versão selecionada em um deployment, preserva artefatos/histórico e não executa
desativação implícita. As verificações e a recuperação prévias do host continuam
com seus efeitos existentes; os novos comandos não contornam esse caminho.

Repetir UUID e conteúdo exatos pelo mesmo UID retorna o recibo original. Alterar
o conteúdo usando o mesmo UUID gera conflito. Um novo pedido com revisão antiga
é recusado, mesmo quando outro pedido concluiu a operação pretendida. Um sucesso
repetido informa o resultado histórico daquele pedido; não afirma que a versão
continua aprovada ou selecionada agora. Consulte o catálogo para o estado atual.

## Atomicidade e identidade

A decisão curta, o evento do journal e o resultado do recibo são gravados na
mesma transação SQLite. O recibo passa de `accepted` diretamente a `completed`;
não se reutiliza `running`, reservado atualmente a intenções de deployment.

- Erro operacional recuperável reverte alterações parciais da decisão e grava
  um resultado terminal de erro. Invalidações/quarentenas legítimas retornadas
  pelo gate são preservadas junto ao resultado.
- Falha de infraestrutura reverte a transação inteira e exige recuperação do
  host. Não se converte falha de armazenamento em sucesso.
- Queda antes do commit deixa um pedido aceito sem decisão; a recuperação o
  marca `interrupted`, sem executá-lo automaticamente.
- Queda depois do commit preserva decisão e recibo concluído. Repetir o pedido
  não concede outro grant nem produz outra retirada.

Em aprovações online, `HostApproval.reviewer` recebe `uid-<UID autenticado>`.
O `--reviewer` informado pelo operador continua obrigatório como rótulo auditável
em `receipt.request.reviewer`; ele não autentica a identidade. O UID também fica
em `receipt.caller_uid`. O evento `package_approved` vincula a aprovação ao
`operation_id` do recibo, na mesma transação.

Não há mudança de schema nem regravação de registros antigos: modelos e hashes
canônicos são preservados. Aprovações offline/legadas mantêm seu rótulo histórico;
não se infere UID autenticado apenas pelo formato desse texto. A proveniência
online depende também do recibo e de sua correlação com o journal.

O recibo retorna `result.record`, que contém versão, revisão, hash do artefato e
ID da aprovação. Esses campos permitem montar uma ativação exata posterior.
`result.approval` e `result.review` permanecem nulos; o grant privado não é copiado
para o recibo ou enviado pela CLI online. Limites de recibo/transporte existentes
continuam aplicados. O catálogo HTTP mantém sua projeção pública anterior.

## Uso pela CLI

Com um owner já iniciado por `serve --fake-providers`, obtenha e inspecione a
revisão. Substitua os valores em maiúsculas pelos dados reais do catálogo/revisão:

```sh
python scripts/manage_package_lifecycle.py --root /PATH/TO/REPOSITORY \
  review --online --package-id thermal-guardian-human --version 0.1.0 \
  --expected-package-revision TESTED_REVISION

python scripts/manage_package_lifecycle.py --root /PATH/TO/REPOSITORY \
  approve --online --package-id thermal-guardian-human --version 0.1.0 \
  --expected-package-revision TESTED_REVISION --reviewer operator \
  --review-sha256 REVIEW_DIGEST --request-id APPROVAL_REQUEST_UUID

python scripts/manage_package_lifecycle.py --root /PATH/TO/REPOSITORY \
  retire --online --package-id thermal-guardian-human --version 0.1.0 \
  --expected-package-revision CURRENT_REVISION --request-id RETIREMENT_REQUEST_UUID
```

O `--request-id` é opcional na primeira submissão; a CLI gera e imprime a identidade
e o pedido exato em stderr antes de enviar. Para repetir, reutilize o UUID e todos
os campos originais. Em timeout ou resultado incerto, consulte `command-status
--request-id UUID`, sem criar outro pedido para adivinhar o resultado. Se a versão
estiver selecionada, desative-a explicitamente antes de solicitar retirada; uma
retirada já recusada não será reexecutada apenas porque a condição mudou.

## Verificação

`tests/test_package_online_decisions.py` usa evidência produzida por avaliação
real com provedores simulados e exercita:

- repetição e concorrência de pedidos iguais/distintos;
- identidade autenticada versus rótulo informado;
- referência utilizável na ativação, sem divulgação do grant;
- revisão/digest incorretos, pacote ausente e autoridade alterada;
- recusa de retirada em uso e preservação de bytes/histórico;
- rollback transacional em erro operacional;
- término abrupto de processo antes/depois dos commits e recuperação;
- CLI/socket real, reinício, ausência de owner e precondições obrigatórias.

O workflow Assurance inclui o novo arquivo. A regressão local em Linux passou
com **389 testes e um skip esperado**, em 587,88 s. O skip é o teste nativo da
plataforma incompatível, não aplicável ao Linux. Os 18 casos da nova suíte estão
incluídos nesse total; a execução inicial com 16 casos não deve ser somada a ele.

Comandos executados em `services/nexus-core` (pytest fora do sandbox, para permitir
IPC e quedas controladas de subprocessos):

```sh
.venv/bin/python -m pytest -q -ra \
  tests/test_package_online_decisions.py tests/test_package_gate.py \
  tests/test_package_repository.py tests/test_package_admin_commands.py \
  tests/test_package_commands.py tests/test_package_command_execution.py \
  tests/test_package_control_online.py tests/test_package_control_commands.py \
  tests/test_package_control_review.py tests/test_package_catalog.py \
  tests/test_package_migration.py tests/test_package_execution_migration.py \
  tests/test_package_journal.py tests/test_package_execution.py tests/test_plugins_api.py
.venv/bin/python scripts/export_plugin_contracts.py --check
.venv/bin/python scripts/export_capability_broker_schemas.py --check
.venv/bin/python scripts/export_assurance_schemas.py --check
```

Os três checks de schemas e `git diff --check` passaram. Não houve chamada a LLM
externo, teste físico ou alteração de frontend. Esta revisão está local, sem
commit/push; a CI remota ainda não foi executada para este diff.

## Próxima unidade

Resolver avaliações longas: estado de progresso recuperável e execução do harness
fora do lock operacional, com conclusão revalidada e shutdown seguro. O modelo
atual de stage/assess e suas janelas de interrupção não foram alterados por esta
entrega. Scheduler/budgets e integração ao lifespan dependem desse próximo bloco.
