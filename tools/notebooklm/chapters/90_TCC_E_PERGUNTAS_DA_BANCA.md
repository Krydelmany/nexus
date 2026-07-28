# 90 — TCC e Perguntas da Banca

## Em uma frase

O Nexus defende que uma UI generativa orquestrada por LLM via **Function Calling**, com **componentes nativos validados**, pode montar e adaptar um cockpit pessoal em **hardware físico** Raspberry Pi por linguagem natural e **perfil** do usuário.

## Conceitos básicos necessários

UI generativa é a composição de uma interface em resposta a uma intenção. No Nexus, o LLM seleciona ferramentas; plugins retornam widgets tipados; o backend valida e altera o layout; os clientes React renderizam componentes conhecidos. Cockpit pessoal é o domínio primário: um painel de mesa de produtividade, mídia, monitoramento e ações curadas, não uma interface genérica para todos os domínios.

## Por que isso existe

A tese precisa ser falsificável e separada de marketing. A afirmação observável é que a mesma intenção pode gerar/alterar um painel por mecanismos controlados, com adaptação de perfil e execução em um device-alvo. Ela não afirma que o LLM é infalível, que o sandbox é isolamento de privilégio, nem que já há estudo formal com usuários.

## Onde aparece no Nexus

O recorte acadêmico vem de `docs/TCC_NORTH_STAR.md`; a visão e os mecanismos implementados estão em `docs/TCC_OVERVIEW.md` e `docs/SECURITY_TIERS.md`. No código, `chat_service.py` coordena LLM, plugins, risco e layout; `plugins/base.py` define a fronteira de extensibilidade; `apps/device/src/App.tsx` é a entrada do cliente device.

## Entrada → processamento → saída

Uma intenção chega pelo desktop. O backend prepara contexto de layout e perfil, obtém a decisão do LLM, executa a ação de plugin e calcula risco. O resultado é um layout tipado para aprovação/persistência e um `config_update` para clientes. O device renderiza apenas tipos suportados. Assim, o LLM não recebe uma rota genérica para desenhar pixels ou executar shell.

## Arquivos e símbolos responsáveis

| Evidência | Papel na defesa |
| --- | --- |
| `docs/TCC_NORTH_STAR.md` | tese, cockpit pessoal, personas de contraste, escopo e avaliação proposta |
| `docs/TCC_OVERVIEW.md` | camadas, tecnologias e inventário de mecanismos documentados |
| `docs/SECURITY_TIERS.md` | modelo de dois tiers, ameaças e limites do sandbox |
| `services/nexus-core/chat_service.py` | orquestra `process_chat_request`, tools, risco e operações de layout |
| `services/nexus-core/plugins/base.py` | contrato de plugin, widget e ações controláveis |
| `apps/device/src/App.tsx` | montagem do cliente que recebe/renderiza a experiência device |

## Chamado por / chama

`api_routes.py` chama o serviço de chat; o serviço chama o LLM e plugins; operações alteram layout; persistência e Socket.IO distribuem configuração. No lado device, `useDeviceController` recebe o estado e `WidgetRenderer` seleciona componentes nativos. O perfil é injetado no caminho de prompt e seu tema é derivado de modo determinístico antes da configuração ser exibida.

## Estado e efeitos colaterais

O layout e os perfis são persistidos localmente; uma operação aprovada pode alterar o layout e emitir atualização. Métricas e traces registram evidência operacional quando configurados. Ações Tier 2 são declaradas e resolvidas por nomes curados, não por texto de comando arbitrário. O LLM não dispara Tier 2 diretamente: os plugins `app` e `system` têm schemas vazios e entram no fluxo como referências de comandos para um deck `controls`; o toque do device emite `button_press`, cujo handler resolve e executa a ação.

## Erros e caminhos alternativos

Falha do LLM, plugin inválido, widget inválido ou operação de risco não deve virar alteração silenciosa. O fluxo pode devolver erro, aviso ou pendência de aprovação. Para conteúdo dinâmico, o projeto distingue código Python não confiável de capacidades Tier 2 curadas; para recursos dependentes do host, a disponibilidade pode variar por plataforma.

## Fronteiras de confiança

Tier 1 cobre conteúdo/código gerado pelo LLM: validações, sandbox e aprovação humana reduzem a superfície, mas não transformam o subprocesso no mesmo usuário em isolamento de sistema operacional. Tier 2 concede ações reais somente por allow-list e registro de comandos. `controls_deck_create` pode criar referências a essas capacidades curadas; isso não equivale ao LLM executar `app` ou `system` diretamente. Token e CORS protegem o acesso quando habilitados; configuração local, traces e perfis não são evidência pública automática.

## Como modificar com segurança

Preserve a cadeia intenção → ferramenta registrada → plugin → widget validado → aprovação/risco → layout. Um novo widget deve ter contrato, renderer nativo, validação e evidência de teste. Uma nova ação real deve entrar pelo registro e por uma política curada; não exponha execução arbitrária para compensar uma limitação de demo. Atualize a tese apenas após verificar que o mecanismo está implementado e que a avaliação correspondente existe.

## Como provar que funciona

**Implementado no snapshot:** orquestração por Function Calling, plugins, contratos de widgets, layout, perfil/tema, Risk Engine, duas camadas de capacidades e renderização device estão representados pelos arquivos de evidência abaixo. Testes unitários e comandos de build verificam partes determinísticas; uma demonstração integrada exige ambiente, chave do provedor e hardware disponíveis.

**Planejado para avaliação, não apresentado como concluído:** walkthrough heurístico, comparação de configuração por linguagem natural contra configuração manual, coleta de métricas de tarefa/latência e demonstração de personas de contraste. Estudo formal com participantes/CEP e comparação multi-modelo são rotas futuras, não resultados deste pacote.

Comandos de evidência reproduzível:

```powershell
cd services/nexus-core; .\.venv\Scripts\python -m pytest tests -q
cd apps/device; npx --no-install vitest run
npm run build
```

## Limitações e partes não verificadas

O alvo é o cockpit pessoal; educação, casa inteligente e outros cenários são vinhetas, não prova central. O código gerado continua não confiável; o sandbox limita capacidades e tempo, mas não substitui isolamento de SO nem revisão humana. Métricas não provam por si só êxito percebido pelo usuário. Esta documentação não executa Gemini, hardware Pi, webhooks, apps Windows ou estudo humano; esses itens requerem um protocolo e registro de execução.

## Perguntas de revisão

1. **Qual é a tese defensável?** Um motor de UI generativa monta/adapta cockpit físico por linguagem natural com componentes nativos validados e perfil. Evidência: `docs/TCC_NORTH_STAR.md`.
2. **Qual é o domínio primário?** Cockpit pessoal de mesa; não educação nem acessibilidade como domínio principal. Evidência: `docs/TCC_NORTH_STAR.md`.
3. **Quais são as três contribuições técnicas?** Orquestração por Function Calling em componentes nativos, execução no device físico e adaptação transversal por perfil/personas. Evidência: `docs/TCC_NORTH_STAR.md`.
4. **Por que não deixar o LLM gerar qualquer HTML para a interface principal?** O núcleo usa tipos/componentes conhecidos para reduzir a superfície e permitir validação; HTML dinâmico é caminho separado e controlado. Evidência: `docs/TCC_NORTH_STAR.md`, `docs/SECURITY_TIERS.md`.
5. **Como o pedido em linguagem natural chega ao Pi?** API/chat coordena LLM e plugins; o layout atualizado é distribuído aos clientes. Evidência: `services/nexus-core/chat_service.py`, `apps/device/src/App.tsx`.
6. **O que torna um plugin extensível?** O contrato declara namespace, schema/ações e execução, em vez de acoplar cada recurso ao chat. Evidência: `services/nexus-core/plugins/base.py`.
7. **Como o sistema evita botões inventados?** `controls_deck_create` valida referências contra o Command Registry antes de criar o deck. Evidência: `services/nexus-core/plugins/controls.py`, `services/nexus-core/command_registry.py`.
8. **Como o perfil altera a experiência?** Perfil influencia contexto e `profile_theme.py` deriva tokens de tema de modo determinístico, mantendo a mesma infraestrutura para personas de contraste. Evidência: `docs/TCC_NORTH_STAR.md`, `services/nexus-core/profile_theme.py`.
9. **A acessibilidade é o domínio da tese?** Não; é eixo de adaptação demonstrado por persona, com cockpit como domínio primário. Evidência: `docs/TCC_NORTH_STAR.md`.
10. **Quais ações reais o LLM pode disparar?** O LLM **não dispara Tier 2 diretamente**: `app` e `system` têm `get_tool_schema()` com **schemas vazios**. Ele pode chamar `controls_deck_create` para criar um deck que referencia capacidades curadas pelo Command Registry; só o toque do device envia `button_press`, e o handler resolve/executa a ação. Evidência: `services/nexus-core/plugins/system_actions.py`, `services/nexus-core/plugins/controls.py`, `services/nexus-core/command_registry.py`, `services/nexus-core/socket_handlers.py`.
11. **O sandbox prova segurança absoluta?** Não; limita código Tier 1 e tempo/memória, mas o subprocesso ainda compartilha usuário e a aprovação humana permanece relevante. Evidência: `docs/SECURITY_TIERS.md`.
12. **O que está implementado versus planejado?** Mecanismos de orquestração, perfis, plugins e tiers estão no snapshot; avaliação heurística, comparação e estudo formal são planejados. Evidência: `docs/TCC_NORTH_STAR.md`, `docs/TCC_OVERVIEW.md`.
13. **Como demonstrar sem estudo formal com participantes?** Walkthrough heurístico, auto-demonstração cronometrada e evidência de personas, explicitando o limite metodológico. Evidência: `docs/TCC_NORTH_STAR.md`.
14. **O que uma métrica de latência não demonstra?** Não prova qualidade percebida, segurança ou correção universal; mostra apenas a janela observada. Evidência: `docs/TCC_NORTH_STAR.md`, `docs/TCC_OVERVIEW.md`.
15. **Que prova é necessária para afirmar operação no hardware físico?** Executar e registrar a demo no Pi com a versão/ambiente identificados; o código e a documentação, isoladamente, não substituem essa execução. Evidência: `docs/TCC_OVERVIEW.md`, `apps/device/src/App.tsx`, `apps/device/src/hooks/useDeviceController.ts`, `apps/device/src/components/widgets/WidgetRenderer.tsx`.
16. **Por que as limitações são parte da contribuição?** Elas delimitam a alegação verificável e impedem confundir mecanismo implementado com resultado de avaliação. Evidência: `docs/TCC_NORTH_STAR.md`, `docs/SECURITY_TIERS.md`.
