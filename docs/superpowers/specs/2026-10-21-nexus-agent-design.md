# Nexus Agent — desenho (2026-10-21)

Issue: #31. Recorte antecipado porque o DHT22 (#19) ainda não chegou; não toca no
caminho do experimento (B1×B2, `plugin_contracts/`, pacotes thermal).

## Por quê

O Nexus Core passou a rodar no Raspberry Pi (decisão de 2026-10-19 em
[`docs/STATUS.md`](../../STATUS.md)). Os widgets que mexem no Windows pararam de
funcionar: mídia (tocar, pausar, volume, capa), abrir programas e o monitor de
CPU/RAM do PC. O código desses plugins existe e funciona no Windows; só está na
máquina errada.

## Decisões

1. **Um agente determinístico no PC.** `python -m nexus_agent` roda na sessão do
   usuário no Windows. Não tem LLM, não executa shell nem caminhos vindos do Pi e
   não é uma segunda instância do Core. Ele reaproveita os plugins que já existem
   (`MediaControlPlugin`, `AppControlPlugin`, `SystemStatsPlugin`).
2. **O PC liga para o Pi.** O agente abre a conexão (Socket.IO, namespace
   `/agent`, transporte WebSocket) para `http://<pi>:8000`. Assim o Pi não precisa
   saber o IP do PC, e reconectar é trabalho do cliente.
3. **Lista fixa de ações (allowlist) no agente.** O agente só aceita:
   - `media.create`, `media.play_pause`, `media.next`, `media.previous`,
     `media.set_volume`, `media.seek` e o tick do widget `media_player`;
   - `app.open` (o nome é resolvido no **catálogo do próprio PC**; nunca um caminho
     enviado pelo Pi);
   - `system_stats.get` e o tick do widget `system_monitor`;
   - catálogo de programas e ícone por slug do catálogo.
   Qualquer outra coisa volta como `{"status": "error", ...}`. O Tier 2 continua
   igual: catálogo curado, sem execução arbitrária.
4. **Credencial.** O handshake do `/agent` exige `NEXUS_AGENT_TOKEN` (ou, se ele não
   existir, o `NEXUS_API_TOKEN`). Sem nenhum dos dois, segue a regra atual do Core
   (auth desligada no dev local). A comparação é em tempo constante.
5. **No Core, um proxy por plugin.** Os namespaces `media`, `app` e `system_stats`
   ficam embrulhados num proxy (`agent_link`):
   - agente conectado → `execute` e `on_tick` vão para o PC (RPC com ACK e prazo);
   - agente **nunca** visto desde o boot → plugin local, como hoje (Core rodando
     sozinho no Windows ou num Linux de mesa não muda nada);
   - agente visto e agora desconectado → ações respondem "PC desconectado" e o
     widget de mídia mostra esse título; o monitor volta a mostrar o próprio Pi.
6. **Catálogo e ícones vêm do PC.** Na conexão o agente manda o catálogo; o Core
   usa essa lista no prompt (AVAILABLE APPS), em `/api/apps` e pede o ícone ao
   agente em `/api/app-icons/{slug}`. O último catálogo recebido continua valendo
   enquanto o PC está fora, para os botões não sumirem.
7. **Capa sem tráfego repetido.** A capa (`thumbnail_b64`, até ~200 KB) só viaja
   quando muda: o Core não a reenvia no tick, e o agente responde "inalterada"
   quando é a mesma da última vez.

## Protocolo (`/agent`, versão 1)

| Sentido | Evento | Conteúdo | Resposta |
|---|---|---|---|
| PC → Pi | `connect` | `auth: {token}` | aceita ou recusa |
| PC → Pi | `hello` | `{v, agent, hostname, platform, namespaces, apps}` | `{ok}` |
| Pi → PC | `command` | `{v, namespace, action, args}` | resultado do plugin |
| Pi → PC | `tick` | `{v, namespace, widget}` (sem a capa) | widget + `_unchanged` |
| Pi → PC | `icon` | `{v, slug}` | `{media_type, b64}` ou `null` |

Prazo: 4 s para comandos e ícones, 2,5 s para ticks (o laço de ticks do Core corta
em 3 s). Estourou → erro estruturado; o widget fica como estava.

## Etapas

1. Canal `/agent` (auth, hello, RPC, reconexão) + testes com agente falso.
2. Mídia pelo agente.
3. Abrir programas pelo agente (catálogo e ícones do PC).
4. Monitor do sistema do PC quando o agente está ligado.
5. Comando para ligar o agente no Windows e teste real (celular espelhando o Device).

## Fora deste recorte

- `wss://` (TLS). Em LAN de casa o token protege o canal; TLS entra antes da
  entrega final, como pede a #31.
- Pareamento por QR, vários agentes e credencial revogável por agente.
- Macros e webhooks continuam no Core (já funcionam no Pi).
- Medições de latência/staleness Ethernet × Wi-Fi da #31.

## Registro de correções do plano

Correções feitas durante a implementação entram aqui, com data.

- **2026-10-21 — telemetria.** A taxonomia já reservava `agent_connected`,
  `agent_disconnected` e `remote_command_{completed,rejected,timeout}` como eventos
  planejados. Eles viraram ativos (em vez de inventar um `agent_command`);
  `agent_reconnected`, `telemetry_stale` e `telemetry_recovered` seguem planejados.
- **2026-10-21 — pareamento.** O token do agente é próprio (`NEXUS_AGENT_TOKEN`), gerado
  na hora e gravado no `.env` do Core no Pi e em `~/.nexus/agent.env` no PC. O agente
  liga com `npm run agent`.
- **2026-10-21 — testes no Windows.** Três testes de `launch()` do Linux caíam em
  `os.startfile` no Windows e abriam a janela "Escolher um app"; agora fixam
  `sys.platform = 'linux'`.

## Verificação (2026-10-21)

- `tests/test_agent_link.py` (10, incluindo ponta a ponta com servidor e agente reais e
  token errado recusado) no Windows e no Pi.
- Real: Core no Pi + agente no PC. `/api/apps` no Pi devolve os 91 programas do PC,
  `/api/app-icons/discord` devolve o PNG do PC, e o widget do monitor no Pi passou a
  mostrar a RAM do PC (32 GB) ao vivo, sem erros de tick.
- Não verificado ainda: tocar/pausar/volume e abrir programa pelo celular (mexe na
  música e nos programas do usuário; fica para o teste com ele).
