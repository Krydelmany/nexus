# Nexus interface refinement implementation plan

> Execução nesta conversa com subtarefas delimitadas e revisão independente. Não fazer commit, push ou merge.

**Goal:** Corrigir os problemas identificados na avaliação visual, preservando a logo Losango e o comportamento do Nexus.
**Architecture:** Refinar os componentes existentes e os tokens compartilhados do desktop. Manter os quatro temas, o chat compacto, a navegação e as ações reais do Widget Studio. Nenhuma dependência nova.
**Tech Stack:** React 19, TypeScript, CSS, Vite e Vitest existentes.
**Spec:** Proposta de cinco melhorias aprovada pelo usuário nesta conversa em 2026-08-31; autorização explícita para implementar todo o TODO.

## Restrições globais

- Trabalhar somente em feat/monochrome-nexus-logo, no worktree monochrome-logo.
- Preservar alterações anteriores da logo, fitas e losango sólido; marca neutra nos quatro temas.
- Sem commit, push, merge, chamadas a LLMs ou mudanças de segurança/backend.
- Preservar aprovações de ações, histórico, confirmações Socket.IO e seleção explícita de widgets.
- Logos no chat continuam somente na última solicitação; campo de mensagem opaco.
- Não fingir conectividade, progresso ou sucesso. Ações indisponíveis devem explicar por quê.
- Usar HTML/CSS/React existentes; sem novas bibliotecas.
- Testes de comportamento para regressões reais; revisão visual para espaçamento/estilo, sem testes que apenas reproduzem CSS.

## TODO / critérios de conclusão

- [x] 1. Legibilidade: textos auxiliares e instruções mais claros, com contraste mínimo 4,5:1 nos fundos de leitura dos quatro temas. Manter branco/preto de marca, azul de ação e cores semânticas.
- [x] 2. Painel direito: reunir conexão e contagem junto à prévia, eliminar cartões de status redundantes, orientar o estado vazio, manter histórico secundário e revisões pendentes evidentes. Distinguir servidor e dispositivo quando houver dados.
- [x] 3. Tela inicial: manter saudação, aproximar sugestões concretas do campo de mensagem, preservar categorias como descoberta complementar, adaptar largura e letras maiores.
- [x] 4. Conexão e modelo: explicar indisponibilidade, impedir atalhos sem conexão e sair de carregamento infinito no seletor de modelo, com tentativa novamente e erro visível quando aplicável.
- [x] 5. Movimento: fitas da logo orbitando em passos de 90° enquanto processa, com losango fixo; LEDs de conexão estáveis, sem brilhos concorrentes. Transições curtas e redução de movimento respeitada.
- [x] 6. Acabamento: escala consistente de bordas, raios, controles e foco de teclado entre menu, chat e Studio. Preservar funções do Studio.
- [x] 7. Botão enviar: foreground correto em todos os temas, nome acessível e estado desabilitado coerente.
- [x] 8. Compilação: corrigir as duas chamadas desatualizadas de confirmação no teste do Widget Studio, sem enfraquecer o teste ou alterar sua lógica de produção.
- [x] 9. Validação: testes focais e completos, lint/build desktop e device, quatro temas, menu recolhido, escala 1,3, vazios/offline e movimentos no navegador.
- [x] 10. Revisão: revisar diff completo, corrigir achados e publicar o TODO atualizado em outputs para consulta, sem publicar Git.

## Responsabilidades

| Tarefa | Arquivos principais | Verificação |
| --- | --- | --- |
| Tema e contraste | src/themes.ts, themes.test.ts | Razões de contraste reais após composição alfa; quatro temas |
| Painel do dispositivo | layout/RightPanel.tsx, App.tsx (apenas props), testes e CSS local | Estados offline/online, vazio, revisões e expansão preservados |
| Chat e tela inicial | chat/ChatPanel.tsx, EmptyStateGreeting.tsx, ChatModelPicker.tsx e testes/CSS locais | Envio mono, offline, sugestões, erro/retry e reconexão |
| Acabamento e integração | src/index.css, layout/Sidebar.tsx, widget-studio/widget-studio.css e teste de estado | Navegação/foco, redução de movimento, grid 800x480 preservado |

## Referências

- W3C WCAG: https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html
- Carbon, empty states: https://carbondesignsystem.com/patterns/empty-states-pattern/
- Carbon, motion: https://carbondesignsystem.com/elements/motion/overview/

## Evidências

- Marca: a geometria compartilhada da logo monocromática, o losango sólido, os favicons e os componentes desktop/device foram conferidos em conjunto; durante processamento, as fitas orbitam e o losango permanece fixo.
- Desktop: 39 arquivos de teste e **192/192 testes** aprovados; ESLint completo, TypeScript com `tsc -b --force` e build Vite aprovados; **554 módulos** transformados.
- Device: 7 arquivos de teste e **26/26 testes** aprovados; ESLint completo, TypeScript com `tsc -b --force` e build Vite aprovados; **84 módulos** transformados.
- Shared types: build TypeScript aprovado e artefatos `dist` regenerados.
- Navegador: interface real offline, menu recolhido, escala 1,3, quatro temas, estados vazios, conexão servidor/device, retry e erro de troca de modelo inspecionados. Não houve overflow horizontal a 1280 px.
- Movimento: no processamento, as fitas usam a coreografia Órbita do kit em 4,8 s, com passos de 90° e losango estático. O navegador confirmou a transformação das fitas de 0° para 90° e nenhuma animação no núcleo. O LED do device ficou sem animação ou glow contínuo. A regra CSS de redução de movimento está presente; o wrapper do navegador não ofereceu emulação do media query para uma segunda checagem runtime.
- Contraste: timestamp renderizado ficou em aproximadamente **5,63:1** nos temas escuros e **5,58:1** nos claros; empty state do device em **6,55:1** e rodapé em **7,14:1**.
- Resiliência: timeout de 8 s cobre headers e corpo tanto no GET quanto no POST do seletor; falha preserva o modelo anterior. Ações dependentes do Core são bloqueadas no painel quando offline.
- Revisão: revisão ampla encontrou 3 achados Important; a correção final foi reavaliada de forma independente com **3/3 ADDRESSED**, nenhum Critical ou Important novo.
- Integridade: `git diff --check` limpo, sem mudança em package manifests ou lockfiles. A cópia original permaneceu em `wip/widget-studio-visual-refinement` sem alterações desta tarefa.
- Publicação: nenhum commit, push ou merge foi feito.
