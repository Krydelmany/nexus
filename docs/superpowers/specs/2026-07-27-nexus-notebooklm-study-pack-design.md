# Nexus — Pacote de Estudo Regenerável para NotebookLM

**Status:** desenho aprovado em 2026-07-27

**Atualização de formato (2026-07-31):** os cinco dossiês de código `.md` e suas
cercas Markdown foram substituídos por `.txt` com linhas `Lnnnnnn | ...`. O
contrato vigente está em
`docs/superpowers/specs/2026-07-31-notebooklm-code-retrieval-design.md`.

**Prioridade:** compreender e manter o código; TCC e banca são uma camada secundária

**Público:** estudante com conhecimento básico de React, TypeScript, Python e tecnologias relacionadas

**Notebook alvo:** conta Google pessoal, sem automação de upload

---

## 1. Resumo

O Nexus terá um pacote de capítulos Markdown e dossiês de código TXT criado
especificamente para um único notebook chamado **Nexus — Código e Arquitetura**.

O pacote não será uma cópia indiscriminada do repositório. Ele combinará:

1. explicações didáticas curadas;
2. inventário e árvore gerados do código atual;
3. dossiês de código montados diretamente dos arquivos do repositório;
4. resultados reais de verificações locais;
5. rastreabilidade por commit, estado do worktree e hash;
6. uma suíte externa de perguntas para auditar as respostas do NotebookLM.

O comando principal será:

```powershell
npm run notebooklm:build
```

O resultado será publicado fora do repositório, por padrão em:

```text
$env:USERPROFILE\Documents\Nexus — NotebookLM
```

Somente os arquivos de `current/upload/` serão enviados ao NotebookLM. Relatórios,
gabaritos e diagnósticos ficarão fora dessa pasta.

## 2. Motivação

Enviar todos os arquivos do Nexus diretamente ao NotebookLM produziria três riscos:

- excesso de código e documentação sem hierarquia didática;
- fontes repetidas ou conflitantes;
- inclusão acidental de estado local, dados pessoais ou segredos.

Já existe uma divergência observável no estado atual: o `README.md` da raiz enumera
somente cinco plugins, enquanto `services/nexus-core/plugins/__init__.py` registra o
conjunto ampliado e condicionado à plataforma. Essa divergência demonstra que
"subir todos os documentos" não é uma política segura de conhecimento.

O pacote precisa permitir perguntas de manutenção, como:

- por onde uma requisição de chat entra;
- qual função altera o layout;
- que contrato frontend e backend compartilham;
- qual plugin recebe um evento de botão;
- que estado é persistido;
- quais fronteiras de confiança existem;
- que testes devem ser executados depois de uma mudança.

Ele também deve conseguir começar do básico, explicando primeiro o conceito de
componente React, tipo TypeScript, função assíncrona Python, endpoint FastAPI,
evento Socket.IO ou Function Calling antes de relacioná-lo ao Nexus.

## 3. Restrições atuais do NotebookLM

O desenho considera as capacidades oficiais verificadas em 2026-07-27:

- Markdown é um formato de fonte aceito;
- a conta gratuita aceita até 50 fontes por notebook;
- cada fonte pode ter até 500.000 palavras ou 200 MB;
- fontes podem ser selecionadas ou desmarcadas por pergunta;
- notebooks diferentes não consultam uns aos outros;
- respostas apresentam citações, mas o produto ainda pode errar;
- upload automatizado por API está documentado para a oferta Enterprise, não para
  a conta pessoal usada neste projeto.

Referências oficiais:

- <https://support.google.com/notebooklm/answer/16215270>
- <https://support.google.com/notebooklm/answer/16179559>
- <https://support.google.com/notebooklm/answer/16206563>
- <https://support.google.com/notebooklm/answer/17004255>
- <https://docs.cloud.google.com/gemini/enterprise/notebooklm-enterprise/docs/api-notebooks-sources>

O desenho usa no máximo 45 fontes e 450.000 palavras ou 180 MB por fonte, mantendo
uma margem abaixo dos limites oficiais. A primeira versão deve produzir cerca de
25 fontes.

## 4. Objetivos

### 4.1 Objetivos principais

- Ensinar a stack desde conceitos básicos.
- Explicar a organização atual do monorepo.
- Cobrir todo arquivo de código relevante, não apenas exemplos escolhidos.
- Explicar os fluxos de execução reais de ponta a ponta.
- Permitir localizar rapidamente arquivos, símbolos, contratos e testes.
- Distinguir código observado, teste executado, documentação, plano e hipótese.
- Detectar quando uma explicação curada pode ter ficado desatualizada.
- Gerar um snapshot identificável e reproduzível do worktree usado.
- Evitar segredos, dados pessoais e estado local no material enviado.
- Fornecer um procedimento simples e seguro de atualização manual.

### 4.2 Objetivos secundários

- Traduzir a implementação para a linguagem do TCC.
- Preparar perguntas da banca a partir de evidências técnicas.
- Gerar roteiros de estudo, quizzes e revisões.
- Apoiar diagnóstico e planejamento de mudanças.

## 5. Não objetivos

- Enviar ou substituir fontes automaticamente em uma conta pessoal do NotebookLM.
- Fazer uma reescrita semântica totalmente automática após qualquer mudança de
  código.
- Prometer ausência absoluta de erros do modelo.
- Tratar análise estática como validação de runtime.
- Executar automaticamente avaliações pagas com Gemini real.
- Validar automaticamente Raspberry Pi, SMTC, aplicações externas, webhooks ou
  hardware indisponível.
- Incluir dependências instaladas, artefatos compilados, caches ou arquivos locais.
- Transformar documentos de `docs/ideas/` em fatos do projeto.
- Criar vários notebooks que precisariam consultar informações entre si.

## 6. Arquitetura

```text
Repositório Nexus
├─ tools/notebooklm/
│  ├─ build.py
│  ├─ pack.json
│  ├─ chapter_reviews.json
│  ├─ known_conflicts.json
│  ├─ chapters/
│  └─ validation/
│
├─ apps/
├─ packages/
├─ services/
└─ docs/
        │
        ▼
  npm run notebooklm:build
        │
        ▼
Documents/Nexus — NotebookLM/
├─ current/
│  ├─ upload/
│  └─ reports/
├─ archive/<build-id>/
└─ failed/<build-id>/
```

### 6.1 Camada curada

`tools/notebooklm/chapters/` conterá os textos didáticos versionados. Esses textos
explicam conceitos e relações que não podem ser inferidos com segurança apenas
concatenando código.

Cada capítulo declara em `pack.json` os arquivos dos quais depende. O gerador
calcula um fingerprint dessas dependências e o compara com
`chapter_reviews.json`.

Quando uma dependência muda, o capítulo fica como `REVIEW_REQUIRED`. O gerador não
afirma que o texto continua atual e não publica um novo pacote em `current/` até
que a explicação seja revisada ou a mudança seja classificada como irrelevante.

Esse gate é proposital: regenerar dossiês é automático; reinterpretar mudanças de
comportamento sem revisão humana não é seguro.

### 6.2 Camada gerada

O gerador cria:

- árvore do repositório;
- inventário classificado dos arquivos;
- catálogo de símbolos e entrypoints;
- relações explícitas de importação;
- mapas curados de fluxos com endpoints validados;
- dossiês integrais de código;
- manifesto de versão e cobertura;
- resultados de build, lint e testes;
- conflitos conhecidos e detectáveis;
- relatório de mudança entre pacotes.

### 6.3 Camada de validação externa

`tools/notebooklm/validation/` conterá as perguntas, fatos esperados, fontes
esperadas e critérios de reprovação. Esse material não entra em `upload/`, para que
o NotebookLM não receba o gabarito como fonte.

## 7. Estrutura versionada no repositório

```text
tools/notebooklm/
├─ README.md
├─ build.py
├─ pack.json
├─ chapter_reviews.json
├─ known_conflicts.json
├─ chapters/
│  ├─ 00_MANIFESTO_E_POLITICA_DE_VERDADE.md
│  ├─ 01_ROTEIRO_DE_ESTUDO.md
│  ├─ 10_FUNDAMENTOS_REACT_E_TYPESCRIPT.md
│  ├─ 11_FUNDAMENTOS_PYTHON_FASTAPI_E_ASYNC.md
│  ├─ 12_COMUNICACAO_HTTP_SSE_E_SOCKETIO.md
│  ├─ 20_ARQUITETURA_E_FLUXOS.md
│  ├─ 21_CONTRATOS_WIDGETS_E_LAYOUT.md
│  ├─ 22_LLM_FUNCTION_CALLING_E_PROMPTS.md
│  ├─ 23_BACKEND_API_CHAT_E_RUNTIME.md
│  ├─ 24_PLUGINS_E_COMMAND_REGISTRY.md
│  ├─ 25_GRID_ESTADO_E_PERSISTENCIA.md
│  ├─ 26_DESKTOP_APP.md
│  ├─ 27_DEVICE_APP.md
│  ├─ 28_WIDGETS_DINAMICOS_HTML_E_SKINS.md
│  ├─ 29_SEGURANCA_RISK_ENGINE_E_ACOES_REAIS.md
│  ├─ 30_PERFIS_METRICAS_TESTES_E_DIAGNOSTICO.md
│  ├─ 90_TCC_E_PERGUNTAS_DA_BANCA.md
│  └─ 99_GLOSSARIO_LACUNAS_E_SOLUCAO_DE_PROBLEMAS.md
└─ validation/
   ├─ questions.json
   └─ rubric.md
```

O `package.json` da raiz ganhará o script `notebooklm:build`, que chama o gerador
Python. O gerador deverá funcionar a partir da raiz do monorepo e aceitar
`--output` para substituir o destino padrão.

## 8. Estrutura do resultado

```text
Nexus — NotebookLM/
├─ current/
│  ├─ upload/
│  │  ├─ 00_MANIFESTO_E_POLITICA_DE_VERDADE.md
│  │  ├─ 01_ROTEIRO_DE_ESTUDO.md
│  │  ├─ 02_ARVORE_E_MAPA_DO_REPOSITORIO.md
│  │  ├─ 03_ESTADO_DE_VERIFICACAO.md
│  │  ├─ 10_....md
│  │  ├─ ...
│  │  ├─ 80_CODIGO_BACKEND_CORE.txt
│  │  ├─ 81_CODIGO_LLM_PROMPTS_E_PLUGINS.txt
│  │  ├─ 82_CODIGO_DEVICE.txt
│  │  ├─ 83_CODIGO_DESKTOP_E_CONTRATOS.txt
│  │  ├─ 84_CODIGO_TESTES_E_AVALIACAO.txt
│  │  ├─ 90_TCC_E_PERGUNTAS_DA_BANCA.md
│  │  └─ 99_GLOSSARIO_LACUNAS_E_SOLUCAO_DE_PROBLEMAS.md
│  └─ reports/
│     ├─ RESUMO.md
│     ├─ manifest.json
│     ├─ changes.md
│     ├─ coverage.json
│     ├─ conflicts.md
│     ├─ exclusions.md
│     └─ verification.json
├─ archive/<build-id>/
└─ failed/<build-id>/
```

O nome das fontes permanece estável entre builds. O `build-id` é derivado do hash
de conteúdo, do commit curto e do estado `clean` ou `dirty`. Horário de execução
fica nos relatórios, não deve ser a única diferença entre dois pacotes idênticos.

Antes de substituir `current/`, o gerador move o pacote anterior para `archive/`.
Falhas são preservadas em `failed/` sem alterar o pacote utilizável atual. Nenhum
arquivo arquivado é removido automaticamente.

## 9. Catálogo das fontes de upload

### 9.1 Meta e navegação

1. `00_MANIFESTO_E_POLITICA_DE_VERDADE.md`
2. `01_ROTEIRO_DE_ESTUDO.md`
3. `02_ARVORE_E_MAPA_DO_REPOSITORIO.md`
4. `03_ESTADO_DE_VERIFICACAO.md`

### 9.2 Fundamentos

5. `10_FUNDAMENTOS_REACT_E_TYPESCRIPT.md`
6. `11_FUNDAMENTOS_PYTHON_FASTAPI_E_ASYNC.md`
7. `12_COMUNICACAO_HTTP_SSE_E_SOCKETIO.md`

### 9.3 Guias do Nexus

8. `20_ARQUITETURA_E_FLUXOS.md`
9. `21_CONTRATOS_WIDGETS_E_LAYOUT.md`
10. `22_LLM_FUNCTION_CALLING_E_PROMPTS.md`
11. `23_BACKEND_API_CHAT_E_RUNTIME.md`
12. `24_PLUGINS_E_COMMAND_REGISTRY.md`
13. `25_GRID_ESTADO_E_PERSISTENCIA.md`
14. `26_DESKTOP_APP.md`
15. `27_DEVICE_APP.md`
16. `28_WIDGETS_DINAMICOS_HTML_E_SKINS.md`
17. `29_SEGURANCA_RISK_ENGINE_E_ACOES_REAIS.md`
18. `30_PERFIS_METRICAS_TESTES_E_DIAGNOSTICO.md`

### 9.4 Evidência integral

19. `80_CODIGO_BACKEND_CORE.txt`
20. `81_CODIGO_LLM_PROMPTS_E_PLUGINS.txt`
21. `82_CODIGO_DEVICE.txt`
22. `83_CODIGO_DESKTOP_E_CONTRATOS.txt`
23. `84_CODIGO_TESTES_E_AVALIACAO.txt`

### 9.5 TCC e referência

24. `90_TCC_E_PERGUNTAS_DA_BANCA.md`
25. `99_GLOSSARIO_LACUNAS_E_SOLUCAO_DE_PROBLEMAS.md`

## 10. Padrão dos capítulos didáticos

Cada capítulo técnico usa a mesma sequência:

1. **Em uma frase**
2. **Conceitos básicos necessários**
3. **Por que isso existe**
4. **Onde aparece no Nexus**
5. **Entrada → processamento → saída**
6. **Arquivos e símbolos responsáveis**
7. **Chamado por / chama**
8. **Estado e efeitos colaterais**
9. **Erros e caminhos alternativos**
10. **Fronteiras de confiança**
11. **Como modificar com segurança**
12. **Como provar que funciona**
13. **Limitações e partes não verificadas**
14. **Perguntas de revisão**

As explicações usam português. Nomes de arquivos, símbolos e termos de código
permanecem em inglês. Analogia pode introduzir um conceito, mas não substitui a
descrição técnica.

Cada afirmação sobre implementação contém:

- caminho relativo do arquivo;
- classe, função, hook, constante ou interface;
- tipo de evidência;
- status `IMPLEMENTADO`, `TESTADO`, `DOCUMENTADO`, `PLANEJADO` ou
  `NÃO VERIFICADO EM RUNTIME`.

## 11. Árvore e mapa do código atual

`02_ARVORE_E_MAPA_DO_REPOSITORIO.md` é gerado em todo build e contém:

- árvore dos arquivos rastreados;
- arquivos relevantes não rastreados, se existirem, como alerta;
- linguagem e subsistema de cada arquivo;
- uma frase curada sobre a responsabilidade dos arquivos críticos;
- entrypoints de frontend e backend;
- catálogo de endpoints REST e SSE;
- catálogo de eventos Socket.IO;
- plugins por namespace e restrição de plataforma;
- widgets e contratos compartilhados;
- imports explícitos e dependências internas;
- mapas dos fluxos críticos.

Todo arquivo de código permitido precisa estar:

1. atribuído exatamente a um dossiê; ou
2. explicitamente excluído em `pack.json` com uma justificativa.

Um novo arquivo relevante não classificado é falha de cobertura. O gerador não
tenta inventar automaticamente a responsabilidade semântica de um arquivo novo.

Os mapas de execução são curados e têm seus endpoints validados. O projeto não
afirmará possuir um call graph dinâmico completo quando houver despacho por
registries, decorators, eventos ou Function Calling.

## 12. Fluxos obrigatórios

O pacote deve explicar e evidenciar:

1. inicialização do backend e registro de plugins;
2. chat REST → Gemini → Function Calling → plugin → layout;
3. chat SSE e seus eventos;
4. expansão de briefing HTML em dois estágios;
5. aprovação automática ou pendente pelo Risk Engine;
6. persistência e broadcast de `config_update`;
7. reconexão de device e desktop;
8. botão no device → Command Registry → plugin;
9. ação global → `action_feedback`;
10. `tick_loop` e atualização dos widgets;
11. grid, colisão, posicionamento e compactação;
12. perfis, tema derivado e broadcast;
13. skins, preview e aplicação;
14. métricas, traces e diagnóstico;
15. sandbox Python, linter HTML e iframe;
16. recursos condicionados ao Windows;
17. inicialização e fluxo de estado do desktop;
18. inicialização, renderização e ações do device.

## 13. Política de verdade

Em caso de divergência, a ordem é:

1. código atual incluído no snapshot;
2. testes atuais e resultado observado;
3. contratos e configurações atuais;
4. documentação declarada como fonte de verdade;
5. material estratégico do TCC;
6. documentos históricos ou exploratórios.

`docs/ideas/` não entra no pacote inicial. Planos e specs históricos também não
entram como descrição do funcionamento atual. Quando forem úteis para explicar uma
decisão, devem ser citados explicitamente como histórico.

O código mostra o comportamento implementado, mas não prova sozinho que o
comportamento funcionou no ambiente. Por isso o status de runtime depende das
verificações registradas.

## 14. Dossiês de evidência

Os dossiês são TXT gerado com registros por arquivo. Não usam cercas Markdown;
cada linha do arquivo recebe um prefixo pesquisável e citável:

```text
================================================================================
ARQUIVO: services/nexus-core/chat_service.py
SHA-256: sha256-do-arquivo
SUBSISTEMA: backend/chat
INICIO DO CONTEUDO
L000001 | # conteúdo completo do arquivo no snapshot
FIM DO CONTEUDO
FIM DO ARQUIVO: services/nexus-core/chat_service.py
================================================================================
```

O conteúdo é lido do worktree, não de uma versão remota. Assim, mudanças locais
podem ser estudadas. O manifesto precisa registrar:

- branch;
- commit `HEAD`;
- worktree `clean` ou `dirty`;
- lista de arquivos modificados e não rastreados relevantes;
- hash de cada arquivo incluído.

Um snapshot `dirty` nunca será apresentado apenas pelo hash do commit. O título e
o manifesto devem indicar que ele inclui alterações locais.

Dossiês grandes serão divididos antes de alcançar os limites de segurança
definidos na seção 3. A divisão ocorre somente entre registros completos; um
arquivo individual que exceda o limite falha o build em vez de ser cortado.

## 15. Pipeline do comando

`npm run notebooklm:build` executa, na ordem:

1. localizar a raiz Git e validar a configuração;
2. capturar branch, `HEAD`, status e arquivos relevantes;
3. aplicar allowlist e denylist;
4. classificar a árvore e verificar cobertura;
5. calcular fingerprints de capítulos e dependências;
6. montar capítulos curados;
7. gerar inventário, mapas e dossiês;
8. executar verificações do projeto;
9. executar regras de consistência;
10. escanear o resultado por segredos e dados proibidos;
11. validar encoding, nomes, tamanho, contagem e estrutura;
12. comparar com o manifesto anterior;
13. criar relatórios;
14. publicar atomicamente ou preservar como falha.

O gerador não depende de uma chamada a LLM nem de acesso à rede. Uma mesma árvore
de conteúdo deve produzir os mesmos arquivos de upload e o mesmo fingerprint.

## 16. Freshness dos capítulos

`pack.json` relaciona capítulos a arquivos ou grupos de evidência.
`chapter_reviews.json` registra o fingerprint aceito na última revisão humana.

Estados possíveis:

- `CURRENT`: dependências iguais às revisadas;
- `REVIEW_REQUIRED`: alguma dependência mudou;
- `MISSING_DEPENDENCY`: arquivo ou símbolo obrigatório desapareceu;
- `UNTRACKED_DEPENDENCY`: código relevante novo ainda não foi classificado.

Somente `CURRENT` pode ser publicado em `current/upload/`.

O relatório de freshness informa:

- capítulo afetado;
- arquivos mudados;
- hash anterior e atual;
- motivo do gate;
- ação necessária.

Esse mecanismo detecta risco de drift; ele não afirma detectar automaticamente
toda mudança semântica.

## 17. Consistência e conflitos

Conflitos serão tratados por duas vias:

### 17.1 Regras verificáveis

O gerador compara fatos que podem ser extraídos deterministicamente, começando
por:

- classes e namespaces de `AVAILABLE_PLUGINS`;
- união `WidgetType` e mapas de tamanho;
- modelo Gemini padrão e catálogo disponível;
- `PROMPT_VERSION`;
- endpoints REST/SSE;
- eventos Socket.IO;
- comandos registrados;
- arquivos e símbolos citados pelos capítulos.

### 17.2 Registro curado

`known_conflicts.json` documenta conflitos semânticos conhecidos que não podem ser
detectados de forma geral. Cada entrada contém:

- fontes em conflito;
- decisão vigente;
- evidência que sustenta a decisão;
- status e data de revisão.

O pacote não promete detecção semântica universal. Conflitos desconhecidos podem
exigir auditoria humana.

## 18. Verificação do projeto

O build registra comando, horário, exit code e resumo. A matriz inicial inclui:

| Área | Verificação |
|---|---|
| Monorepo | `npm run build` |
| Monorepo | `npm run lint` |
| Device | Vitest |
| Desktop | Vitest |
| Backend | `.venv\Scripts\python.exe -m pytest tests -q` no Windows |
| Pacote | cobertura, hashes, limites, UTF-8 e referências |
| Git | estado, diff e arquivos não rastreados relevantes |

Estados permitidos:

- `PASS`;
- `FAIL`;
- `NOT_RUN`;
- `NOT_APPLICABLE`;
- `NOT_VERIFIED_EXTERNAL`.

Falha em build, lint, testes locais, cobertura, freshness ou segurança impede a
substituição de `current/`.

Ausência de hardware, Gemini real, SMTC, webhook ou serviço externo é registrada
como `NOT_VERIFIED_EXTERNAL` e não é transformada em `PASS`.

Uma opção explícita poderá gerar um candidato não verificado em `failed/`, mas
nunca deverá promovê-lo silenciosamente para `current/`.

## 19. Privacidade, segurança e exclusões

O inventário parte de arquivos Git permitidos. Os seguintes conteúdos são
proibidos:

- `.env` e chaves Gemini;
- tokens de API;
- `layout.json` e histórico local;
- `user_profile.json` e backups;
- `system_actions.json` real;
- webhooks e URLs privadas;
- `skins.json` local;
- logs, métricas e traces locais;
- thumbnails e blobs pessoais;
- `.git`, caches e arquivos temporários;
- `.venv`, `node_modules`, `dist` e builds;
- caminhos absolutos com nome do usuário nos arquivos de upload.

Exemplos versionados, como `system_actions.json.example`, podem entrar somente se
passarem pelo scanner e forem necessários para explicar um contrato.

O scanner procura padrões conhecidos, atribuições suspeitas e conteúdo proibido.
Qualquer ocorrência é hard failure. O relatório pode indicar o arquivo e a regra,
mas não deve repetir o valor sensível encontrado.

## 20. Tratamento de erros e publicação atômica

O build acontece primeiro em um diretório temporário dentro do destino.

Hard failures:

- segredo ou dado proibido;
- fonte ausente;
- arquivo relevante não classificado;
- capítulo desatualizado;
- referência ou símbolo obrigatório inexistente;
- teste ou build local com falha;
- fonte acima do limite;
- pacote inválido ou incompleto.

Em hard failure:

1. `current/` permanece intacto;
2. o candidato vai para `failed/<build-id>/`;
3. o terminal mostra um resumo curto;
4. `reports/RESUMO.md` contém a investigação detalhada.

Em sucesso:

1. o `current/` anterior é movido para `archive/<build-id-anterior>/`;
2. o candidato validado é renomeado atomicamente para `current/`;
3. o terminal mostra caminho, versão, número de fontes e próximos passos.

## 21. Configuração do NotebookLM

Será criado um único notebook: **Nexus — Código e Arquitetura**.

Labels sugeridos:

- `00 · Meta`;
- `10 · Fundamentos`;
- `20 · Nexus`;
- `80 · Evidências`;
- `90 · TCC`.

Modo sugerido: **Learning Guide**.

Instrução personalizada:

> Explique em PT-BR e assuma conhecimento básico. Comece pelo conceito e depois
> mostre como ele aparece no Nexus. Cite as fontes de cada afirmação técnica.
> Diferencie IMPLEMENTADO, TESTADO, PLANEJADO e NÃO VERIFICADO EM RUNTIME. Quando
> houver conflito, apresente a divergência e priorize código e testes atuais. Se a
> resposta não estiver nas fontes, diga claramente que não consta. Para uma
> alteração, indique arquivos, contratos afetados, riscos e testes necessários.

## 22. Fluxo de estudo

1. Selecionar o grupo de fontes relacionado à dúvida.
2. Pedir uma explicação básica.
3. Pedir o fluxo completo com arquivos e símbolos.
4. Abrir e conferir as citações.
5. Solicitar um cenário de erro ou falha.
6. Pedir como modificar e como testar.
7. Encerrar com perguntas de revisão ou quiz.

Os guias devem favorecer uma pergunta por vez. Mapas e dossiês aprofundam a
resposta, mas não substituem uma entrada simples.

## 23. Atualização em conta pessoal

1. Executar `npm run notebooklm:build`.
2. Abrir `current/reports/RESUMO.md`.
3. Confirmar que o build foi publicado e observar áreas alteradas.
4. No NotebookLM, remover as fontes do pacote anterior.
5. Enviar todos os arquivos de `current/upload/`.
6. Reaplicar labels se necessário.
7. Perguntar: "Qual commit e estado de verificação este notebook representa?"
8. Executar a regressão indicada pelo relatório.

O pacote inteiro é substituído para impedir mistura entre snapshots. Não haverá
automação por navegador nem dependência de API Enterprise na primeira versão.

## 24. Validação das respostas

`validation/questions.json` terá aproximadamente 40 casos:

- fundamentos;
- arquitetura e fluxos;
- contratos;
- backend;
- LLM e prompts;
- plugins;
- grid e persistência;
- desktop;
- device;
- segurança;
- perfis, métricas e testes;
- TCC;
- perguntas deliberadamente fora de cobertura.

Cada caso contém:

- pergunta;
- fatos obrigatórios;
- fontes esperadas;
- afirmações proibidas;
- status de runtime esperado;
- criticidade.

`validation/rubric.md` orienta a auditoria manual:

1. a resposta possui citação;
2. a citação sustenta a frase;
3. os fatos obrigatórios aparecem;
4. nenhum fato proibido foi inventado;
5. conflitos e limitações estão visíveis;
6. perguntas sem cobertura recebem resposta de ausência.

A primeira publicação exige a suíte completa. Atualizações comuns executam um
smoke set mais todos os casos das áreas alteradas. Mudanças estruturais exigem
novamente a suíte completa.

Como não há API pessoal documentada para automatizar o chat, o relatório gera a
lista de perguntas e a planilha de auditoria, mas a avaliação das respostas ocorre
depois do upload.

## 25. Critérios de aceitação

O sistema está pronto quando:

1. `npm run notebooklm:build` funciona a partir da raiz;
2. o resultado contém as 25 fontes planejadas ou uma divisão equivalente
   documentada;
3. todo código relevante está em exatamente um dossiê ou tem exclusão justificada;
4. a árvore reflete o worktree usado;
5. commit, estado dirty/clean e hashes estão registrados;
6. capítulos desatualizados não são publicados como atuais;
7. build, lint e testes locais têm resultado observável;
8. runtime externo não executado aparece como não verificado;
9. nenhum segredo, dado pessoal ou caminho absoluto vaza para `upload/`;
10. conflitos conhecidos aparecem no manifesto;
11. cada arquivo e símbolo citado existe no snapshot;
12. o pacote respeita margens de fonte, tamanho e encoding;
13. uma falha preserva o pacote atual;
14. a documentação explica a substituição manual das fontes;
15. o NotebookLM identifica corretamente o snapshot;
16. a auditoria inicial das perguntas canônicas passa sem afirmações técnicas sem
    sustentação.

## 26. Decisões adiadas

- Sincronização via Google Drive.
- Conversão automática para Google Docs.
- Integração com Gemini Notebook Enterprise.
- Upload automatizado.
- Geração de diagramas gráficos fora do NotebookLM.
- Avaliação automática do chat por automação de navegador.
- Uso de LLM para reescrever capítulos durante o build.
- Publicação dos materiais como site.

## 27. Decisões aprovadas

- Um notebook único.
- Código e manutenção como prioridade.
- TCC como camada derivada.
- Explicações desde o nível básico.
- Pacote híbrido de guias e evidência integral.
- Regeneração por comando.
- Saída separada em Documents.
- Upload manual para conta pessoal.
- Cerca de 25 fontes organizadas por labels.
- Árvore e mapa atualizados em toda execução.
- Rastreabilidade do worktree, inclusive quando dirty.
- Verificação local antes da publicação.
- Marcação explícita de runtime não testado.
- Suíte externa de perguntas sem gabarito no upload.
- Falha segura e publicação atômica.
