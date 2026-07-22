# Reinício do timer após a conclusão

## Objetivo

Permitir que o usuário reinicie um timer concluído com um único toque. O reinício restaura a duração original e começa a contagem imediatamente.

## Comportamento

- Quando a contagem chega a zero, o backend define `remaining: 0` e `running: false` na mesma atualização.
- O widget concluído mantém `00:00` visível e exibe o estado `Finalizado · toque para reiniciar`.
- Um toque no widget concluído envia `timer.restart` com o estado do widget-alvo.
- `timer.restart` devolve uma atualização do widget com `remaining` igual a `duration` e `running: true`.
- Enquanto houver tempo restante, o toque continua enviando `timer.toggle` para iniciar ou pausar.
- A ação existente `timer.reset` continua restaurando a duração em estado pausado.

## Componentes afetados

### Backend

`services/nexus-core/plugins/timer.py` passa a registrar e executar a ação de instância `restart`. O `on_tick` também encerra o estado de execução no mesmo tick que reduz `remaining` para zero.

### Device

`apps/device/src/components/widgets/TimerWidget.tsx` deriva o estado concluído quando `remaining <= 0` e o timer não está rodando. Nesse estado, ele altera o texto de status e envia `timer.restart` ao toque; nos demais estados, mantém `timer.toggle`.

## Fluxo de dados

1. O tick reduz o último segundo para zero e retorna o widget parado.
2. O device recebe a atualização e renderiza o estado concluído.
3. O usuário toca no card.
4. O device envia `timer.restart` com `widget_state`.
5. O plugin restaura a duração, inicia a contagem e transmite a atualização normal do widget.

## Validação e erros

- `timer.restart` exige `widget_state`, seguindo o padrão de `toggle` e `reset`.
- Uma duração ausente, não numérica ou não positiva impede o reinício e retorna erro, sem produzir um timer rodando em zero.
- A mudança não adiciona som, notificação, repetição automática ou configuração de duração no device.

## Testes

- Teste do plugin confirma que o último tick produz `remaining: 0` e `running: false`.
- Teste do plugin confirma que `restart` restaura a duração e inicia a contagem.
- Teste do plugin confirma que `restart` rejeita estado ausente ou duração inválida.
- Teste do componente confirma que um timer concluído mostra o texto de conclusão e envia `timer.restart` ao toque.
- Teste do componente confirma que um timer não concluído continua enviando `timer.toggle`.

