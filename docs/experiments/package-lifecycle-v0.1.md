# Lifecycle local v0.1 — implementação da #25

Status: checkpoints C1/C2 implementados; instalação/ativação ainda não disponíveis.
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
| C3 — próximo | Gate de evidência, revisão e grants persistentes | Evidência vem do host; B1 não autoriza produto; pacote/spec/suíte incompatíveis rejeitados; aprovação pertence à versão exata |
| C4 | Ativação, safe state, quarentena e rollback | Slots atualizados atomicamente; snapshot verificado executado; cancelamento, sinal duplicado, crash e anterior corrompido cobertos |
| C5 | Catálogo/API, telemetria e ensaio local integrado | Estados/versões sem dados sensíveis; operações idempotentes; reuso sem Gemini; pacote humano percorre fluxo completo |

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

São critérios pendentes, não entregas concluídas pela instrumentação #33. Binding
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

## C2 — armazenamento recuperável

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
`approve` nem `activate`. Os estados de teste/aprovação/execução entram em C3/C4 com gates.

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

Use `--root /caminho/privado` **antes** do subcomando para uma raiz alternativa. Toda
invocação abre e reconcilia o repositório; saída JSON, exit code 0/1 para sucesso/erro.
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

Próximo checkpoint: **C3**, integrar evidência do host e revisão/grants vinculados à
identidade exata, sem habilitar ativação antes de C4. A #25 permanece aberta.
