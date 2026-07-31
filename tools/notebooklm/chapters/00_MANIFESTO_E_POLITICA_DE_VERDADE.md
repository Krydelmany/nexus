# Nexus — Manifesto e política de verdade

## Em uma frase

Este pacote ensina o Nexus a partir do estado versionado do projeto, distingue evidência de suposição e manda responder **“não consta nas fontes”** quando não houver prova suficiente.

## Conceitos básicos necessários

Snapshot desta geração:

- Build: `{{BUILD_ID}}`
- Commit: `{{HEAD}}`
- Branch: `{{BRANCH}}`
- Worktree: `{{WORKTREE_STATE}}`

Os rótulos usados no pacote significam:

- **IMPLEMENTADO:** existe código correspondente no snapshot.
- **TESTADO:** há teste executado com resultado registrado nos relatórios da geração.
- **DOCUMENTADO:** uma fonte descreve o comportamento, sem provar que ele executou.
- **PLANEJADO:** intenção futura; não deve ser apresentada como funcionalidade atual.
- **NÃO VERIFICADO EM RUNTIME:** o código foi inspecionado, mas a integração real, serviço externo, sistema operacional ou dispositivo não foi exercitado nesta geração.

## Por que isso existe

Fontes podem divergir e documentação envelhece. Para resolver dúvidas, use esta prioridade: **código → testes → contratos → documentos canônicos → texto do TCC → histórico**. Um nível inferior nunca deve substituir silenciosamente evidência atual de um nível superior.

## Onde aparece no Nexus

A política cobre capítulos didáticos, dossiês de código e relatórios do gerador em `tools/notebooklm`. O registro de plugins em `services/nexus-core/plugins/__init__.py:AVAILABLE_PLUGINS`, por exemplo, prevalece sobre listas resumidas mais antigas.

## Entrada → processamento → saída

Entrada: snapshot Git e arquivos permitidos. Processamento: inventário, revisão de atualidade, consistência, testes e scanner de segurança. Saída: capítulos Markdown e dossiês de código TXT reproduzíveis, acompanhados de manifestos e resultados; o fluxo está implementado em `tools/notebooklm/build.py:run_build`.

## Arquivos e símbolos responsáveis

| Arquivo | Símbolo | Papel |
|---|---|---|
| `tools/notebooklm/build.py` | `run_build` | Coordena a geração e seus gates. |
| `tools/notebooklm/consistency.py` | `check_chapter_evidence` | Confere evidências dos capítulos técnicos. |
| `tools/notebooklm/security.py` | `scan_upload` | Bloqueia conteúdo sensível antes da publicação. |

## Chamado por / chama

O operador executa o gerador; o gerador lê configuração, snapshot e templates, valida o pacote e somente então publica uma versão. O NotebookLM consome apenas as fontes finais de upload, não os arquivos privados excluídos.

## Estado e efeitos colaterais

Os tokens do snapshot são substituídos na geração. O pacote descreve o commit informado acima e não garante representar mudanças posteriores.

## Erros e caminhos alternativos

Há um conflito documental aberto: o `README.md` da raiz omite plugins presentes no registro atual. A decisão registrada em `tools/notebooklm/known_conflicts.json` é usar `services/nexus-core/plugins/__init__.py:AVAILABLE_PLUGINS` como fonte vigente. Não fundir as duas listas por adivinhação.

## Fronteiras de confiança

São excluídos: arquivos de ambiente e segredos; layouts, perfis, skins e ações locais; métricas, traces e logs; backups; metadados Git; ambientes virtuais; dependências instaladas; builds, caches e bytecode. Também não entram valores grandes de thumbnail, chaves, tokens, webhooks, caminhos de usuário ou dados pessoais detectados pelo scanner.

## Como modificar com segurança

Altere primeiro o código ou contrato que representa a verdade, atualize o capítulo correspondente e registre nova revisão. Cite arquivo e símbolo. Não transforme comportamento esperado, exemplo ou plano em afirmação de execução.

## Como provar que funciona

Use os relatórios da mesma geração para confirmar testes, consistência, segurança e identidade do snapshot. Para comportamento externo, exija evidência observável do serviço, sistema ou Raspberry Pi; presença de código isoladamente prova apenas **IMPLEMENTADO**.

## Limitações e partes não verificadas

O NotebookLM deve citar a evidência usada, explicitar conflitos e nunca completar lacunas com uma resposta plausível. Se a resposta não estiver sustentada pelas fontes, deve dizer **“não consta nas fontes”** e indicar qual evidência faltaria.

## Perguntas de revisão

1. Qual é a ordem de prioridade entre código, teste e documentação?
2. Qual é a diferença entre **IMPLEMENTADO** e **TESTADO**?
3. O que fazer quando duas fontes divergem?
4. Que resposta dar quando não houver evidência suficiente?
