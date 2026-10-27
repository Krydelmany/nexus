import type { LlmChoice, LlmOptions } from './actionCandidatesApi'

/**
 * Provedor e modelo da IA, os mesmos da tela de Configurações. Segmentados como as
 * versões: o <select> nativo abre a paleta do SO, fora do tema.
 */
export function LlmChoicePicker({ llmOptions, choice, onPick }: {
  llmOptions: LlmOptions | null
  choice: LlmChoice | null
  onPick: (choice: LlmChoice) => void
}) {
  const providers = llmOptions?.providers ?? []
  const chosenProvider = providers.find(item => item.id === choice?.provider)
  return (
    <div className="action-pkg__choice">
      <span className="action-pkg__choice-label">Provedor</span>
      <div className="plugins-versions" role="radiogroup" aria-label="Provedor">
        {providers.map(item => (
          <button
            key={item.id}
            type="button"
            role="radio"
            aria-checked={choice?.provider === item.id}
            className="plugins-segment"
            disabled={!item.available}
            title={item.available ? undefined : 'Sem chave configurada no Nexus Core'}
            onClick={() => onPick({ provider: item.id, model: item.default_model })}
          >
            {item.label}
            {!item.available && <span className="plugins-segment__meta">sem chave</span>}
          </button>
        ))}
      </div>
      <span className="action-pkg__choice-label">Modelo</span>
      <div className="plugins-versions" role="radiogroup" aria-label="Modelo">
        {(chosenProvider?.models ?? []).map(item => (
          <button
            key={item.id}
            type="button"
            role="radio"
            aria-checked={choice?.model === item.id}
            className="plugins-segment"
            onClick={() => choice && onPick({ provider: choice.provider, model: item.id })}
          >
            {item.label}
          </button>
        ))}
      </div>
      {!choice && llmOptions && <span>Nenhum provedor tem chave configurada no Nexus Core.</span>}
    </div>
  )
}
