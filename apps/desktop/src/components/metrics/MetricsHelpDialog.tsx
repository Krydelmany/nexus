import type { CSSProperties, RefObject } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import { Dialog, DialogBody, DialogHeader } from '../shared/Dialog'

interface MetricsHelpDialogProps {
  open: boolean
  onClose: () => void
  returnFocusRef: RefObject<HTMLButtonElement | null>
}

const GLOSSARY = [
  ['Média', 'Valor típico calculado pela soma das medições dividida pela quantidade de medições.'],
  ['p95', 'Limite abaixo do qual ficaram 95% das medições; evidencia caudas lentas que a média pode esconder.'],
  ['Autoaprovação', 'Parcela das chamadas válidas que não exigiu confirmação manual segundo a política de governança.'],
  ['Risco', 'Classificação usada para decidir se uma ação pode seguir automaticamente ou precisa de confirmação.'],
  ['Fast path', 'Ação do device executada diretamente, sem uma nova decisão do modelo de IA.'],
  ['Tick', 'Ciclo periódico em que widgets e plugins atualizam seu estado no runtime.'],
  ['API health', 'Resultado e latência das consultas do Nexus a serviços externos.'],
] as const

export function MetricsHelpDialog({ open, onClose, returnFocusRef }: MetricsHelpDialogProps) {
  const { T } = useTheme()

  if (!open) return null

  const style = {
    '--metrics-surface': T.s1,
    '--metrics-surface-raised': T.s2,
    '--metrics-border': T.border,
    '--metrics-border-strong': T.borderV,
    '--metrics-text': T.t1,
    '--metrics-muted': T.t2,
    '--metrics-subdued': T.t2,
    '--metrics-info': T.cyan,
    '--metrics-sans': T.sans,
    '--metrics-mono': T.mono,
  } as CSSProperties

  return (
    <Dialog
      placement="end"
      width={470}
      labelledBy="metrics-help-title"
      returnFocusRef={returnFocusRef}
      style={style}
      onClose={onClose}
    >
      <DialogHeader
        titleId="metrics-help-title"
        eyebrow="Guia de leitura"
        title="Entender as métricas"
        onClose={onClose}
        closeLabel="Fechar ajuda"
      />

      <DialogBody>
        <div className="metrics-help-content">
          <section>
            <h3>Para que serve</h3>
            <p>
              Esta tela resume evidências da operação do Nexus: decisão por IA,
              governança, mudanças de layout, ações no device e dependências externas.
            </p>
          </section>

          <section>
            <h3>Janela observada</h3>
            <p>
              O endpoint considera os últimos 2.000 eventos registrados. Eventos de alta
              frequência, como ticks, podem ocupar uma parcela maior dessa janela.
            </p>
          </section>

          <section>
            <h3>Glossário</h3>
            <dl className="metrics-glossary">
              {GLOSSARY.map(([term, description]) => (
                <div key={term}>
                  <dt>{term}</dt>
                  <dd>{description}</dd>
                </div>
              ))}
            </dl>
          </section>

          <section className="metrics-help-caveat">
            <h3>Como interpretar</h3>
            <p>
              Os números são agregados na mesma janela e não são um rastreamento causal.
              Uma chamada de IA, uma mudança de layout e uma ação do device não devem ser
              lidas automaticamente como partes da mesma transação.
            </p>
          </section>
        </div>
      </DialogBody>
    </Dialog>
  )
}
