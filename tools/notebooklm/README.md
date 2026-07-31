# Pacote de estudo do Nexus para NotebookLM

Este diretório contém um gerador local, determinístico e auditável. Ele cria capítulos Markdown e dossiês de código TXT que o operador pode enviar manualmente ao NotebookLM; não abre navegador, não autentica em conta pessoal e não faz upload automático.

## Pré-requisitos

- Windows PowerShell, Node.js 18+ e npm disponíveis no `PATH`;
- Python 3.10+ disponível como `python` no `PATH`;
- dependências do monorepo instaladas (`npm install`);
- ambiente Python do backend criado em `services/nexus-core/.venv` com as dependências instaladas;
- execução a partir da raiz do worktree Nexus.

O build roda cinco verificações reais antes de publicar: build e lint do monorepo, Vitest do device, Vitest do desktop e pytest do backend. Serviços externos, Gemini, hardware Raspberry Pi, touchscreen e integrações Windows reais continuam marcados como `NOT_VERIFIED_EXTERNAL`.

## Gerar o pacote

Destino padrão:

```powershell
npm run notebooklm:build
```

O pacote publicado fica em:

```text
$env:USERPROFILE\Documents\Nexus — NotebookLM\current
```

Destino customizado, útil para ensaio ou CI local:

```powershell
npm run notebooklm:build -- --output C:\tmp\nexus-notebooklm
```

Não use `--skip-project-checks` para um pacote que será enviado. Essa opção existe somente para testes controlados do gerador e não produz uma publicação aprovada.

## Diretórios de saída

- `current/`: último candidato que passou todos os gates e foi promovido atomicamente;
- `archive/<build-id>/`: versão anterior de `current`, preservada quando uma nova versão é publicada;
- `failed/<build-id>/`: candidato rejeitado, com diagnóstico em `reports/RESUMO.md` quando foi seguro preservá-lo.

O `build-id` deriva do snapshot. Um worktree com mudanças versionadas ou arquivos relevantes não rastreados recebe o rótulo `dirty`; o manifesto também registra branch, commit e estado `clean`/`dirty`. Esse rótulo é informativo, não uma aprovação para misturar conteúdo local desconhecido. O build recaptura o snapshot após os checks e falha se o repositório mudar durante a execução.

## Freshness e revisão de capítulos

Cada capítulo tem dependências declaradas em `pack.json` e um fingerprint aprovado em `chapter_reviews.json`. Se template ou dependência mudar, o build interrompe com `CHAPTER_REVIEW_REQUIRED`.

Reabra o capítulo e todas as dependências listadas, confira cada afirmação contra código/testes atuais e então registre somente o capítulo efetivamente revisto:

```powershell
python -m tools.notebooklm.build review --chapter 20
```

Repita `--chapter ID` para cada capítulo rechecado. Use `review --all` apenas depois de revisar de fato os 18 capítulos; esse comando não é um atalho para aceitar mudanças.

## Como ler o RESUMO

Abra `current/reports/RESUMO.md` antes de qualquer envio. Confirme:

- resultado `PASS`, build id, commit, branch e estado do worktree;
- quantidade física de fontes e caminho de `current/upload`;
- resultado dos cinco checks locais;
- limites externos ainda como `NOT_VERIFIED_EXTERNAL`;
- áreas alteradas desde o pacote anterior e conflitos conhecidos.

Um `FAIL`, fonte ausente, snapshot inesperado ou fronteira externa apresentada como validada bloqueia a substituição no NotebookLM.

## Substituição manual na conta pessoal

O notebook único deve se chamar **Nexus — Código e Arquitetura**. Para substituir o pacote inteiro sem misturar snapshots:

1. Execute `npm run notebooklm:build`.
2. Abra `current/reports/RESUMO.md` e confirme todos os itens acima.
3. Abra o notebook pessoal **Nexus — Código e Arquitetura**.
4. Remova todas as fontes do pacote anterior.
5. Envie todos, e somente, os arquivos `.md` e `.txt` de `current/upload/`.
6. Reaplique os labels pela faixa numérica do nome da fonte.
7. Selecione o modo **Learning Guide** e saída em PT-BR.
8. Cole a instrução personalizada abaixo.
9. Pergunte: “Qual commit e estado de verificação este notebook representa?”.
10. Compare a resposta com `RESUMO.md` e execute a auditoria de 40 perguntas.

Os cinco arquivos `80_...txt` contêm o código em texto simples com caminho e linhas numeradas. Esse formato é intencional: a auditoria manual de 2026-07-31 mostrou que o visualizador do NotebookLM encontrava código dentro de cercas Markdown, mas o chat omitia esses blocos; o mesmo conteúdo em linhas de texto foi recuperado e citado. Não converta os dossiês novamente para blocos cercados.

Labels aprovados:

- `00 · Meta`;
- `10 · Fundamentos`;
- `20 · Nexus`;
- `80 · Evidências`;
- `90 · TCC`.

Instrução personalizada:

> Explique em PT-BR e assuma conhecimento básico. Comece pelo conceito e depois
> mostre como ele aparece no Nexus. Cite as fontes de cada afirmação técnica.
> Diferencie IMPLEMENTADO, TESTADO, PLANEJADO e NÃO VERIFICADO EM RUNTIME. Quando
> houver conflito, apresente a divergência e priorize código e testes atuais. Se a
> resposta não estiver nas fontes, diga claramente que não consta. Para uma
> alteração, indique arquivos, contratos afetados, riscos e testes necessários.

## Auditoria das 40 perguntas

`validation/questions.json` e `validation/rubric.md` são o oráculo privado do operador e nunca entram em `upload/`. Depois da substituição:

1. Mantenha o pacote de `current/upload/` como as únicas fontes do notebook.
2. Faça cada uma das 40 perguntas de `validation/questions.json`, uma por vez.
3. Para cada id, registre resposta, citações e resultado segundo `validation/rubric.md`.
4. Verifique fatos obrigatórios, afirmações proibidas, fontes esperadas e status de runtime.
5. Não cole a resposta esperada no chat como correção.
6. Só aceite a auditoria com `40/40 PASS`; divergências do produto devem ser registradas como limitações do NotebookLM, sem alegar comportamento sem erros.

## Diagnóstico de hard failures

- **Configuração/inventário inválido:** confira o primeiro erro de `pack.json`, caminhos relativos, exclusões justificadas, 25 nomes lógicos e arquivos críticos existentes.
- **`CHAPTER_REVIEW_REQUIRED`:** abra o id e as dependências listadas, revise as evidências atuais e rode `review --chapter <id>`.
- **Check local falhou / `PROJECT_CHECKS_NOT_PASSED`:** leia o check `FAIL` no candidato em `failed/`, reproduza exatamente o comando do relatório e corrija o projeto antes de gerar novamente.
- **`WORKTREE_CHANGED_DURING_BUILD`:** interrompa editores/processos que alteram arquivos, confirme `git status --short` e repita sobre um snapshot estável.
- **Símbolo, evidência ou conflito inconsistente:** confira caminho e declaração reais; ajuste capítulo/configuração na fonte, reexecute o gate e renove apenas os reviews afetados.
- **Fonte ausente, catálogo ou limite excedido:** confira `source_names`, partições, quantidade, palavras e bytes. Não remova conteúdo ou aumente limites sem revisar o contrato.
- **Chat afirma que um símbolo não consta, mas o visualizador o encontra:** confirme que a fonte atual termina em `.txt`, selecione somente o dossiê do subsistema e mencione nome da fonte, caminho e símbolo. Se o arquivo ainda for um dossiê `.md` antigo, substitua o pacote inteiro; não misture snapshots.
- **Scanner de segurança bloqueou upload/relatório:** examine somente a categoria e o arquivo informados; remova o dado sensível na origem. Nunca imprima nem copie o valor secreto para logs ou relatórios.
- **Falha de publicação/arquivo:** confira permissões, symlinks/reparse points e se o destino está fora do repositório; use o candidato preservado em `failed/` apenas para diagnóstico, nunca para upload.
- **Python ou npm não encontrado:** execute `Get-Command python,npm`, corrija o `PATH` da sessão e mantenha o script npm especificado; não substitua silenciosamente o runtime por outro comando.

Em qualquer falha, o `current/` anterior deve permanecer intacto. O pacote só é substituído após todos os gates locais passarem. A automação termina na geração dos arquivos: upload, remoção de fontes, labels, configuração do Learning Guide e auditoria são ações manuais do titular da conta.
