import { useTheme } from '../../contexts/ThemeContext'

interface SupportPanelProps {
  connected: boolean
}

const GITHUB_URL = 'https://github.com/Krydelmany/nexus'

export function SupportPanel({ connected }: SupportPanelProps) {
  const { T } = useTheme()

  return (
    <main style={{ flex: 1, overflow: 'auto', padding: '48px clamp(28px, 6vw, 96px)', color: T.t1 }}>
      <div style={{ maxWidth: 680 }}>
        <span style={{ color: T.violet2, fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 700, letterSpacing: '0.12em' }}>SUPORTE</span>
        <h1 style={{ margin: '10px 0 12px', fontFamily: T.sans, fontSize: 'calc(30px * var(--ui-scale, 1))', letterSpacing: '-0.03em' }}>Como podemos ajudar?</h1>
        <p style={{ margin: 0, color: T.t2, fontFamily: T.sans, fontSize: 'calc(14px * var(--ui-scale, 1))', lineHeight: 1.6 }}>Encontre o código, acompanhe o desenvolvimento e reporte problemas do Nexus.</p>

        <section style={{ marginTop: 30, padding: 22, borderRadius: 14, background: T.s1, border: `1px solid ${T.border}` }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, color: connected ? T.green : T.rose, fontFamily: T.sans, fontSize: 'calc(13px * var(--ui-scale, 1))' }}>
            <span style={{ width: 8, height: 8, borderRadius: '50%', background: 'currentColor', boxShadow: `0 0 8px currentColor` }} />
            {connected ? 'Nexus Core conectado' : 'Nexus Core desconectado'}
          </div>
          <p style={{ margin: '12px 0 0', color: T.t3, fontFamily: T.sans, fontSize: 'calc(13px * var(--ui-scale, 1))', lineHeight: 1.5 }}>Se houver falha de conexão, confirme se o serviço do Nexus Core está em execução antes de abrir um relato.</p>
        </section>

        <a href={GITHUB_URL} target="_blank" rel="noreferrer" className="tactile-btn" style={{ marginTop: 14, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 16, padding: '16px 18px', borderRadius: 12, background: T.s2, border: `1px solid ${T.borderV}`, color: T.t1, textDecoration: 'none', fontFamily: T.sans }}>
          <span><strong style={{ display: 'block', fontSize: 'calc(14px * var(--ui-scale, 1))' }}>Repositório no GitHub</strong><small style={{ display: 'block', marginTop: 4, color: T.t3 }}>Código-fonte, documentação e issues do projeto</small></span>
          <span aria-hidden="true" style={{ color: T.violet2, fontSize: 20 }}>↗</span>
        </a>
      </div>
    </main>
  )
}
