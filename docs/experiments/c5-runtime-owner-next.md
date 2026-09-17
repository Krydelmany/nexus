# C5 — próximo passo: proprietário único do runtime

Status: implementação e revisão na branch `codex/c5-runtime-owner`, a partir de
`143a76d`. O checkpoint A2.2 `39babbc` tem CI Linux aprovada; A3 é um diff posterior.
Verificar CI Linux do novo SHA antes de integrar; não representa merge na main.
Origem: revisão da fundação do PR #39, branch `codex/c5-foundation-hardening`.
Fonte de estado e limites: [lifecycle v0.1](package-lifecycle-v0.1.md).

## Objetivo da próxima unidade

Um único host deve governar cada raiz durante toda a sua vida, inclusive entre
ciclos. Essa é a base para a decisão de produto já aprovada: administrar enquanto
o Nexus funciona, inicialmente pelo terminal local. A CLI deverá encaminhar os
pedidos ao proprietário; não haverá um segundo executor nem escrita concorrente
por fora. O canal de comandos será uma entrega posterior ao ownership.

Esta unidade não implementa scheduler, rede, UI, renovação de grants/budgets ou
administração IPC. Também não conclui C5.

## Gate de entrada

1. Conferir o SHA e a CI Linux das correções da fundação e o relatório JUnit.
2. Comparar PR #39, branch de hardening e worktrees locais sem reset/stash/rebase
   de trabalho alheio. Não reaplicar patches sobre arquivos já modificados.
3. Reproduzir a alternância atual de dois hosts entre ciclos: o lease atual cobre
   uma operação, não a vida de um controlador.
4. Apresentar o desenho de aquisição/liberação, estados, cancelamento, concorrência
   e compatibilidade antes de editar. Não redefinir uma invariante para passar testes.

## Arquivos e fronteiras

Em `services/nexus-core`:

- `package_lifecycle/lease.py`: aquisição exclusiva duradoura e handle interno.
- `package_lifecycle/repository.py`: bootstrap e operações internas sob o mesmo lease.
- `package_lifecycle/execution.py`: abertura, serialização, rejeição de novos trabalhos
  durante close e liberação idempotente.
- `package_runtime/runner.py`: verificar não herança do descriptor e término do filho;
  evitar refatoração do protocolo do candidato se não necessária ao ownership.
- `package_lifecycle/export.py`: considerar a ordem de locks já implementada; CLI
  export é operação administrativa, não equivalente ao catálogo read-only.
- `tests/test_package_execution.py` e nova suíte focada de ownership multiprocessos.

Não usar um booleano `active` ou a existência do arquivo como prova de exclusão.
O handle precisa corresponder à raiz, ao descriptor adquirido e a uma aquisição
vigente. O candidato nunca recebe esse handle.

## Contrato mínimo proposto

- Reutilizar o arquivo `execution.lock` existente, exclusivo durante a vida do host,
  para também excluir ferramentas antigas que respeitam o lease existente.
- Adquirir antes de qualquer reconciliação mutante; bootstrap e recuperação não podem
  acontecer numa janela sem propriedade exclusiva.
- Operações internas reutilizam o handle; não tentam readquirir `flock` no mesmo host.
- Serializar operações async dentro do processo. Raízes distintas permanecem independentes.
- Todos os descriptors são fechados em falha de startup. Não apagar/recriar lock como
  mecanismo de takeover. PID é informação diagnóstica, não autoridade.
- O descriptor não pode permanecer aberto no candidato após morte do host por herança.
- Depois de queda, a aquisição pelo sucessor não autoriza um ciclo antes da recuperação.
- `catalog` continua observando sem lock mutante, criação de banco ou reconciliação.
- Enquanto o IPC ainda não existe, comandos externos mutantes recebem ocupação
  estruturada. Não adicionar bypass transitório para manter uma CLI concorrente.

## Estados e encerramento desta unidade

Estados conceituais: fechado → adquirindo → recuperando → pronto → encerrando → fechado.
Falha sem confirmação de segurança permanece indisponível/pendente de recuperação.
Os nomes finais devem reutilizar o modelo existente sempre que possível.

Ao iniciar close: parar aceitação de trabalho; resolver a sessão; assegurar término
do subprocesso; aplicar safe state necessário; persistir conclusão ou pendência;
liberar ownership somente após o tratamento. Close repetido é idempotente.

Parada limpa não é `deactivate` nem abuso do pacote. Não limpar seleção/aprovação
apenas para liberar lock. Não declarar sucesso se o filho ou o estado seguro não
foram resolvidos. Uma queda pode liberar o lock no kernel, mas não torna o estado
persistido pronto: o próximo host precisa recuperar.

## Testes de aceite

| Caso | Resultado exigido |
|---|---|
| Dois hosts na mesma raiz, entre ciclos | Segundo recusado |
| CLI mutante enquanto proprietário vive | Ocupação, sem escrita/atuação |
| Catálogo durante um ciclo | Snapshot sem efeitos |
| Duas raízes | Operação independente |
| Falha depois de adquirir, antes de ficar pronto | Sem descriptor/task abandonado |
| Host morre com candidato criado | Descriptor não herdado; sucessor recupera |
| Lease de outra raiz ou já encerrado | Recusa estruturada |
| Close durante sessão e segundo cancelamento | Cleanup resolvido ou falha explícita |
| Close duas vezes | Nenhuma segunda atuação indevida |
| Reinício com operação pendente | Sem novo ciclo antes da recuperação |

Usar testes multiprocessos Linux, não somente mocks de lock. Testar fakes e subprocessos
reais sem Gemini/GPIO. Executar testes focados, regressão C4/C5, três checks de schemas
e CI do SHA novo; preservar os motivos dos skips.

## Continuação após ownership

Revisão da A1, evidências e plano detalhado de pedidos persistidos:
[C5 — administração local](c5-local-admin-next.md), incluindo evidência Linux A2.2
e o contrato implementado na A3. O restante deste plano preserva o recorte histórico
de ownership; não descreve todos os comandos disponíveis após A3.

1. **Comandos online locais:** A1 disponibiliza somente `serve --fake-providers`,
   `runtime-status` e `shutdown` num socket Unix privado. O protocolo é limitado a
   um objeto JSON por conexão, versão 1 e identidade do SO via `SO_PEERCRED` (A3
   amplia o limite de 4 para 32 KiB para transportar recibos duráveis).
   `shutdown` inclui o ID efêmero da instância para não parar um sucessor. O caminho
   do socket permanece após shutdown limpo e só um novo proprietário pode remover um
   socket validado cujo servidor recusa conexões. A1 não altera pacotes nem cria
   fallback offline. A2 adicionará comandos permitidos tipados, IDs estáveis, digest
   do pedido, revisões esperadas e resultado durável. Timeout do terminal não cancela
   nem justifica executar de novo. Aprovação é humana e exata; `reviewer` informado
   pelo cliente não autentica ninguém.
2. **Scheduler e budgets:** deadlines monotônicos sem burst/overlap. Definir explicitamente
   o alcance de `max_total_requests` antes de persistir/renovar contadores; não assumir
   consumo zero após reinício nem reutilizar leitura antiga para autorizar atuação.
3. **Lifespan:** habilitação explícita, fakes opt-in, separado do tick de widgets,
   startup com unwind e shutdown seguro. Migração estrutural continua manutenção controlada.
4. **Ensaio pareado:** mesma mecânica de sessão/recuperação, autoridade B1 somente
   experimental, sem aprovação B2 fictícia e sem misturar diagnóstico com admissão real.

Cada item tem desenho e aceite próprios. Não implementar todos de uma vez. Publicação
e integração são ações separadas: não presumir autorização de merge/PR por este plano.
