import type { ConnectionState } from '../hooks/useDeviceController'

// Rótulos/cores dos estados de conexão usados pela régua e pelo painel de espera.
// Em módulo próprio para não quebrar a regra de fast-refresh nos componentes.

export const CONNECTION_LABEL: Record<ConnectionState, string> = {
  connected: 'Nexus Core',
  reconnecting: 'Reconectando',
  offline: 'Offline',
}

export const CONNECTION_COLOR: Record<ConnectionState, string> = {
  connected: 'var(--success)',
  reconnecting: 'var(--timer-orange)',
  offline: 'var(--text-disabled)',
}

export const CONNECTION_IDLE_TEXT: Record<ConnectionState, string> = {
  connected: 'Conectado ao Nexus Core',
  reconnecting: 'Reconectando ao Nexus Core…',
  offline: 'Sem conexão com o Nexus Core',
}
