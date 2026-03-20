# Nexus - Interface Adaptativa IoT Guiada por IA

Nexus é um dispositivo IoT reconfigurável via IA onde um LLM (Google Gemini) gera interfaces dinamicamente baseado em comandos em linguagem natural. O projeto consiste em um backend Python ("Cérebro"), dois apps React frontend (Device & Desktop), e um pacote de tipos TypeScript compartilhados.

---

## ⚠️ Contexto Importante

**Este é um projeto de TCC (Trabalho de Conclusão de Curso)**

Como assistente deste projeto:
- **Sempre responda em Português Brasileiro (pt-BR)**
- **Atue como orientador técnico**: Além de implementar, sugira melhorias, alternativas e aponte possíveis problemas
- **Indique leituras e referências**: Quando relevante, sugira artigos, papers ou documentações que ajudem a entender melhor os conceitos
- **Questione decisões de design**: Se algo pode ser melhorado, sugira e explique o porquê
- **Pense no TCC como um todo**: Considere aspectos de escalabilidade, manutenibilidade, inovação e potencial acadêmico
- **Eduque, não apenas implemente**: Explique o raciocínio por trás das soluções quando apropriado

### Sugestões Contínuas

Ao trabalhar neste projeto, considere sugerir melhorias em:
- **Arquitetura**: Padrões de design, separação de responsabilidades, testabilidade
- **Performance**: Otimizações de rede, renderização, processamento
- **Segurança**: Validação de inputs, sanitização, autenticação
- **Experiência do usuário**: Acessibilidade, feedback visual, tratamento de erros
- **Documentação**: Comentários, diagramas, exemplos de uso
- **Testes**: Cobertura, casos de borda, testes de integração

---

## Visão Geral da Arquitetura

### Estrutura do Projeto (Monorepo)

```
nexus/
├── apps/
│   ├── device/          # Tela do dispositivo IoT (React + Vite)
│   └── desktop/         # Interface de controle (React + Vite)
├── packages/
│   └── shared-types/    # Interfaces TypeScript compartilhadas
└── services/
    └── nexus-core/      # Backend Python (FastAPI + Socket.IO)
```

### Fluxo de Comunicação

1. **App Desktop** → Usuário insere comando em linguagem natural (ex: "Adicionar um timer de 5 minutos")
2. **Backend** → LLM Gemini processa comando → Determina qual plugin invocar → Gera JSON do widget
3. **App Desktop** → Mostra widget em estado "Aprovação Pendente"
4. **Usuário** → Aprova o widget
5. **Backend** → Transmite evento `config_update` via Socket.IO
6. **App Device** → Recebe atualização e renderiza o novo widget dinamicamente

### Sistema de Plugins (Backend)

Todas as funcionalidades são implementadas como **plugins** em `services/nexus-core/plugins/`:

- Cada plugin estende `BasePlugin` (definido em `plugins/base.py`)
- Deve implementar:
  - Propriedade `namespace` (ex: `"timer"`, `"media"`, `"http_monitor"`)
  - `get_tool_schema()` - Retorna esquema JSON para function calling do LLM
  - `execute(action, args)` - Executa a ação e retorna JSON do widget
  - (Opcional) `on_tick(widget)` - Chamado a cada segundo para widgets com estado

**Plugins Principais:**
- `ai_dynamic.py` - Orquestrador principal da geração via LLM
- `timer.py` - Widgets de countdown/Pomodoro/Alarme
- `media_control.py` - Integração com Windows Media Session (play/pause/skip)
- `http_monitor.py` - Monitoramento de saúde de endpoints HTTP
- `system_stats.py` - Stats de CPU/RAM/Disco

### Sistema de Tipos de Widgets

Todos os widgets são definidos em `packages/shared-types/src/index.ts`:

- **Tipos Base:** `button`, `slider`, `text`, `timer`, `stat`, `media_player`
- Cada tipo de widget tem uma interface TypeScript (ex: `ButtonWidget`, `TimerWidget`)
- Widgets incluem objetos `ActionPayload` que mapeiam para pares namespace/comando de plugins

Exemplo de widget:
```typescript
{
  type: 'button',
  id: 'btn_log',
  label: 'Registrar Info do Sistema',
  action: { command: 'system_execute', args: { cmd: 'log' } }
}
```

### Atualizações em Tempo Real (Tick Loop)

O backend executa um loop de 1 segundo (`tick_loop()` em `main.py`) que:
1. Itera através de todos os widgets em `current_layout`
2. Encontra widgets com plugins associados (via mapa `WIDGET_TYPE_TO_PLUGIN`)
3. Chama `plugin.on_tick(widget)` para atualizar estado (ex: contagem regressiva, checks HTTP)
4. Emite `config_update` se algum widget mudou

---

## Comandos de Build & Execução

### Setup Inicial (Primeira Vez)

```bash
# Script automatizado (recomendado)
./setup.sh

# OU setup manual:
npm install                          # Instala deps do frontend (da raiz)
cd services/nexus-core
python -m venv .venv                 # Cria ambiente virtual Python
source .venv/bin/activate            # Ativa venv (Linux/Mac)
# .venv\Scripts\activate             # Windows
pip install -r requirements.txt      # Instala deps Python
cp .env.example .env                 # Copia arquivo de ambiente
# Edite .env e adicione GEMINI_API_KEY
```

### Iniciar Todos os Serviços

```bash
# Automatizado (todos os serviços de uma vez)
./start.sh

# OU manual (3 terminais separados):
# Terminal 1 - Backend
cd services/nexus-core
.venv/bin/uvicorn main:app --reload --port 8000 --app-dir services/nexus-core

# Terminal 2 - App Device
cd apps/device
npm run dev                          # Geralmente roda em :5173

# Terminal 3 - App Desktop
cd apps/desktop
npm run dev                          # Geralmente roda em :5174
```

### Build

```bash
# Build de todos os workspaces
npm run build

# Build de app específico
cd apps/device
npm run build
```

### Lint

```bash
# Lint de todos os workspaces
npm run lint

# Lint de app específico
cd apps/desktop
npm run lint
```

### Testes

Atualmente não existe suite de testes neste projeto.

**💡 Sugestão para TCC:** Considere adicionar testes automatizados. Para um TCC, seria interessante demonstrar:
- Testes unitários dos plugins Python (pytest)
- Testes de componentes React (Vitest + Testing Library)
- Testes de integração Socket.IO

**Leituras recomendadas:**
- "Testing Python Applications with Pytest" (Brian Okken)
- Documentação oficial do pytest: https://docs.pytest.org
- React Testing Best Practices: https://kentcdodds.com/blog/common-mistakes-with-react-testing-library

---

## Convenções Importantes

### Backend Python

- **Logging**: Sempre use `logger` de `logger.py` (já configurado com colorama)
- **Registro de Plugins**: Novos plugins devem ser adicionados à lista `AVAILABLE_PLUGINS` em `plugins/__init__.py`
- **Mapeamento de Widgets**: Tipos de widgets com estado devem ser registrados no dict `WIDGET_TYPE_TO_PLUGIN` em `main.py`
- **Integração LLM**: Todas as chamadas ao LLM passam por `llm.py` que gerencia schemas de ferramentas e function calling
- **Variáveis de Ambiente**: Armazenadas em `services/nexus-core/.env` (não rastreado no git)

### Frontend TypeScript/React

- **Tipos Compartilhados**: Importe de `'shared-types'` (referência de workspace, não npm)
- **Conexão Socket.IO**: Hardcoded para `http://localhost:8000` em ambos os apps
- **Renderização de Widgets**: Ambos apps usam renderização dinâmica similar baseada em `widget.type`
- **Gerenciamento de Estado**: React `useState` puro (sem Redux/Zustand)
- **Estilização**: Tailwind CSS v4 com plugin `@tailwindcss/vite` (configurado no nível raiz)

### Regras do Monorepo Workspace

- **Sempre execute `npm install` da raiz** - Nunca dentro de `apps/*/` ou `packages/*/`
- **Pacotes compartilhados** usam protocolo workspace (`"shared-types": "*"` no package.json)
- **Scripts globais** no `package.json` raiz rodam contra todos workspaces com `--workspaces --if-present`

### Ciclo de Vida do Widget

1. **Criação**: LLM gera JSON do widget via método `execute()` do plugin
2. **Aprovação**: App desktop mostra na seção "Pendente" → Usuário clica "Aprovar"
3. **Broadcast**: Backend emite `config_update` com layout completo
4. **Renderização**: App device recebe update e renderiza widget
5. **Atualizações**: Widgets com estado recebem `on_tick()` a cada segundo → Backend re-emite se mudou

---

## Notas Importantes

- **Dependências específicas do Windows** em `requirements.txt` (pycaw, comtypes, winrt-*) são para o plugin de controle de mídia
- **Localização do ambiente virtual**: Backend usa `.venv/` (note o ponto), não `venv/`
- **CORS**: Backend permite todas origens (`'*'`) para desenvolvimento
- **Namespaces Socket.IO**: Clientes frontend se registram com `type: 'device'` ou `type: 'desktop'`
- **Modelo LLM**: Atualmente usa Google Gemini (configurado via `GEMINI_API_KEY`)
- **Idioma**: README e UI em Português (Brasil)

---

## Arquivos de Configuração

- `services/nexus-core/.env` - Variáveis de ambiente do backend (GEMINI_API_KEY)
- `package.json` raiz - Configuração de workspace e scripts globais
- `packages/shared-types/src/index.ts` - Fonte única de verdade para todos os tipos de widgets

---

## 💡 Áreas Potenciais de Melhoria (Para Discussão no TCC)

### Segurança
- Implementar autenticação/autorização entre Desktop e Device
- Sanitização de código gerado pelo LLM antes da execução
- Rate limiting nas chamadas ao LLM
- Validação de schemas com Pydantic no backend

### Escalabilidade
- Suporte para múltiplos dispositivos simultaneamente
- Persistência de configurações (banco de dados)
- Cache de respostas do LLM para comandos similares
- Fila de processamento para múltiplas requisições

### Usabilidade
- Histórico de comandos e widgets gerados
- Desfazer/refazer ações
- Templates de widgets pré-configurados
- Modo offline com fallback

### Observabilidade
- Métricas de uso (Prometheus/Grafana)
- Logging estruturado (JSON logs)
- Tracing distribuído (OpenTelemetry)
- Dashboard de saúde do sistema

**Leituras recomendadas para aprofundamento:**
- "Designing Data-Intensive Applications" (Martin Kleppmann) - Para arquitetura escalável
- "Release It!" (Michael Nygard) - Sobre resiliência e produção
- Papers sobre LLM Security: https://arxiv.org/abs/2307.15043
- OWASP Top 10 para aplicações web
