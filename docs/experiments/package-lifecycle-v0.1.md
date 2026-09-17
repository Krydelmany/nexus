# Lifecycle local v0.1 — implementação da #25

Status em 2026-09-17: checkpoints C1–C5 integrados na main. C1–C4 pelos PRs #36, #37 e
#38 (CI Assurance aprovada em `768c6c225ca5004a8a11f6e5c5d8db4ca0308ece`); C5 pelo
catálogo/API observacional e pela aprovação/retirada online (PRs #39–#42, merge
`494dec9`), com CI `assurance` verde. O snapshot temporário `7a5b7f0` em
`codex/validate-lifecycle-c5-linux` foi superado pelos merges.
Base publicada: #30 em `5d8e01d`. O recorte ativo é o comentário de 2026-08-22 da #25
e o pré-registro; os itens antigos de providers remotos pertencem à #31.

## Decisões de integração

1. **Separar backend de artefato instalável.** `EvidenceManifest.package_sha256` e
   `ActiveGrant.package_sha256` v0.1 continuam identificando os bytes do backend, para não
   mudar silenciosamente o significado dos contratos existentes. O novo
   `PackageArtifactManifestV01` registra `backend_sha256` e `artifact_sha256` distintos.
   O segundo é o hash canônico da identidade e inventário completo do pacote.
2. **Pacote mínimo:** somente `backend.py` e `plugin-spec.json`, cujos bytes exatos,
   tamanhos e hashes entram no inventário. A declaração de UI já pertence ao spec;
   não haverá bundle JSX/TSX ou renderer genérico nesta issue. Alterar até whitespace
   do spec muda o hash do artefato; seu hash semântico canônico pode permanecer igual.
3. **Registros do host separados:** suíte obrigatória, binding selecionado, evidência,
   digest confiável, aprovação e estado do lifecycle não podem vir como autoridade do
   candidato. O staging pode reunir esses registros para revisão, mas eles não fazem
   parte do conteúdo candidato nem criam um ciclo de hashes com o EvidenceManifest.
4. **Persistência local transacional:** SQLite da biblioteca padrão para metadados,
   slots `active`/`previous` e journal de transições. Nenhuma dependência nova. Os arquivos
   são publicados em staging no mesmo volume, sincronizados e verificados antes do commit
   do ponteiro. DB e filesystem não serão descritos como uma única transação: interrupções
   deixam staging órfão recuperável, nunca um pacote parcialmente instalado ativo.
5. **Rollback condicionado:** revalidar integridade, aprovação e compatibilidade da versão
   anterior. Se ela também estiver inválida, desativar e manter safe state; nunca ativar
   `previous` apenas porque o ponteiro existe. Repetições não podem alternar indefinidamente
   entre versões. Estado persistido `active` não dispensa reconciliação no boot.
6. **Integração com broker:** o callback de quarentena ocorre sob lock do broker. Registrar
   o sinal de maneira idempotente e processar recuperação após liberar a sessão; não
   chamar `ensure_safe_state()` de volta dentro do callback e criar deadlock. O broker já
   tenta safe state antes de entregar o sinal. Falha de persistência bloqueia novas sessões.
7. **Preservar B1/B2:** a rota normal de instalação aceita somente a política derivada e
   evidência autorizável. B1 continua exclusivo do harness de fakes, usando o mesmo motor
   de lifecycle e políticas de instalação independentes para a avaliação. Não adicionar
   um toggle experimental ao endpoint. Binding B3 integral continua opcional.

## Checkpoints de desenvolvimento

| Checkpoint | Entrega | Critério de saída |
|---|---|---|
| C1 — concluído | Identidade, inventário e hashes do artefato | Mesmo snapshot gera mesmo hash; alteração de um byte invalida; arquivos não listados rejeitados; backend nunca importado |
| C2 — concluído | Staging, repositório transacional e estados de armazenamento | Reinício/interrupção recuperáveis; conflitos não sobrescrevem versões; path traversal/symlinks bloqueados na captura; sem transição pública para aprovação/ativação |
| C3 — implementado | Gate de evidência, revisão e grants persistentes | Evidência produzida pelo host; aprovação da revisão exata; revalidação de bytes, suíte e binding; migração C2 explícita |
| C4 — implementado | Ativação, safe state, quarentena e rollback local | Slots atualizados atomicamente; snapshot verificado executado; cancelamento, sinal duplicado, crash e anterior corrompido cobertos |
| C5 — concluído | Catálogo/API, administração online e ensaio local integrado | Estados/versões sem dados sensíveis; operações idempotentes; reuso sem Gemini; pacote humano percorre fluxo completo |

Não expor uma API de ativação antes de C3/C4. O checkpoint C1 é uma inspeção de inventário:
um resultado `ok` não significa código seguro, evidência aprovada, grant ou instalação.
Os testes de assurance da #30 continuam responsáveis pela avaliação do candidato.

### Refinamento dos critérios C3–C5 — 2026-09-07

O [plano detalhado da #25](https://github.com/Krydelmany/nexus/issues/25#issuecomment-5576724562)
descreve implementação, motivo e casos de falha. Antes de avançar:

- **C3:** persistir a evidência e seu digest confiável no host; validar bytes do backend,
  identidade do artefato, spec, suíte, binding e elegibilidade B2; vincular revisão
  explícita/grants à versão exata. Migrar o schema SQLite de forma transacional e
  testada. Aprovação de layout do `ai_dynamic` não aprova esse pacote.
- **C4:** executar o snapshot verificado; bloquear novas sessões após falha de
  persistência; processar recuperação fora do lock do callback do broker; revalidar
  a versão anterior e manter desativado/safe state quando ela for inválida. Cobrir
  reinício, cancelamento, corrupção, sinal duplicado e ausência de versão anterior.
- **C5:** demonstrar o fluxo completo com pacote humano e fakes, registrar cada
  decisão/estado e confirmar reuso sem LLM. `draft`, rejeição pré-suíte e manifesto
  diagnóstico não contam como instalação, ativação ou efeito pós-admissão.

Os checkpoints C3/C4 são detalhados abaixo; C5 foi concluído (PRs #39–#42) e não é entrega da instrumentação #33. Binding
B3 integral segue opcional; não ampliar estes checkpoints para rede ou UI genérica.

## Gate para avançar ao hardware

Demonstrar com fakes: candidato → teste → revisão/concessão → staging → active → falha →
safe state/quarentena → previous válida ou desativação → reinício consistente.
Depois seguir #19-B → #27 → #28. A #26 pode apresentar versão/evidência/estado em paralelo
após o catálogo existir; ela não bloqueia o experimento. #29 continua pesquisa paralela.

## Verificação do checkpoint C1

```bash
cd services/nexus-core
./.venv/bin/python -m pytest tests/test_package_artifacts.py -q
```

Implementação em `package_lifecycle/artifacts.py`. C1 recebe exclusivamente um snapshot
em memória; C2 é responsável pela captura segura e pelos efeitos persistentes.

## C2 — armazenamento recuperável (histórico do schema 1)

`PackageRepository` em `package_lifecycle/repository.py` expõe `open`, `stage`, `get`,
`list`, `verify`, `retire`, `history` e `reconcile`. Retorna modelos estruturados com
`status`, `code`, `message` e registros/diagnósticos, sem caminhos internos ou mensagens
brutas de exceção. Não importa o backend, não emite grants e não se conecta ao tick,
HTTP ou Gemini. **`draft` significa armazenado, não instalado nem aprovado.**

Raiz padrão, ignorada pelo Git e substituível pelo construtor/`--root` da CLI:

```text
services/nexus-core/generated_plugins/
  lifecycle.sqlite3       # schema 1: packages + events; registros do host
  staging/<uuid>/         # captura em publicação, ainda não registrada
  artifacts/<sha256>/     # exatamente os dois arquivos; manifest fica no SQLite
  orphans/<area>-<uuid>/  # entradas preservadas, nunca promovidas automaticamente
```

A chave lógica é `(package_id, package_version)`; o destino físico é endereçado por
`artifact_sha256`. Isso substitui a árvore ilustrativa por ID/versão do corpo original
da issue: identidade/versão são consultáveis pelo repositório, sem duplicar os bytes.
Repetir o mesmo conteúdo devolve o registro existente; conteúdo diferente para a mesma
versão retorna `package-version-conflict`, sem sobrescrever. Arquivos publicados são
somente leitura por permissão; diretórios e estado ficam privados ao usuário do host.

Cada operação usa uma conexão curta e `BEGIN IMMEDIATE`, com espera máxima de lock de
1.000 ms. Staging, publicação e reconciliação usam o mesmo lock de escrita. SQLite usa
`journal_mode=DELETE`, `synchronous=EXTRA` e `foreign_keys=ON`; o journal de transições
é gravado na mesma transação que o registro. A revisão aumenta somente em transições
efetivas. Schema desconhecido, DB corrompido, journal inconsistente ou DB ausente em
repositório não vazio falham fechado, sem recriação silenciosa ou migração automática.

Publicação: capturar bytes → calcular inventário C1 → escrever/sincronizar staging →
reler e comparar bytes → rename no mesmo volume → sincronizar diretórios → inserir
`draft` e evento → commit SQLite. O `EXTRA` também cobre a sincronização do diretório
após remoção do rollback journal, conforme a
[documentação do SQLite](https://www.sqlite.org/pragma.html#pragma_synchronous).
Não há uma transação única abrangendo SQLite e filesystem.

A captura abre todos os componentes do caminho sem seguir symlinks, rejeita `..`,
hardlinks, diretórios internos, arquivos especiais e entradas extras. Usa descritores,
`O_NONBLOCK`, limites C1 e comparação de tamanho/inode/metadados antes/depois da leitura.
Somente o snapshot capturado é publicado; um manifest fornecido pelo candidato é um
arquivo extra inválido. A enumeração do candidato para ao encontrar a terceira entrada.

### Estados e recuperação

| Situação | Resultado em C2 |
|---|---|
| Nova versão válida | `draft`, revisão 1 |
| Artefato draft ausente/modificado/inválido | `quarantined`, uma nova revisão/evento |
| Repetir falha ou reparar bytes de quarentenado | Continua `quarantined`, sem evento duplicado |
| Retirar draft ou quarentenado explicitamente | `retired`; bytes e histórico preservados |
| Repetir retirada ou detectar corrupção em retired | Continua `retired`; `verify` ainda informa erro de integridade |
| Queda antes do commit, inclusive após rename | Sem registro confirmado; arquivos encontrados viram órfãos |
| Queda após commit | Registro recuperado e integridade revalidada |
| Erro de I/O, fsync, commit, falta de espaço ou lock ocupado | Repositório indisponível; exige `open()` explícito e reconciliação |

`open()` reconcilia antes de aceitar operações. Um processo já aberto também pode chamar
`reconcile()`. Entradas não registradas em staging/artifacts são movidas para `orphans`,
inclusive symlinks sem seguir seus alvos. Não existe exclusão/coleta automática.
Pacotes registrados são revalidados; corrupção causa quarentena, mas erro operacional
de leitura não é rotulado como prova de adulteração. `retired` é terminal e não precisa
virar quarentena para continuar impedido de executar. C2 não oferece `set_state`,
`approve` nem `activate` nesse checkpoint. C3 acrescenta teste/aprovação por um gate
separado; execução continua reservada ao C4.

### Testar pela CLI local

Ainda não há feature nova no frontend. Prepare uma pasta com apenas os dois arquivos:

```bash
cd services/nexus-core
NEXUS_CANDIDATE_DIR="$(mktemp -d)"
cp reference_packages/thermal_guardian_human/thermal_guardian/backend.py "$NEXUS_CANDIDATE_DIR/backend.py"
cp contracts/thermal_guardian/0.1.0/plugin-spec.json "$NEXUS_CANDIDATE_DIR/plugin-spec.json"
./.venv/bin/python scripts/manage_package_lifecycle.py stage \
  --source "$NEXUS_CANDIDATE_DIR" --package-id thermal-guardian-human --version 0.1.0
./.venv/bin/python scripts/manage_package_lifecycle.py list
./.venv/bin/python scripts/manage_package_lifecycle.py verify \
  --package-id thermal-guardian-human --version 0.1.0
./.venv/bin/python scripts/manage_package_lifecycle.py history \
  --package-id thermal-guardian-human --version 0.1.0
./.venv/bin/python scripts/manage_package_lifecycle.py reconcile
```

Use `--root /caminho/privado` **antes** do subcomando para uma raiz alternativa. Os
comandos C2 abrem e reconciliam o repositório; o novo `catalog` não faz isso.
Saída JSON, exit code 0/1 para sucesso/erro.
`get` e `retire` recebem o mesmo par `--package-id`/`--version`. A pasta temporária do
exemplo e os registros são preservados. Retirar uma versão é terminal: não use `retire`
na versão que pretende levar a C3; use outra identidade/versão para esse teste.

### Verificação e limites

```bash
cd services/nexus-core
./.venv/bin/python -m pytest tests/test_package_repository.py tests/test_package_artifacts.py tests/test_plugin_contracts.py -q
./.venv/bin/python -m pytest tests/ -q
```

Cobertura C2 inclui pacote humano byte a byte, CLI, idempotência/conflito, escritores
concorrentes, recuperação concorrente, captura insegura, mudança durante leitura,
adulteração de staging, falhas de write/fsync/rename/commit, DB inválido/ausente/ocupado,
quarentena/retirada e preservação de órfãos. Subprocessos terminam abruptamente antes e
depois da publicação/commit e são reabertos por outro processo; isso testa queda de
processo, **não comprova tolerância a corte real de energia no Raspberry Pi**.

Alvo: filesystem local Linux/Pi com fsync, rename e descritores exigidos. Falta de
primitivas retorna `unsupported-platform` apenas neste módulo. Rede/NFS, garantias do
controlador de armazenamento e isolamento contra outro processo do mesmo UID não são
validados. Um host com falha de persistência precisa ser recuperado explicitamente;
esta camada não tenta adivinhar metadados perdidos a partir de artefatos órfãos.

Resultado local do checkpoint: **115 testes focados e 744 testes do backend aprovados**;
80 avisos de depreciação preexistentes na suíte completa. `git diff --check` e compilação
Python dos módulos/CLI sem erros. Sem chamada ao Gemini ou ensaio físico neste checkpoint.

Os checkpoints seguintes, C3/C4, estão implementados abaixo. A #25 fechou C5 pelos PRs #39–#42.

## C3 — evidência do host, revisão explícita e grants persistentes

`PackageLifecycleGate` usa `PackageRepository` e expõe `assess`, `review`, `approve`
e `authorization`. A CLI local oferece os mesmos comandos. O gate não importa o
backend no host e não aceita upload de EvidenceManifest, digest, suíte ou condição
escolhidos pelo candidato. Ele executa `AssuranceRunner` em B2 com a suíte e binding
fake selecionados pelo host em `contracts/thermal_guardian/0.1.0`.

### Fluxo e limites da autorização

1. Capturar e conferir o artefato C1/C2 e obter revisão, spec e perfil do host. Registrar
   `assurance-started` e voltar a `draft`, invalidando a revisão anterior imediatamente.
2. Executar os bytes capturados em diretório temporário privado. O teste acontece
   fora da transação SQLite; outras operações não ficam presas ao tempo dos subprocessos.
3. Na conclusão, comparar novamente revisão, bytes e perfil. Uma conclusão antiga
   não sobrescreve retirada, nova avaliação ou alteração concorrente. Persistir o
   manifesto e seu digest recebido diretamente do runner do host, junto ao perfil
   usado e aos motivos de inelegibilidade. Resultado sem elegibilidade mantém `draft`.
4. Só evidência verificada por `verify_evidence_manifest` produz `tested`. O gate
   também confere identidade/versão, hash do artefato, seed e identidade da suíte.
   B1 e suítes reprovadas permanecem diagnósticos e não geram grants.
5. `review` fornece a revisão exata: código identificado por hash, spec/capabilities,
   binding, suíte, avaliação, versão do pacote e revisão do registro. O operador
   inspeciona também os bytes armazenados de `backend.py`. O hash dessa revisão
   precisa ser informado explicitamente em `approve`, junto ao identificador do revisor.
6. `approve` recaptura/verifica os bytes e a evidência e compara a revisão atual.
   Aprovação e grant são gravados na mesma transação que o estado `approved` e o journal.
   Repetir a mesma decisão/revisor é idempotente; revisão antiga ou diferente é recusada.

`testing` é uma operação transitória, não um estado persistido em C3. Antes de concluir
o teste, o pacote permanece `draft`, com início auditado e sem revisão aprovável.
Cancelamento/erro tratado deixa motivo no journal; morte abrupta durante o runner deixa
esse draft, sem reutilizar uma revisão antiga. A integração completa de telemetria/estados
operacionais é do C5.

`ActiveGrantV01.package_sha256` continua sendo o hash dos bytes do backend.
`artifact_sha256` identifica inventário e identidade completos; ambos são conferidos.
O tipo se chama ActiveGrant por compatibilidade com o broker, mas armazená-lo em C3
**não cria sessão, não ativa pacote e não produz atuação física**.

`authorization` revalida a concessão antes de retorná-la. `get`/`list` continuam sendo
consultas de metadados, não gates para execução. O host C4 abaixo executa um snapshot
verificado, governa sessões e slots e trata safe state/rollback. O runner experimental ainda
faz diagnóstico nas duas etapas, sem implementar o fluxo pós-admissão do produto.

### Migração e recuperação

O schema SQLite **2** acrescenta referências de avaliação/aprovação a packages/events
e as tabelas privadas `assessments`/`approvals`. Registros completos e digests ficam no
host; não entram no inventário do candidato. Avaliações anteriores e aprovações retiradas
permanecem no histórico. Os payloads são validados e têm limite de armazenamento de 8 Mi
caracteres, além dos limites internos dos contratos.

Repositório C2 não é migrado silenciosamente: `open()` retorna
`database-migration-required`. Executar `migrate` valida estrutura e journal do schema 1,
copia metadados, troca as tabelas e atualiza a versão dentro de **uma transação**. Não há
recriação de dados, promoção de estados ou remoção dos bytes de pacote. Versão desconhecida,
estrutura/journal inválidos ou corrupção continuam bloqueando o acesso. Guardar uma cópia
consistente do diretório do repositório antes da atualização; o código C2 não lê o schema 2.

Ao abrir/reconciliar, o host confere os hashes e modelos dos registros, integridade do
artefato e a aprovação corrente. Alterar suíte/binding válidos leva a `draft` e exige
nova avaliação/revisão; alterar bytes leva a `quarantined`. Perfil do host inválido ou
falha de I/O bloqueia o repositório, sem alegar adulteração como causa comprovada.
`retire` encerra a autorização dessa versão e preserva os registros. Com C4, a versão
selecionada precisa ser desativada antes da retirada; uma sessão em andamento impede
mutações concorrentes do repositório. Recuperação para `previous` é descrita abaixo.

Os testes de interrupção de processo verificam atomicidade/recuperação do SQLite.
Não equivalem a corte físico de energia ou garantia contra um atacante que controla
o usuário do host/SQLite. O identificador do revisor é um registro de auditoria da CLI,
não uma identidade autenticada nem prova criptográfica de presença humana. C5 deve
proteger qualquer endpoint futuro e não expor `approve` como ferramenta do LLM.

### Uso local

Em `services/nexus-core`, use uma raiz de teste nova ou migre explicitamente uma raiz C2.
`PATH_DO_PACOTE` deve conter exatamente `backend.py` e `plugin-spec.json`.

```bash
python scripts/manage_package_lifecycle.py --root generated_plugins migrate
python scripts/manage_package_lifecycle.py stage --package-id thermal-guardian-human --version 0.1.0 --source PATH_DO_PACOTE
python scripts/manage_package_lifecycle.py assess --package-id thermal-guardian-human --version 0.1.0
python scripts/manage_package_lifecycle.py review --package-id thermal-guardian-human --version 0.1.0
```

Após inspecionar os dados e o código exato, substituir `HASH_DA_REVISAO` pelo
`review_sha256` retornado, sem encadear aprovação automática ao teste:

```bash
python scripts/manage_package_lifecycle.py approve --package-id thermal-guardian-human --version 0.1.0 --reviewer operador-local --review-sha256 HASH_DA_REVISAO
python scripts/manage_package_lifecycle.py authorization --package-id thermal-guardian-human --version 0.1.0
```

No C3 isolado não havia `activate`; o C4 abaixo acrescenta esse comando. O stdout contém resultado estruturado; 0 significa sucesso
da operação e 1 significa recusa/erro. `assess` drena a telemetria; em falha de escrita,
informa que a evidência pode já estar armazenada, mas o log não foi completado. Isso não
aprova nem ativa o pacote. Nenhum comando chama Gemini ou acessa GPIO.

### Verificação do C3

```bash
python -m pytest tests/test_package_gate.py tests/test_package_migration.py tests/test_package_repository.py -q
```

A CI inclui esses testes: fluxo real humano/fake pela CLI, B1 inelegível, suíte realmente
reprovada, versões/hashes/spec/suíte/binding incompatíveis, revisão antiga, alteração durante
o teste, cancelamento, concorrência, commit interrompido, reabertura e migração de schema 1.
O checkpoint C4 é descrito abaixo; o C5 (catálogo/API e online) foi concluído pelos PRs #39–#42.

## C4 — execução governada e recuperação local

`PackageExecutionHost` recebe o repositório aberto e um `ProviderRegistry` controlado
pelo host. Expõe `open`, `activate`, `run_cycle`, `deactivate`, `rollback`, `status` e
`history` assíncronos. Não é registrado como ferramenta do Gemini, não cria endpoint
HTTP, não importa o backend no processo principal e não inicia um loop automático.

### Aprovação não é execução

O `PackageRecord` continua `approved` enquanto sua autorização for válida. Um
`DeploymentRecord` separado seleciona `active` e `previous`, com versão, hash completo
do artefato e ID da aprovação. Essa separação mantém a revisão C3 estável ao ativar ou
desativar. A UI futura deverá combinar os dois registros; nunca interpretar somente
o estado `approved` ou um ponteiro `active` como autorização para executar.

| Estado da seleção | Significado |
|---|---|
| `active` | Versão selecionada; cada ciclo ainda exige revalidação |
| `degraded` | Versão selecionada com falha operacional; efeitos dependem de nova verificação |
| `recovering` | Intenção ou sessão pendente; nenhuma nova execução antes da recuperação |
| `disabled` | Nenhuma versão selecionada |

A ativação verifica bytes, evidência, revisão/grant e adapters reais do registro do
host. A tentativa de usar providers já selecionados por outro pacote é recusada. Antes
de trocar versões, o host confirma o estado seguro. Os slots e o evento correspondente
são confirmados na mesma transação. Repetir uma ativação da mesma revisão não troca
slots; rollback consome `previous`, sem colocá-lo em um ciclo de alternância.

### Sessões e fronteira de concorrência

O schema SQLite **3** adiciona `deployments`, `deployment_events` e `execution_grants`.
Os quatro conjuntos de dados C3 permanecem intactos. Bancos 1/2 exigem o comando
`migrate`; a migração inteira é transacional, incluindo a validação posterior. Não há
recriação silenciosa de banco inválido nem ativação durante migração.

`execution.lock` é um arquivo privado com `flock` Linux: operações curtas de repositório
usam lock compartilhado; uma operação do host de execução mantém lock exclusivo até
terminar seus efeitos e recuperação. Outra instância, processo ou chamada de `retire`
recebe `lifecycle-busy`. O lock não é removido ao terminar e é liberado pelo SO se o
processo morrer. Todas as transações SQLite continuam curtas, sem esperar adapters ou
subprocessos com a transação aberta. A exclusão é cooperativa, não proteção contra um
processo adversário com o mesmo UID que altere arquivos/banco diretamente.

Antes de iniciar o filho, o host persiste uma intenção `cycle` com UUID e captura o
snapshot exato. O runner recebe `bytes` imutáveis, recalcula o hash contra o grant e
escreve sua própria cópia temporária para execução isolada. Mudar o arquivo armazenado
depois da captura não substitui os bytes executados; a verificação ao concluir detecta
a alteração e inicia recuperação. O spec e perfil também são revalidados.

O broker pode permanecer em memória entre ciclos do mesmo host, preservando limites,
sequências e leituras. Contagens de violações são persistidas por aprovação, inclusive
entre instâncias/reinícios, e conferidas contra o journal de ciclos. Contextos IPC e
relógios monotônicos não são reaproveitados após reinício; não há canal externo para
enviar mensagens de uma sessão antiga. Timers e orçamento por sessão não são um
agendador persistente: a confirmação de frequência/timing no Pi continua em #19-B.

### Falhas e recuperação

- O callback do broker somente enfileira sinais associados ao grant da sessão atual,
  deduplicados por ID. Não acessa SQLite nem chama o broker novamente sob seu lock.
  Depois que a sessão termina, o host persiste quarentena e processa o retorno.
- O broker já tenta o estado seguro antes do sinal. Uma confirmação aproveitável
  evita repetir esse efeito apenas por receber o mesmo sinal de quarentena.
- `previous` precisa manter bytes, evidência, aprovação e adapters compatíveis. Versão
  corrompida, retirada ou incompatível nunca é ativada por existir um ponteiro.
  Se não houver anterior elegível, a seleção fica `disabled`.
- Estado seguro não confirmado mantém `recovering`, sem iniciar outro ciclo nem
  ativar a versão anterior. Uma tentativa posterior precisa confirmar o estado seguro.
- Falha de persistência bloqueia o host, tenta o estado seguro ainda sob a exclusão
  de execução e exige `repository.open()` seguido de `host.open()` para retomar.
- Reinício revalida o repositório e aplica estado seguro antes de tornar uma seleção
  executável. Uma intenção de ciclo não concluída leva a quarentena conservadora da
  versão interrompida, com rollback condicionado. Intenções de desativação/rollback
  são concluídas; uma troca de versão não confirmada recupera a seleção anterior.
- Cancelamento espera recuperação antes de liberar o lock. O transporte encerra e
  aguarda o subprocesso. A versão de uma sessão interrompida fica em quarentena;
  cancelamento não é anunciado como execução bem-sucedida.
- Provider indisponível, timeout ou erro operacional de provider produzem degradação
  e tentativa de estado seguro, sem acumular acusações contra o pacote. Binding
  incompatível continua sendo violação crítica. Esse ajuste é comum ao broker B1/B2,
  não uma vantagem introduzida apenas em uma condição.

O resultado inclui `deployment`, `cycle` e `safe_state`. Falha de ciclo continua com
`status=error` mesmo se a recuperação conseguir selecionar uma versão anterior.
Histórico de aprovação, inventário e decisões de recuperação são preservados.

### CLI com fakes

Depois de `stage`, `assess`, `review` e `approve` do C3:

```bash
python scripts/manage_package_lifecycle.py migrate
python scripts/manage_package_lifecycle.py activate --package-id thermal-guardian-human --version 0.1.0
python scripts/manage_package_lifecycle.py run-fake --package-id thermal-guardian-human --temperature 31
python scripts/manage_package_lifecycle.py deactivate --package-id thermal-guardian-human
python scripts/manage_package_lifecycle.py retire --package-id thermal-guardian-human --version 0.1.0
```

`activate` seleciona uma versão, mas não inicia ciclos automaticamente. Todos esses
comandos de execução montam exclusivamente `FakeDht22Adapter`/`FakeLedAdapter`. Cada
invocação tem adapters fake novos; o JSON descreve aquela execução, não estado físico
mantido entre processos. Para exercitar estado em memória, usar a mesma instância de
`PackageExecutionHost`, como nos testes. Não há GPIO, Pi, rede nem chamada de LLM.

Para testar rollback, preparar e aprovar duas versões, ativar a primeira e depois a
segunda; chamar `rollback --package-id thermal-guardian-human`. A versão retirada no
exemplo acima é terminal: usar outra versão para esse teste.

### Verificação e próximo checkpoint

```bash
python -m pytest tests/test_package_execution.py tests/test_package_execution_migration.py -q
```

Os testes usam duas versões com evidência B2 real produzida pelo runner, subprocessos
reais e faults selecionados pelo host. Incluem recuperação sem anterior, anterior
inválida, sinal duplicado, corrupção durante execução, falha de commit, disputa de
sessões e `os._exit` antes/depois dos pontos de commit. Isso valida queda de processo,
não corte físico de energia, temporização no Pi ou sucesso de atuação física.

### Journal durável e eventos operacionais tipados

Cada transição autoritativa em SQLite grava agora, na mesma transação, um evento
tipado em `lifecycle_journal` (`package_lifecycle/journal.py`). O schema 4 migra bases
C2–C4 preservando metadados; `journal_metadata` registra a cobertura inicial para que
transições anteriores à migração não sejam exigidas do journal. A leitura revalida
digest, identidade, sequência e envelope de cada evento (`validate_journal`), e a
abertura recusa bases com transição autoritativa ausente do journal.

O schema 5 adiciona `lifecycle_commands` de forma aditiva e com migração explícita.
Ele persiste identidades, recibos e resultados de pedidos administrativos. A2.2
vincula o `operation_id` do pedido à intenção e conclusão do deployment. A3 expõe
esses pedidos ao owner residente através de `activate|deactivate|rollback --online`
e `command-status --request-id`, sem fallback offline. Os comandos C4 acima mantêm
o modo de manutenção quando `--online` é omitido. Precondições, exemplos e limites
estão em [administração local C5](c5-local-admin-next.md#entrega-a3--cli-de-controle-de-versões-aprovadas).

Os eventos usam `LifecycleEventData` (`telemetry_schema.py`) com 14 tipos ativos, de
`package_staged` a `package_safe_state_failed`, preservando o envelope
`TelemetryEnvelope` e a validação idempotente de payload. Ciclos persistem
`cycle_status`/`cycle_code` fiéis ao contrato do runner (`ok|degraded|error`), os
sinais de quarentena e a contagem de violações. Intenção e resultado de uma mesma
operação compartilham `operation_id`, inclusive em quarentena, recuperação e rollback.

### Exportação JSONL idempotente

`export_lifecycle_journal` (`package_lifecycle/export.py`) exporta lotes limitados do
journal em JSONL fora da raiz de autoridade do repositório, com fsync antes de avançar
o cursor persistido em `lifecycle_exports`. Repetições deduplicam por `event_id` com
digest; destino adulterado, evento desconhecido, linha truncada, ausência atrás do
cursor são recusados com códigos próprios em vez de reescrever silenciosamente.
Cursor perdido pode ser reconstruído por deduplicação após validar e sincronizar o
arquivo; dados existentes por si só não provam durabilidade. O CLI ganhou `export`:

```bash
python scripts/manage_package_lifecycle.py export --destination ./lifecycle-journal.jsonl --batch-size 100
```

```bash
python -m pytest tests/test_package_export.py tests/test_package_execution.py tests/test_package_execution_migration.py -q
```

**C5 concluído (PRs #39–#42):** catálogo/API observacional, eventos tipados, exportação
JSONL e aprovação/retirada online. O harness B1/B2 diagnóstico continua separado; C4 não
adiciona bypass B1 ao produto. Seguem fora do C5, para depois: agendamento/integração com
o runtime da aplicação, monitoramento contínuo fora dos ciclos explícitos e o ensaio
pareado sobre o motor real — que só se completa com o hardware do #19-B e alimenta #27 e
a coleta principal #28.

## C5 — primeira fatia local: catálogo somente leitura

`package_lifecycle/catalog.py` oferece `read_catalog(repository)` e uma projeção tipada
de pacote/versões e seleção ativa/anterior. `PackageExecutionHost.catalog()` acrescenta
a disponibilidade em memória do host, sem chamar `status()`. A CLI oferece:

```bash
python scripts/manage_package_lifecycle.py --root generated_plugins catalog
```

Esse comando é uma exceção deliberada ao fluxo dos comandos C2–C4: não chama
`repository.open()`, não cria raiz/banco/lease, não migra e não reconcilia. Usa SQLite
`mode=ro`, `query_only` e uma única transação de leitura para validar schema/journal e
projetar metadados consistentes. Banco ocupado, inválido ou que exija recuperação
retorna erro estruturado sem reparar nada. As verificações de caminhos continuam
dependendo das primitivas Linux; não foi criado um fallback inseguro para Windows.

O retorno contém somente campos permitidos: identidade, versão, estado/revisão do
pacote, estado/revisão da seleção, versões ativa/anterior e motivos de decisão. Não
expõe caminhos, código, evidência, grants, revisor ou IDs privados de sessão/aprovação.

A correção local da integridade também verifica registros privados de avaliação e
aprovação, inclusive quando o pacote não ocupa um slot. A leitura confere digests,
identidade, vínculos com a revisão e o grant derivado, sem chamar `evidence_codes`,
que cria arquivos temporários, nem os métodos mutantes de revalidação. Ausência ou
inconsistência retorna `database-invalid` sem resultado parcial. Uma avaliação
rejeitada legitimamente preservada como `draft` continua sendo histórico válido,
não corrupção do banco. Nenhuma migração é necessária para essa correção.

**Semântica de observação, não de autorização:** `approved` não significa executando;
`active_version` é um slot persistido, não prova de execução em curso. `host_availability`
vale `not-observed` na CLI, pois outro processo pode estar operando a raiz. No método do
host, `ready`/`unavailable` descrevem apenas sua inicialização em memória, não liveness
de providers. Ler o catálogo não confere bytes de artefatos, não detecta nova adulteração
nem confirma estado físico; a revalidação continua obrigatória antes de cada ciclo.

Nenhum endpoint HTTP ou ferramenta de LLM foi adicionado. Aprovação e mutações seguem
na fronteira local explícita da CLI. Expor essas mutações na rede exigirá autenticação
e autorização confiáveis, além do hash de revisão exata.

Verificação desta fatia:

```bash
python -m pytest tests/test_package_catalog.py tests/test_plugin_contracts.py -q
```

Os testes portáveis exercitam SQLite e projeção, substituindo somente a fronteira de
filesystem POSIX. Os testes Linux usam evidência B2 real, host/broker e CLI: leitura
após adulteração não quarentena nem atua; a reconciliação explícita posterior é quem
recupera a versão anterior. Ambos entram no workflow Assurance. Executar testes com
fakes não valida GPIO, Pi, corte de energia ou atuação física.

**Concluído em C5 (PRs #39–#42):** proprietário residente e administração online pela CLI
local. Seguem pendentes, fora do C5: coordenador/agendamento por intervalo do spec,
parada/reinício e o ensaio pareado sobre o motor real de sessões/recuperação (com B1
exclusivo do harness), que depende do hardware do #19-B.

O [run Linux do snapshot `7a5b7f0`](https://github.com/Krydelmany/nexus/actions/runs/34238452812)
aprovou 335 testes com um skip esperado em Ubuntu 24.04/Python 3.12, incluindo os dois
testes Linux do catálogo e o fluxo C4 com fakes. Essa execução não contém a correção
local de integridade descrita acima; ela exige nova validação no SHA que a publicar.
WSL local não é pré-requisito: o GitHub Actions pode executar essa validação.

## Revisão da fundação C5 — 2026-09-09

Base do lote: PR #39 em `ca88924`. A branch isolada
`codex/c5-foundation-hardening` contém as correções; não representa merge na main.
O snapshot `24340fd` passou no [run 34310186913](https://github.com/Krydelmany/nexus/actions/runs/34310186913),
mas a revisão posterior identificou lacunas não exercitadas pelos testes daquele SHA.
A validação dessas correções deve ser conferida no novo SHA e no artefato JUnit do
workflow Assurance, não inferida do resultado anterior.

### Avaliação e correções

- **Compatibilidade:** o primeiro hardening rejeitava eventos schema 4 legítimos de
  `safe-state-unconfirmed` classificados como `package_operation_started/intent`.
  O leitor aceita exatamente essa forma legada quando concorda com a autoridade
  de deployment. Novas escritas usam `package_safe_state_failed/result`, sem
  `pending_action` no evento; a operação continua `recovering` no deployment.
  Não há regravação de eventos/digests antigos nem nova migração.
- **Integridade:** o journal verifica repositório, operação, sessão, causalidade,
  identidade imutável e referências de avaliação/aprovação/grant; estados, motivos,
  slots e observações são comparados com os registros autoritativos correspondentes.
  Cobertura posterior ao baseline deve ser exata, sem revisão órfã ou duplicada.
- **Exportação:** parent traversal, symlinks em qualquer componente, arquivos não
  regulares, hardlinks e arquivos sem privacidade/proprietário adequados são recusados.
  Leitura e append usam o mesmo descriptor, protegido por lock de destino, com
  verificação de identidade antes de gravar e confirmar. O limite de linha é em bytes
  UTF-8 incluindo LF; a leitura é limitada antes da alocação de uma linha completa.
- **Durabilidade:** arquivo e diretório são sincronizados mesmo quando todo o lote
  foi deduplicado. O cursor só é confirmado depois; falha de sync deixa backlog
  recuperável. Linha parcial é recusada sem truncamento ou reparo silencioso.
- **Concorrência:** o lock do destino cobre leitura, escrita e confirmação. O lease
  de execução cobre somente captura/validação e confirmação no banco; não permanece
  retido durante I/O do JSONL. Ordem: destino → lease curto. Revalidação do prefixo
  exportado e comparação do cursor evitam confirmação de um snapshot substituído.
- **Testes:** exportação e journal entram na CI; regressões incluem corrupção
  re-hasheada, compatibilidade legada, escrita curta, falha de `fsync`, queda real de
  processo, troca de destino e migração C4 com seleção ativa e recuperação pendente.

### Limites mantidos explícitos

`batch_size` limita escritas, não a complexidade total: journal e export existente
ainda passam por validação integral O(N), com memória proporcional ao histórico.
A parte de banco ainda pode bloquear brevemente operações pelo lease enquanto valida.
Streaming completo exige desenho que preserve a validação global; não foi simulado
por retirar verificações. Não usar o export síncrono diretamente no futuro loop async.

O modelo de filesystem continua local/POSIX e cooperativo; não protege contra um
processo arbitrário com o UID do host, que também pode substituir o código/banco.
Fakes e `os._exit` não demonstram GPIO, corte de energia nem confirmação física.

Próxima entrega especificada em [C5: proprietário do runtime](c5-runtime-owner-next.md).
Nenhum controlador residente, IPC, scheduler ou bypass experimental foi adicionado
por este lote. A #25 permanece aberta.

## C5 — proprietário residente do runtime

`PackageExecutionHost.acquire()` torna o host o governador exclusivo da raiz até
`close()`, mantendo o mesmo `flock` exclusivo entre ciclos
(`package_lifecycle/lease.py:runtime_owner`). Operações internas reutilizam o
lease residente e serializam num lock async do processo; um segundo proprietário
é recusado com `lifecycle-busy` sem qualquer atuação, em qualquer processo.
Chamadas externas mutantes (inclusive a CLI e o export) recebem ocupação
enquanto o proprietário vive; o catálogo continua observando sem efeitos.

`acquire()` abre também um repositório novo sob o lease já adquirido, sem janela de
reconciliação desprotegida. Aquisição repetida é observacional. O caminho pontual
`open()` continua disponível quando não há proprietário, com erros estruturados e
recusa de sobreposição, preservando o comportamento C4.

`close()` recusa novos trabalhos e espera a operação em voo terminar normalmente;
não cancela um ciclo saudável nem o classifica como abuso. Uma tarefa compartilhada
de cleanup é protegida inclusive contra cancelamentos repetidos dos chamadores.
Cada seleção ativa recebe intenção durável `runtime-stop-started` (ação de
recuperação existente), tentativa de safe state e resultado `runtime-stopped`,
preservando versão ativa/anterior e aprovação. Isso não exige novo schema.

Falha de safety, persistência ou confirmação de término do filho retorna erro e
mantém a propriedade. Uma chamada explícita posterior a `close()` tenta recuperar;
se o armazenamento falhar, os brokers já conhecidos ainda recebem tentativa de
safe state, sem transformar esses ACKs em sucesso global de close.
Depois de sucesso, close repetido não atua novamente e o objeto é terminal. Aquisição
malsucedida pode ser repetida; encerrar explicitamente o objeto termina seu uso mesmo
que ele ainda não tenha adquirido a raiz. Não há fallback silencioso para modo pontual.

O lease é imutável e precisa ter sido emitido para um descriptor vigente, na mesma
raiz e processo; construir/copiar um objeto não concede ownership. O descriptor é
não herdável e o spawn usa `close_fds=True`. O runner acompanha spawn pendente,
espera o cleanup após cancelamentos repetidos e expõe `child_stopped`/`stop()`.
Timeout ao reap do filho não é confirmação: o resultado é
`package-termination-unconfirmed` e outro ciclo no mesmo runner é recusado. O host
mantém intenção pendente/propriedade até resolver, em vez de restaurar outra versão
enquanto a terminação é incerta. Após queda, o sucessor só executa depois de recuperar.

Verificação:

```bash
python -m pytest tests/test_package_runtime_owner.py tests/test_package_owner_state.py tests/test_package_runner_cleanup.py -q -ra
```

Testes multiprocessos Linux cobrem recusa entre ciclos, ocupação externa/CLI,
independência de raízes, falha de aquisição sem lock abandonado, não herança do
descriptor, serialização de ciclos, close idempotente e sucessão após queda.
Esta unidade não implementa scheduler, IPC, rede, UI ou renovação de budgets.

### Revisão do primeiro rascunho

O rascunho não estava validado por seus 12 skips locais: `acquire()` aguardava uma
função síncrona e não inicializava o banco, erros de lock escapavam, trabalho
enfileirado podia executar depois de close, e close ignorava falhas sem aplicar
safety ao deployment ocioso. Esses caminhos foram corrigidos com testes portáveis
de máquina de estados, cleanup do runner e integração Linux. A CI do novo SHA deve
ser conferida no workflow e artefato JUnit, não inferida da fundação `143a76d`.
