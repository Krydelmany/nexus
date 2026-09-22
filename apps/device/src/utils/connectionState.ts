import type { ConnectionState } from '../hooks/useDeviceController'

// Rótulos/cores dos estados de conexão usados pela régua e pelo painel de espera.
// Em módulo próprio para não quebrar a regra de fast-refresh nos componentes.

export const CONNECTION_LABEL: Record<ConnectionState, string> = {
  connected: 'Nexus Core',
  reconnecting: 'Reconectando',
  offline: 'Offline',
}

// Cor do LED/marca de conexão — MONOCROMÁTICA por padrão: o painel é
// monocromático e o ponto verde destoava. Reconectar é a única exceção
// semântica (âmbar, respirando); offline simplesmente apaga.
export const CONNECTION_COLOR: Record<ConnectionState, string> = {
  connected: 'var(--text-secondary)',
  reconnecting: 'var(--timer-orange)',
  offline: 'var(--text-disabled)',
}

export const CONNECTION_IDLE_TEXT: Record<ConnectionState, string> = {
  connected: 'Conectado ao Nexus Core',
  reconnecting: 'Reconectando ao Nexus Core…',
  offline: 'Sem conexão com o Nexus Core',
}
