# C5 — revisão A1 e plano de administração local

## Estado e evidências

- Base revisada: `10aa265`, branch `codex/c5-runtime-owner`.
- A CI dessa base teve 458 aprovados e 1 skip: [Assurance 34548646889](https://github.com/Krydelmany/nexus/actions/runs/34548646889).
- As correções deste review são posteriores àquela CI. Exigem nova validação Linux;
  o resultado anterior não certifica o diff atual.
- A1 oferece processo residente fake, status e shutdown. A2.1 está implementada
  localmente com schema 5, contratos, recibos e consulta, mas ainda sem CI Linux.
  A2.2 está implementada localmente no host, mas ainda sem CI Linux. A3 continua
  planejada e os comandos ainda não estão expostos pelo socket/CLI.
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

## Gate antes de A3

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
recibo permanece `accepted`; nenhum método de A2.1 chama o runtime. Falta validar
em Linux a concorrência entre repositórios e toda a matriz histórica antes de fechar.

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
as assinaturas anteriores. A2.2 permanece API interna confiável: socket e CLI não
aceitam estes comandos até A3.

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
dos commits de início e conclusão em activate/deactivate/rollback. Essa suíte ainda
precisa passar na Assurance antes de A2 ser declarada entregue.

## Entrega A3 — CLI de controle de versões aprovadas

- Encaminhar comandos explicitamente ao proprietário antes de `repository.open()`.
- Gerar/exibir o `request_id` antes do envio; permitir reuso do mesmo pedido e consulta.
- Expor precondições e mensagens que distinguem rejeitado, pendente, concluído e incerto.
- Timeout não cancela nem abre caminho para escrita offline.
- Preservar os comandos antigos no modo de manutenção e o catálogo observacional.
- Testar a CLI como subprocesso: sucesso, erro, desconexão, reinício e shutdown concorrente.

## Sequência posterior

1. **Entrega B:** stage/assess/review/approve/retire online, avaliação longa fora de
   transação, concorrência limitada e conclusão condicionada à revisão atual.
2. **Scheduler e budgets:** deadlines monotônicos sem overlap/burst; definir escopo
   de limites persistidos antes de renovar ou reconstruir contadores.
3. **Lifespan:** ligar explicitamente ao aplicativo com startup/shutdown governados.
4. **Ensaio pareado:** B1 restrito ao harness e evidência B2 sem aprovação fictícia.

## Esforço e disciplina de execução

Estimativa reavaliada para o trabalho restante da Entrega A:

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

Validar A2.2 em Linux antes de A3. Scheduler e
aprovação online não entram como atalhos dentro dessas fatias.
