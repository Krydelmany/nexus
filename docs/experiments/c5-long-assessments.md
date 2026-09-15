# Avaliações longas no owner residente

Implementação local de 2026-09-15, após approve/retire online.

## Comportamento

`assess --online` mantém a identidade durável do pedido. A preparação grava,
na mesma transação, a invalidação da revisão anterior, o evento
`package_assessment_started` e o recibo `running`. A conclusão grava evidência,
estado da versão e recibo terminal atomicamente. Os recibos existentes não
ganham campos nem têm seus hashes reescritos.

O harness B2 roda fora da transação SQLite e do bloqueio operacional do host.
Status, revisão e desativação podem ser atendidos durante a avaliação. Existe
uma avaliação em voo por owner/raiz. Outro pedido recebe `assessment-busy`, sem
criar um recibo; uma duplicata exata acompanha o pedido original. Desconectar o
cliente não cancela a tarefa do host.

Ao concluir, a avaliação revalida revisão, manifesto, bytes e perfil. Uma retirada
concorrente permanece retirada: o resultado atrasado não restaura a versão nem
grava evidência para ela. Avaliação bem-sucedida continua sem conceder aprovação
ou selecionar execução.

Shutdown fecha admissões, cancela o harness e confirma o término de seus
subprocessos antes de liberar ownership. Se a confirmação falhar, mantém o owner
para uma nova tentativa de encerramento. Recibos incompletos são interrompidos
no encerramento ou na recuperação; não há retomada automática da avaliação.

## Compatibilidade e operação

O armazenamento passa do schema 5 para o 6. A estrutura das tabelas é preservada;
a mudança permite que um recibo `running` esteja vinculado a uma intenção de
avaliação, além das intenções de deployment existentes. A validação exige o
mesmo operation ID, pacote, versão e revisão esperada mais um.

A atualização é explícita. Com o owner parado, em `services/nexus-core`:

```bash
.venv/bin/python scripts/manage_package_lifecycle.py --root /caminho/do/catalogo migrate
```

A CLI, o catálogo e o startup não migram implicitamente um armazenamento antigo.
Para acompanhar o progresso, consultar o recibo pelo request ID do comando;
`running` significa avaliação em andamento, não execução do plugin no hardware.

## Verificação

`tests/test_package_long_assessments.py` cobre progresso consultável, status,
duplicatas, saturação, desconexão, retirada e desativação concorrentes, shutdown,
subprocesso sem término confirmado, falha de armazenamento, migração explícita e
quedas reais do processo antes/depois dos commits de preparação e conclusão.

Os testes reaproveitam outcomes produzidos pelo harness real com fakes e usam
barreiras assíncronas para controlar a concorrência. Os testes administrativos
existentes também exercitam a avaliação real pelo owner.

Na regressão local de Linux/Python 3.12, os 34 arquivos da Assurance resultaram
em **730 testes aprovados e 2 skips**, em 895,40 segundos. Os skips são o teste
real entre UIDs, que exige root, e o teste nativo de plataforma incompatível.
Os três exportadores de schemas (`export_plugin_contracts.py`,
`export_capability_broker_schemas.py`, `export_assurance_schemas.py`) passaram
com `--check`. Não houve chamada a LLM externo ou teste físico.

Após os ajustes finais de admissão e serialização da limpeza, **25 testes
focados passaram**, incluindo dois cenários adicionados depois da coleta da
suíte completa:

```bash
.venv/bin/python -m pytest -q -ra tests/test_package_long_assessments.py tests/test_package_owner_state.py tests/test_package_runner_cleanup.py
```

`git diff --check` e a compilação dos módulos Python alterados também passaram.

O workflow inclui o novo arquivo de testes e passa a permitir 25 minutos: a
regressão local sozinha levou 14min55s, próxima do limite anterior de 15 minutos,
que também incluía a preparação do ambiente. Isso não substitui a validação
remota de uma revisão publicada.

## Próxima unidade: limites persistentes antes do scheduler

A inspeção identificou que `CapabilityBroker._accepted_envelopes` começa em zero
ao criar um broker. O host restaura somente `violation_count` por aprovação.
Assim, iniciar agora um loop periódico ainda permitiria renovar o orçamento de
requisições ao reconstruir o broker ou reiniciar o processo.

O próximo bloco precisa definir e persistir consumo por autorização, descontar
antes de efeitos e tratar falhas/crash sem devolver consumo implicitamente.
Sequenciamento, replay e contagens por ciclo continuam separados desse consumo;
TTL de leitura permanece ligado à frescura da observação. Só então implementar
deadlines monotônicos, ausência de sobreposição/rajadas e atendimento dos comandos.
Scheduler, lifespan e validação física permanecem pendentes.
