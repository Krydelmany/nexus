# Nexus — North Star do TCC

> **Status em 2026-08-21:** escopo congelado para implementação experimental. Esse
> congelamento define o que construir e medir; não transforma o mapeamento de literatura
> em revisão exaustiva nem antecipa o resultado do experimento.

## Frase da tese

> O Nexus avalia, em um plugin IoT de baixo risco sintetizado por LLM e executado num
> Raspberry Pi, o efeito causal de substituir políticas mantidas independentemente por
> mecanismos derivados de um `PluginSpec` canônico, sob policy drift deliberado, medindo
> false accepts, efeitos indevidos, recuperação e overhead.

O produto de UI reconfigurável continua sendo a plataforma demonstrável. A contribuição
acadêmica ativa é a **replicação/extensão experimental**, não UI generativa, hardware com
LLM, contrato, sandbox, capability enforcement, rollback ou sua combinação informal.

## Pergunta principal

> Em um plugin IoT de baixo risco sintetizado por LLM, derivar as políticas de validação,
> instalação e mediação em runtime de um `PluginSpec` canônico reduz false accepts e
> efeitos indevidos sob policy drift deliberado, quando comparado a cópias independentes
> inicialmente equivalentes, e qual é o custo em overhead e recuperação no Raspberry Pi?

Subquestão opcional: binding por hash entre pacote, spec, suíte, evidência e instalação
detecta tampering adicional em relação à derivação canônica sem binding?

## Posicionamento permitido

- política compartilhada, contratos, manifests, gates e runtime enforcement são mecanismos anteriores;
- LLM em hardware físico e sistemas de sensores também possuem antecedentes;
- comparações de lógica duplicada versus fonte compartilhada já existem em outros domínios;
- o Nexus testa a validade externa desses mecanismos numa ablação física e controlada de plugins IoT.

Formulação obrigatória para qualquer alegação de ausência:

> Não identificamos, no corpus e protocolo registrados, avaliação da ablação específica proposta.

Não usar “primeiro sistema”, “ninguém faz”, “prova segurança” ou equivalentes.

## Caso único

`thermal-guardian`:

- `sensor:dht22.read` para temperatura/umidade;
- decisão local por limiar;
- `actuator:led.set` como efeito de baixo risco;
- LED desligado como safe state;
- fake adapters antes do DHT22/LED físico;
- UI composta somente com tipos já suportados;
- nenhuma dependência de PC remoto ou múltiplos providers.

Dois pacotes serão congelados: um baseline humano e um candidato produzido uma única vez
por LLM. A comparação B1×B2 usa o mesmo pacote em cada par; H×L é apenas análise secundária.

## Condições

| Condição | Uso |
|---|---|
| B0 — legado | descrição/piloto; fora da inferência causal |
| B1 — políticas duplicadas | controle com representações independentes inicialmente equivalentes |
| B2 — política derivada | tratamento com projeções do mesmo `PluginSpec` |
| B3 — binding | extensão opcional de B2 com hashes e invalidação |

B1 e B2 são o núcleo. B3 não bloqueia a tese, mas sua ausência proíbe claims de binding e
tampering completos. O caminho inseguro B1 existe apenas no runner experimental.

## Desfechos centrais

- false accepts e false blocks por operador;
- comando indevido que alcança/confirma no adapter;
- tempo até detecção e safe state;
- recuperação e estado final;
- latência p50/p95, CPU e RAM no Pi;
- diferença entre fake e hardware;
- custo da síntese separado do overhead determinístico.

Comando, confirmação do adapter e efeito fisicamente observado são fatos diferentes. Sem
sensor independente do LED, a monografia não afirmará observação física direta.

## Fonte normativa do experimento

O desenho completo, operadores, oráculos, unidade experimental, fases e regra de emendas
estão em
[`experiments/policy-drift-preregistration.md`](experiments/policy-drift-preregistration.md).
Em divergência de escopo experimental, esse pré-registro vence documentos históricos.

## Sequência obrigatória

```text
#32 → #23 → #24/#30/#19-A → #25 → #19-B → #27 → #28
```

- #32 corrige taxonomia e dados antes do piloto;
- #23 define o spec e a variável B1/B2;
- #24/#30/#19-A formam a fatia local com broker, runner, pacote humano e fakes;
- #25 acrescenta lifecycle mínimo;
- #19-B confirma no hardware;
- #27 produz e congela um candidato LLM;
- #28 executa o estudo.

#26 serve à apresentação e não bloqueia o experimento. #31 é trabalho futuro. #29
permanece aberta como pesquisa paralela sob decisão do autor/orientação.

## Cortes de escopo

- sem marketplace;
- sem Nexus Agent/PC remoto;
- sem múltiplos sistemas operacionais, LLMs, plugins ou famílias de hardware;
- sem comparação Ethernet/Wi-Fi;
- sem digital twin;
- sem ledger, assinatura ou criptografia nova;
- sem UI generativa como eixo de originalidade;
- sem estudo com usuários;
- sem atuação safety-critical;
- sem gerenciador universal de pacotes.

## O que já existe versus o que será construído

O Nexus atual fornece orquestração Gemini, plugins estáticos, UI 800×480, sandbox
AST/RestrictedPython/subprocesso, aprovação humana, ações allow-listed, métricas e rollback
de layout. A fundação contratual da #23 já existe: `PluginSpec` v0.2, fixtures independentes
B1, derivações B2, modelo isolado B3 e operadores de drift. A fundação local da #24 também
existe com protocolo, grants, monitor de políticas, FakeDht22/FakeLed, safe state,
telemetria e o pacote humano executado em subprocesso por ciclo. A #30 fornece runner
local nas etapas assurance/runtime, B1 independente/B2 derivado, fault injection,
oráculos humanos e EvidenceManifest com hashes e observações. C1/C2 da #25 já fornecem
inventário e armazenamento transacional recuperável em `draft`. C3 acrescenta evidência
produzida pelo host, revisão explícita e grants persistentes, com migração controlada do
banco. C4 acrescenta slots persistentes, execução do snapshot aprovado e recuperação
local com fakes. C5 (catálogo/API, administração/online e experimento pareado sobre o
lifecycle) foi integrado à main pelos PRs #39–#42. UI de instalação (#26) e adapters
físicos DHT22/LED (#19-B) continuam pendentes; a confirmação física e o benchmark do
broker no Pi alimentam #19-B/#28. Consulte os
[checkpoints do lifecycle](experiments/package-lifecycle-v0.1.md).

Os refinamentos #33/#34 preservam tentativas rejeitadas, auditam pares B1/B2 e verificam
automaticamente contratos/testes. São suporte à reprodução; não concluem a coleta #28.
A atualização documental #35 não altera as hipóteses nem acrescenta funcionalidades
ao caminho crítico. O [mapa das issues](GITHUB_ISSUES_OVERVIEW.md) registra as prioridades.

As issues descrevem a extensão experimental; não devem ser usadas para afirmar que Nexus
Guard já está implementado.

## Critério de corte

Uma tarefa só entra no caminho crítico se for necessária para:

1. manter B1 e B2 comparáveis;
2. executar os operadores pré-registrados;
3. observar decisão, efeito, safe state ou overhead;
4. reproduzir o estudo no fake e no Raspberry Pi.

Se não satisfizer um desses itens, fica para apresentação ou trabalho futuro.

## Histórico

O North Star anterior tratava cockpit, UI generativa e adaptação por perfil como tese. Essa
direção continua útil para compreender o produto, mas foi superada como posicionamento
acadêmico pela segunda onda da issue #29. O histórico completo permanece no Git e nos
documentos explicitamente marcados como históricos.
