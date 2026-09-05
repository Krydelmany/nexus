# Lifecycle local v0.1 — implementação da #25

Status: checkpoint C1 implementado; instalação/ativação ainda não disponíveis.
Base publicada: #30 em `5d8e01d`. O recorte ativo é o comentário de 2026-08-22 da #25
e o pré-registro; os itens antigos de providers remotos pertencem à #31.

## Decisões de integração

1. **Separar backend de artefato instalável.** `EvidenceManifest.package_sha256` e
   `ActiveGrant.package_sha256` v0.1 continuam identificando os bytes do backend, para não
   mudar silenciosamente o significado dos contratos existentes. O novo
   `PackageArtifactManifestV01` registra `backend_sha256` e `artifact_sha256` distintos.
   O segundo é o hash canônico da identidade e inventário completo do pacote.
2. **Pacote mínimo:** somente `backend.py` e `plugin-spec.json`, cujos bytes exatos,
   tamanhos e hashes entram no inventário. A declaração de UI já pertence ao spec;
   não haverá bundle JSX/TSX ou renderer genérico nesta issue. Alterar até whitespace
   do spec muda o hash do artefato; seu hash semântico canônico pode permanecer igual.
3. **Registros do host separados:** suíte obrigatória, binding selecionado, evidência,
   digest confiável, aprovação e estado do lifecycle não podem vir como autoridade do
   candidato. O staging pode reunir esses registros para revisão, mas eles não fazem
   parte do conteúdo candidato nem criam um ciclo de hashes com o EvidenceManifest.
4. **Persistência local transacional:** SQLite da biblioteca padrão para metadados,
   slots `active`/`previous` e journal de transições. Nenhuma dependência nova. Os arquivos
   são publicados em staging no mesmo volume, sincronizados e verificados antes do commit
   do ponteiro. DB e filesystem não serão descritos como uma única transação: interrupções
   deixam staging órfão recuperável, nunca um pacote parcialmente instalado ativo.
5. **Rollback condicionado:** revalidar integridade, aprovação e compatibilidade da versão
   anterior. Se ela também estiver inválida, desativar e manter safe state; nunca ativar
   `previous` apenas porque o ponteiro existe. Repetições não podem alternar indefinidamente
   entre versões. Estado persistido `active` não dispensa reconciliação no boot.
6. **Integração com broker:** o callback de quarentena ocorre sob lock do broker. Registrar
   o sinal de maneira idempotente e processar recuperação após liberar a sessão; não
   chamar `ensure_safe_state()` de volta dentro do callback e criar deadlock. O broker já
   tenta safe state antes de entregar o sinal. Falha de persistência bloqueia novas sessões.
7. **Preservar B1/B2:** a rota normal de instalação aceita somente a política derivada e
   evidência autorizável. B1 continua exclusivo do harness de fakes, usando o mesmo motor
   de lifecycle e políticas de instalação independentes para a avaliação. Não adicionar
   um toggle experimental ao endpoint. Binding B3 integral continua opcional.

## Checkpoints de desenvolvimento

| Checkpoint | Entrega | Critério de saída |
|---|---|---|
| C1 — concluído | Identidade, inventário e hashes do artefato | Mesmo snapshot gera mesmo hash; alteração de um byte invalida; arquivos não listados rejeitados; backend nunca importado |
| C2 — próximo | Staging, repositório transacional e máquina de estados | Reinício/interrupção recuperáveis; conflitos não sobrescrevem versões; path traversal/symlinks bloqueados na captura; transições inválidas rejeitadas |
| C3 | Gate de evidência, revisão e grants persistentes | Evidência vem do host; B1 não autoriza produto; pacote/spec/suíte incompatíveis rejeitados; aprovação pertence à versão exata |
| C4 | Ativação, safe state, quarentena e rollback | Slots atualizados atomicamente; snapshot verificado executado; cancelamento, sinal duplicado, crash e anterior corrompido cobertos |
| C5 | Catálogo/API, telemetria e ensaio local integrado | Estados/versões sem dados sensíveis; operações idempotentes; reuso sem Gemini; pacote humano percorre fluxo completo |

Não expor uma API de ativação antes de C3/C4. O checkpoint C1 é uma inspeção de inventário:
um resultado `ok` não significa código seguro, evidência aprovada, grant ou instalação.
Os testes de assurance da #30 continuam responsáveis pela avaliação do candidato.

## Gate para avançar ao hardware

Demonstrar com fakes: candidato → teste → revisão/concessão → staging → active → falha →
safe state/quarentena → previous válida ou desativação → reinício consistente.
Depois seguir #19-B → #27 → #28. A #26 pode apresentar versão/evidência/estado em paralelo
após o catálogo existir; ela não bloqueia o experimento. #29 continua pesquisa paralela.

## Verificação do checkpoint C1

```bash
cd services/nexus-core
./.venv/bin/python -m pytest tests/test_package_artifacts.py -q
```

Implementação em `package_lifecycle/artifacts.py`. A captura segura do filesystem e os
efeitos persistentes começam em C2; C1 recebe exclusivamente um snapshot em memória.
