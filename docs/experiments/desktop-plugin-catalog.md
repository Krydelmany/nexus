# Catálogo de Plugins no Desktop

A página **Plugins** consulta `GET /api/plugins` ao abrir e pelo botão **Atualizar**.
Não instala, aprova ou ativa pacotes. O Device não participa desta consulta.

## Contrato e limites

- O core usa `NEXUS_LIFECYCLE_ROOT`; sem a variável, mantém `services/nexus-core/generated_plugins`.
  Parâmetros do navegador não alteram essa raiz.
- A leitura roda fora do event loop e usa o catálogo observacional existente: SQLite
  em modo somente leitura, snapshot único, validação de estrutura, histórico,
  deployment, journal e relacionamentos de evidência/aprovação. Não abre o
  repositório para escrita, migra, adquire ownership, verifica arquivos de artefatos,
  avalia candidatos ou inicia execução.
- Cada versão inclui `assessment: null` ou `{status, created_at, verification_codes}`
  da avaliação referenciada, lida na mesma transação. `status` é o resultado
  persistido do manifesto; códigos de verificação podem impedir elegibilidade
  mesmo quando esse resultado é `passed`.
- `state` da versão é independente de `deployment`, que mantém estado,
  revisões, versões ativa/anterior e motivo. A resposta não inclui grants,
  código, caminhos, identidades de avaliações/aprovações ou manifesto completo.
- Um catálogo válido, inclusive vazio, retorna 200. Armazenamento ausente,
  ocupado, inválido ou plataforma incompatível retorna 503 com `status`, `code`
  e `message`. A autenticação global continua obrigatória quando configurada.
  Respostas da rota usam `Cache-Control: no-store`.
- `host_availability` é sempre `not-observed` nesta API. Aprovação, seleção
  persistida e consulta bem-sucedida não comprovam execução atual ou hardware online.

A interface valida a resposta antes de renderizar, seleciona o primeiro identificador
em ordem crescente e ordena versões numericamente em ordem decrescente. Atualizações
preservam a seleção existente. Falhas preservam o último snapshot, com aviso de dados
desatualizados e horário da última consulta bem-sucedida. Não há polling; requisições
substituídas ou abandonadas são canceladas e não podem atualizar o estado da página.

## Verificação reproduzível

```sh
cd services/nexus-core
.venv/bin/python -m pytest -q tests/test_plugins_api.py tests/test_package_catalog.py
```

No Desktop, execute `npx vitest run` e `npx tsc --noEmit` dentro de `apps/desktop`
para carregar a configuração de CSS correta. Na raiz, execute `npm run lint` e
`npm run build`.

As regressões de navegador estão em `apps/desktop/scripts/check-plugin-catalog.cjs`.
Elas usam respostas controladas apenas para `/api/plugins`, sem alterar o lifecycle.
Com Playwright/Chromium instalado fora do repositório e o Desktop aberto:

```sh
NODE_PATH=/tmp/nexus-plugin-browser/node_modules \
PLAYWRIGHT_BROWSERS_PATH=/tmp/nexus-plugin-browser/browsers \
NEXUS_DESKTOP_URL=http://127.0.0.1:15174 \
node apps/desktop/scripts/check-plugin-catalog.cjs
```

Para demonstração integrada, prepare um repositório temporário pela CLI
`manage_package_lifecycle.py --root /tmp/nexus-plugin-demo/store`, usando os
comandos `stage`, `assess`, `review` e `approve`. Avaliações usam provedores
simulados do host. Inicie o core com essa raiz e o entrypoint
`uvicorn main:socket_app`. Abra Plugins, selecione um pacote, altere uma versão
pela CLI (por exemplo, `retire`) e pressione Atualizar. Verifique temas claro e
escuro, escala 1.3, teclado e largura estreita. Não use um catálogo de produção
para essa demonstração.

## Integração C5

A base desta entrega é o merge `0140993` de `main` na C5, preservando o histórico,
branding/exports e regressões das duas branches. O PR #39 voltou a ficar sem
conflitos e disparou a Assurance em `pull_request`: [execução 34851291505](https://github.com/Krydelmany/nexus/actions/runs/34851291505) aprovada com 615 testes passando e dois skips. A página está na branch
`feat/desktop-plugin-catalog`, derivada dessa base. O merge final na main é uma
etapa explícita posterior; esta entrega não encerra o scheduler, a administração
web nem a validação em hardware.

## Validação desta implementação (2026-09-14)

- Regressões de conversa reconciliadas: `test_tool_selection.py` e
  `test_chat_orchestration.py`, 70 testes passando.
- Backend focalizado: `test_plugins_api.py`, `test_package_catalog.py` e
  `test_api_routes.py`, 52 testes passando e um skip esperado em Linux
  (teste da plataforma incompatível).
- Desktop: 42 arquivos, 211 testes passando com a configuração do app; após
  adicionar a regressão de nomes herdados como códigos desconhecidos, os 12
  testes focalizados de Plugins e TypeScript passaram novamente.
- TypeScript dos dois apps, build dos tipos compartilhados, `npm run lint`
  e `npm run build` dos workspaces passaram.
- `export_plugin_contracts.py --check`, `export_capability_broker_schemas.py --check`
  e `export_assurance_schemas.py --check` passaram.
- Regressões de navegador passaram: seleção inicial/persistida/removida,
  carregamento, vazio, 401, 503, resposta inválida, dados desatualizados,
  substituição de consultas e cancelamento real ao sair.
- Demonstração com core real e armazenamento isolado em `/tmp`: versões
  rascunho/testada/aprovada; retirada pela CLI refletida após Atualizar,
  seleção preservada, temas claro/escuro, escala 1.3, largura 650 e teclado.
  Provedores simulados; hardware não foi validado.

A primeira execução de testes HTTP/IPC sob o sandbox foi interrompida após
bloqueios/falhas de ambiente. A verificação focalizada acima foi executada fora
dele. A primeira execução ampla do Desktop na raiz ignorou a configuração de
CSS e falhou em quatro verificações de estilos; com a configuração correta,
os 211 testes passaram. Não houve chamadas a LLM externo.

A suíte local ampliada (todos os arquivos da Assurance, mais `test_plugins_api.py`,
`test_api_routes.py`, `test_tool_selection.py` e `test_chat_orchestration.py`)
terminou fora do sandbox com **701 testes passando e dois skips**, em 894,50 s.
Os skips são o teste real entre UIDs que exige root e o teste nativo de plataforma
incompatível, não aplicável ao Linux usado aqui.
