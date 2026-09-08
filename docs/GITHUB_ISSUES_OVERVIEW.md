# Issues do Nexus — mapa do recorte experimental

**Atualizado em 2026-09-08.** Snapshot do checkpoint C4, construído sobre o C3/PR #37 e o
refinamento #33–#35/PR #36. Código e contratos executáveis determinam o que funciona; os status no GitHub
podem mudar depois desta data. O histórico anterior permanece no Git.

## Sequência ativa

`#32 → #23 → #24/#30/#19-A → #25 → #19-B → #27 → #28`

O próximo bloco funcional é **C5 da #25**, com fakes. Só depois o fluxo deve avançar
para confirmação no Raspberry Pi. #33/#34 apoiam a reprodução e devem estar verificadas
antes da coleta. #26 é apresentação, #31 é trabalho futuro e #29 é pesquisa paralela.

| Issue | Estado observado / entrega | Próximo passo e dependência |
|---|---|---|
| [#32](https://github.com/Krydelmany/nexus/issues/32) | Fechada: telemetria v1 | Preservar taxonomia e auditabilidade; #33 complementa os trials |
| [#23](https://github.com/Krydelmany/nexus/issues/23) | Fechada: PluginSpec, B1/B2 e operadores | Manter equivalência nominal e contratos versionados |
| [#24](https://github.com/Krydelmany/nexus/issues/24) | Aberta: fundação local implementada | Integrar grants/lifecycle #25 e medir no Pi; provider remoto fica fora |
| [#30](https://github.com/Krydelmany/nexus/issues/30) | Fechada: runner assurance/runtime, oráculos e manifesto | #33 registra também rejeições pré-suíte; instalação ainda depende de #25 |
| [#19](https://github.com/Krydelmany/nexus/issues/19) | Aberta: pacote humano e base fake existem (A); hardware (B) pendente | Concluir gate integrado #25 e depois confirmar DHT22/LED, safe state e timing no Pi |
| [#25](https://github.com/Krydelmany/nexus/issues/25) | C1–C4: armazenamento, aprovação e execução/recuperação local | C5 catálogo/API e experimento pareado integrado; revisar/mesclar os checkpoints antes da coleta |
| [#27](https://github.com/Krydelmany/nexus/issues/27) | Bloqueada pelo fluxo manual validado | Gerar uma vez, revisar e congelar um candidato; registrar origem/custo; reusar sem LLM |
| [#28](https://github.com/Krydelmany/nexus/issues/28) | Protocolo existe; coleta principal pendente | Matriz pareada, piloto, emenda quantitativa e holdout congelado; separar erros do harness |
| [#33](https://github.com/Krydelmany/nexus/issues/33) | Implementação deste refinamento | Registro start/end, rejeições, proveniência e auditoria de cobertura/pares; aceite após revisão/merge |
| [#34](https://github.com/Krydelmany/nexus/issues/34) | Implementação deste refinamento | CI de schemas e testes determinísticos; verificar o resultado real do Actions |
| [#35](https://github.com/Krydelmany/nexus/issues/35) | Atualização documental/tracker deste refinamento | Manter este mapa, docs e topo das issues alinhados; aceite após revisão/merge |
| [#26](https://github.com/Krydelmany/nexus/issues/26) | Apresentação, fora do caminho crítico | Usar componentes existentes para versão/evidência/estado após #25; sem novo renderer genérico |
| [#29](https://github.com/Krydelmany/nexus/issues/29) | Pesquisa paralela | Autor/orientação definem profundidade final; mapeamento dirigido não é RSL exaustiva |
| [#31](https://github.com/Krydelmany/nexus/issues/31) | Trabalho futuro | PC Agent, rede e providers remotos não são dependências do experimento local |

## O que não pode ser confundido

- `draft` em C2 significa armazenamento, não aprovação ou instalação ativa.
- Passar assurance produz evidência; C3 exige uma decisão explícita sobre a revisão exata para emitir grants.
- C4 separa a aprovação do pacote da seleção ativa; apenas o host de execução revalida e abre sessões. `recovering` bloqueia execução.
- As 44 observações da suíte local não são 44 unidades experimentais independentes.
- A etapa runtime fake também roda após falha de assurance para diagnóstico; não prova
  efeito após admissão real no produto.
- ACK do adapter não prova observação física independente do LED.
- B3 é opcional. Ausência de binding completo deve limitar as alegações de tampering.

## Fontes de decisão

- [North Star](TCC_NORTH_STAR.md): pergunta e cortes de escopo.
- [Pré-registro](experiments/policy-drift-preregistration.md): hipóteses, unidade
  experimental, emendas e critérios antes do holdout.
- [Runner](experiments/assurance-runner-v0.1.md): comportamento executável e limitações.
- [Lifecycle](experiments/package-lifecycle-v0.1.md): C1–C4 e critérios pendentes C5.
- [Refinamento #25](https://github.com/Krydelmany/nexus/issues/25#issuecomment-5576724562):
  como integrar evidência, grants, execução e recuperação.
- [Refinamento #28](https://github.com/Krydelmany/nexus/issues/28#issuecomment-5576724410):
  denominadores, classificação, cobertura e congelamento.

As propostas amplas nos corpos antigos das issues foram preservadas para contexto.
O bloco de escopo atual no topo e o pré-registro indicam o que vale para o TCC.
