import { useEffect, useRef, useState } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import { requestActivity, type ActivityEvent } from '../activity/activityApi'
import { describeEvent, formatClock, isProblem } from '../activity/activityModel'
import { Notice } from '../shared/Notice'
import { Skeleton } from '../shared/Skeleton'
import { loadProviders, type ProviderSettings } from '../settings/providerApi'
import { GITHUB_URL, buildDiagnostic, describeProvider, issueUrl } from './supportModel'
import '../shared/page.css'
import './support.css'

interface SupportPanelProps {
  connected: boolean
  deviceConnected?: boolean
  profileName?: string | null
}

type Tone = 'ok' | 'warn' | 'off'

const HELP: ReadonlyArray<{ question: string; answer: string }> = [
  {
    question: 'O dispositivo aparece como não conectado',
    answer: 'Abra o app do dispositivo e confira se ele está na mesma rede do computador e aponta para o endereço do Nexus Core. Quando conectar, esta página e o Estúdio atualizam sozinhos.',
  },
  {
    question: 'O assistente não responde',
    answer: 'Veja em Configurações qual provedor de IA está ativo e se a chave de API dele está no .env do Core (depois de mudar o .env, reinicie o Core). Cada falha aparece em Atividade, no filtro Problemas.',
  },
  {
    question: 'Fiz uma alteração que não queria',
    answer: 'No Estúdio de Widgets use Desfazer: ele volta uma alteração por vez. Tudo o que muda no painel também fica registrado em Atividade.',
  },
  {
    question: 'Quero navegar sem mouse',
    answer: 'Tab percorre os controles e Esc fecha os diálogos. Ao carregar a página, o primeiro Tab mostra "Pular para o conteúdo", que leva direto à tela atual.',
  },
]

function StatusRow({ tone, label, value, hint }: { tone: Tone; label: string; value: string; hint?: string }) {
  return (
    <div className="nx-row support-status">
      <span className="support-dot" data-tone={tone} aria-hidden="true" />
      <div className="nx-row__text">
        <span className="nx-row__label">{label}</span>
        {hint && <span className="nx-row__hint">{hint}</span>}
      </div>
      <span className="nx-row__value">{value}</span>
    </div>
  )
}

export function SupportPanel({ connected, deviceConnected = false, profileName }: SupportPanelProps) {
  const { themeKey } = useTheme()
  const [providers, setProviders] = useState<ProviderSettings | null>(null)
  const [providersFailed, setProvidersFailed] = useState(false)
  const [problems, setProblems] = useState<ActivityEvent[] | null>(null)
  const [copy, setCopy] = useState<'idle' | 'done' | 'failed'>('idle')
  const copyTimer = useRef<number | null>(null)

  useEffect(() => {
    if (!connected) return
    const controller = new AbortController()
    loadProviders(controller.signal)
      .then(settings => { setProviders(settings); setProvidersFailed(false) })
      .catch(() => { if (!controller.signal.aborted) setProvidersFailed(true) })
    requestActivity({ limit: 100, signal: controller.signal })
      .then(page => setProblems(page.events.filter(isProblem)))
      .catch(() => { if (!controller.signal.aborted) setProblems([]) })
    return () => controller.abort()
  }, [connected])

  useEffect(() => () => { if (copyTimer.current !== null) window.clearTimeout(copyTimer.current) }, [])

  const provider = describeProvider(providers)
  const diagnostic = buildDiagnostic({
    connected,
    deviceConnected,
    provider,
    themeKey,
    profileName,
    problems: problems ?? [],
    now: new Date(),
  })

  const copyDiagnostic = async () => {
    try {
      await navigator.clipboard.writeText(diagnostic)
      setCopy('done')
    } catch {
      setCopy('failed')
    }
    if (copyTimer.current !== null) window.clearTimeout(copyTimer.current)
    copyTimer.current = window.setTimeout(() => setCopy('idle'), 3_000)
  }

  const aiLoading = connected && !provider && !providersFailed
  const recent = (problems ?? []).slice(0, 4)

  return (
    <main className="nx-page support" aria-labelledby="support-title">
      <div className="nx-page__inner">
        <header className="nx-page__header">
          <div>
            <h1 id="support-title">Suporte</h1>
            <p>Veja se está tudo no ar, copie um diagnóstico para pedir ajuda e encontre as respostas mais comuns.</p>
          </div>
        </header>

        <section className="nx-page__section" aria-labelledby="support-status-title">
          <h2 id="support-status-title" className="nx-page__title">Estado do sistema</h2>
          <div className="nx-card">
            <StatusRow
              tone={connected ? 'ok' : 'off'}
              label="Nexus Core"
              value={connected ? 'Conectado' : 'Desconectado'}
              hint={connected ? undefined : 'Confirme se o serviço do Core está em execução (porta 8000).'}
            />
            <StatusRow
              tone={!connected ? 'off' : deviceConnected ? 'ok' : 'warn'}
              label="Dispositivo"
              value={!connected ? 'Sem informação' : deviceConnected ? 'Conectado' : 'Não conectado'}
              hint={connected && !deviceConnected ? 'Abra o app do dispositivo na mesma rede.' : undefined}
            />
            {aiLoading ? (
              <div className="nx-row support-status" role="status" aria-busy="true">
                <Skeleton width={8} height={8} radius="50%" />
                <div className="nx-row__text">
                  <Skeleton width={110} height={13} />
                  <span className="nx-visually-hidden">Consultando o provedor de IA</span>
                </div>
                <Skeleton width={130} height={13} />
              </div>
            ) : (
              <StatusRow
                tone={provider ? (provider.available ? 'ok' : 'warn') : 'off'}
                label="Provedor de IA"
                value={provider ? `${provider.label}${provider.model ? ` · ${provider.model}` : ''}` : 'Indisponível'}
                hint={provider && !provider.available ? 'A chave de API deste provedor não está no .env do Core.' : undefined}
              />
            )}
          </div>
        </section>

        <section className="nx-page__section" aria-labelledby="support-diagnostic-title">
          <h2 id="support-diagnostic-title" className="nx-page__title">Pedir ajuda</h2>
          <p className="nx-page__lead">O diagnóstico traz só o estado do sistema e os últimos avisos, sem suas conversas nem o conteúdo dos widgets.</p>
          <div className="support-actions">
            <button type="button" className="nx-btn nx-btn--primary" onClick={() => void copyDiagnostic()}>
              Copiar diagnóstico
            </button>
            <a className="nx-btn" href={issueUrl(diagnostic)} target="_blank" rel="noreferrer">Reportar um problema ↗</a>
            <a className="nx-btn" href={GITHUB_URL} target="_blank" rel="noreferrer">Repositório no GitHub ↗</a>
          </div>
          {copy === 'done' && <Notice kind="success" className="support__notice">Diagnóstico copiado. É só colar na conversa ou na issue.</Notice>}
          {copy === 'failed' && <Notice kind="error" className="support__notice">O navegador não deixou copiar. Selecione e copie o texto manualmente.</Notice>}
          {copy === 'failed' && <pre className="support-diagnostic">{diagnostic}</pre>}
        </section>

        <section className="nx-page__section" aria-labelledby="support-problems-title">
          <h2 id="support-problems-title" className="nx-page__title">Problemas recentes</h2>
          {!connected ? (
            <p className="nx-page__lead">Sem conexão com o Core, não há como consultar o histórico.</p>
          ) : problems === null ? (
            <div className="nx-card" role="status" aria-busy="true">
              <span className="nx-visually-hidden">Carregando problemas recentes</span>
              {[0, 1].map(index => (
                <div key={index} className="nx-row">
                  <div className="nx-row__text"><Skeleton width={`${50 + index * 14}%`} height={13} /><Skeleton width="70%" height={11} /></div>
                  <Skeleton width={36} height={11} />
                </div>
              ))}
            </div>
          ) : recent.length === 0 ? (
            <div className="nx-card"><div className="nx-row"><span className="nx-row__hint">Nenhum aviso nem erro registrado. Tudo certo por aqui.</span></div></div>
          ) : (
            <div className="nx-card">
              {recent.map(event => (
                <div key={event.id} className="nx-row">
                  <span className="support-dot" data-tone={event.severity === 'error' ? 'bad' : 'warn'} aria-hidden="true" />
                  <div className="nx-row__text">
                    <span className="nx-row__label">{event.title}</span>
                    {event.detail && <span className="nx-row__hint">{event.detail}</span>}
                    <span className="nx-visually-hidden">{describeEvent(event)}</span>
                  </div>
                  <span className="nx-row__value">{formatClock(event.ts)}</span>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="nx-page__section" aria-labelledby="support-help-title">
          <h2 id="support-help-title" className="nx-page__title">Respostas rápidas</h2>
          <div className="nx-card support-help">
            {HELP.map(item => (
              <details key={item.question} className="support-help__item">
                <summary>{item.question}</summary>
                <p>{item.answer}</p>
              </details>
            ))}
          </div>
        </section>
      </div>
    </main>
  )
}
