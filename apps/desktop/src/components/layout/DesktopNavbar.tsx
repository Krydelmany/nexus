export type NavPage = 'dashboard' | 'metrics'

const NAV_ITEMS: { id: NavPage; label: string }[] = [
  { id: 'dashboard', label: 'Assistente' },
  { id: 'metrics', label: 'Métricas' },
]

export function DesktopNavbar({
  connected,
  activePage,
  onNavigate,
}: {
  connected: boolean
  activePage: NavPage
  onNavigate: (page: NavPage) => void
}) {
  return (
    <nav className="h-14 flex items-center justify-between px-6 border-b" style={{ borderColor: 'var(--border)', background: 'var(--bg)' }}>
      <div className="flex items-center gap-8">
        <span className="text-[15px] font-semibold tracking-tight" style={{ color: 'var(--text-primary)' }}>Nexus</span>
        <div className="flex gap-1">
          {NAV_ITEMS.map(({ id, label }) => (
            <button
              key={id}
              onClick={() => onNavigate(id)}
              className="px-3.5 py-1.5 rounded-lg text-[13px] font-medium transition-colors"
              style={
                activePage === id
                  ? { background: 'var(--surface-2)', color: 'var(--text-primary)' }
                  : { color: 'var(--text-secondary)' }
              }
            >
              {label}
            </button>
          ))}
          <button className="px-3.5 py-1.5 rounded-lg text-[13px] opacity-40 cursor-not-allowed" style={{ color: 'var(--text-secondary)' }}>Dispositivo</button>
          <button className="px-3.5 py-1.5 rounded-lg text-[13px] opacity-40 cursor-not-allowed" style={{ color: 'var(--text-secondary)' }}>Plugins</button>
        </div>
      </div>
      <div className="flex items-center gap-4">
        <div className="flex items-center gap-1.5 text-xs" style={{ color: 'var(--text-tertiary)' }}>
          <span className={`w-1.5 h-1.5 rounded-full ${connected ? 'bg-green-500' : 'bg-red-500'}`} />
          <span>{connected ? 'Conectado' : 'Desconectado'}</span>
        </div>
      </div>
    </nav>
  )
}
