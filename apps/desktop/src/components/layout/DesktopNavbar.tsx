export function DesktopNavbar({ connected }: { connected: boolean }) {
  return (
    <nav className="h-14 flex items-center justify-between px-6 border-b" style={{ borderColor: 'var(--border)', background: 'var(--bg)' }}>
      <div className="flex items-center gap-8">
        <a href="#" className="flex items-center gap-2.5 no-underline" style={{ color: 'var(--text-primary)' }}>
          <span className="text-[15px] font-semibold tracking-tight">Nexus</span>
        </a>
        <div className="flex gap-1">
          <button className="px-3.5 py-1.5 rounded-lg text-[13px] font-medium" style={{ background: 'var(--surface-2)', color: 'var(--text-primary)' }}>Dashboard</button>
          <button className="px-3.5 py-1.5 rounded-lg text-[13px] opacity-50 cursor-not-allowed" style={{ color: 'var(--text-secondary)' }}>Dispositivo</button>
          <button className="px-3.5 py-1.5 rounded-lg text-[13px] opacity-50 cursor-not-allowed" style={{ color: 'var(--text-secondary)' }}>Plugins</button>
          <button className="px-3.5 py-1.5 rounded-lg text-[13px] opacity-50 cursor-not-allowed" style={{ color: 'var(--text-secondary)' }}>Console</button>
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