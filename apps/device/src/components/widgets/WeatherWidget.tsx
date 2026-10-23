import type { WeatherWidget as WeatherWidgetData, WeatherCondition } from 'shared-types'
import { Readout } from './InstrumentParts'
import { S, getWidgetForm, ink } from './widgetForm'

/**
 * WeatherWidget — estilo "hero card" (referência: Samsung One UI). A cor NÃO é
 * um acento sutil como no resto dos widgets — aqui ela é o conteúdo: gradiente
 * de céu real preenche o card inteiro. Condição real (WMO weathercode) + dia/noite
 * real (current_weather.is_day) dirigem cor/ícone/animação.
 *
 * Responsivo: 1 linha = faixa (temperatura + cidade + previsão inline); 2 linhas
 * = hero + previsão em barras; 3–4 linhas = hero grande + barras de temperatura
 * calibradas + frase comparativa. Sem leitura, o céu dessatura e a faixa vira
 * "Sincronizando".
 */

type ConditionVisual = {
  // `size` aceita comprimento CSS (ex: S(58)) — atributo width/height de SVG não
  // aceita calc, então o tamanho vai por style e o ícone acompanha o --ui-scale
  // do perfil (One UI: conteúdo escalável; antes o texto crescia e o ícone não).
  icon: (isDay: boolean, size: number | string) => React.ReactNode
}

// Céus estilo iPhone — gradientes VERTICAIS de cores de céu reais (topo mais
// claro → base mais funda), nunca mistura de acento com preto.
const SKY: Record<string, [string, string]> = {
  'clear-day':    ['#47A4E8', '#2E66C2'], // azul céu limpo
  'clear-night':  ['#2E3D6B', '#151B33'], // índigo profundo
  'clouds-day':   ['#7286A0', '#4A5A70'], // cinza-azulado suave
  'clouds-night': ['#3A4560', '#1C2338'],
  fog:            ['#6B7480', '#3D434D'],
  rain:           ['#54718F', '#2C3D50'],
  storm:          ['#4C4668', '#262138'],
  snow:           ['#7E96AC', '#4E5F6F'],
}

const CONDITION_TEXT: Record<WeatherCondition, string> = {
  clear:  'Céu limpo',
  clouds: 'Nublado',
  fog:    'Névoa',
  rain:   'Chuva',
  storm:  'Tempestade',
  snow:   'Neve',
}

function SunIcon({ size }: { size: number | string }) {
  return (
    <svg viewBox="0 0 42 42" fill="none" style={{ width: size, height: size, display: 'block' }}>
      <defs>
        <radialGradient id="sunCore" cx="40%" cy="35%" r="65%">
          <stop offset="0%" stopColor="#FFF3CE" />
          <stop offset="100%" stopColor="#FFD34D" />
        </radialGradient>
      </defs>
      <g style={{ transformOrigin: '21px 21px', animation: 'weatherSunRotate 26s linear infinite' }}>
        {Array.from({ length: 8 }).map((_, i) => (
          <rect key={i} x="19.5" y="1" width="3" height="6" rx="1.5" fill="#FFD34D"
            opacity="0.9" transform={`rotate(${i * 45} 21 21)`} />
        ))}
      </g>
      <circle cx="21" cy="21" r="11" fill="url(#sunCore)" />
    </svg>
  )
}

function MoonIcon({ size }: { size: number | string }) {
  return (
    <svg viewBox="0 0 42 42" fill="none" style={{ width: size, height: size, display: 'block' }}>
      <defs>
        <radialGradient id="moonCore" cx="35%" cy="30%" r="75%">
          <stop offset="0%" stopColor="#FFFFFF" />
          <stop offset="100%" stopColor="#D6D2F2" />
        </radialGradient>
      </defs>
      <g transform="translate(5,5) scale(1.7)">
        <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" fill="url(#moonCore)" />
      </g>
    </svg>
  )
}

function CloudShape({ fill, opacity = 1 }: { fill: string, opacity?: number }) {
  return (
    <path
      d="M9 30a7 7 0 0 1-.7-14 9.5 9.5 0 0 1 18.3-3A7.2 7.2 0 0 1 26 30H9z"
      fill={fill}
      opacity={opacity}
    />
  )
}

function CloudsIcon({ isDay, size }: { isDay: boolean; size: number | string }) {
  return (
    <svg viewBox="0 0 42 42" fill="none" style={{ width: size, height: size, display: 'block', animation: 'weatherCloudDrift 6s ease-in-out infinite' }}>
      {!isDay && (
        <circle cx="27" cy="12" r="7" fill="#EDEAFF" opacity="0.95" />
      )}
      <CloudShape fill={isDay ? '#F2F5FA' : '#C3CBDD'} />
    </svg>
  )
}

function FogIcon({ size }: { size: number | string }) {
  return (
    <svg viewBox="0 0 42 42" fill="none" style={{ width: size, height: size, display: 'block', animation: 'weatherFogBreathe 3s ease-in-out infinite' }}>
      <rect x="6" y="14" width="30" height="4" rx="2" fill="var(--text-tertiary)" opacity="0.7" />
      <rect x="3" y="21" width="36" height="4" rx="2" fill="var(--text-tertiary)" />
      <rect x="9" y="28" width="24" height="4" rx="2" fill="var(--text-tertiary)" opacity="0.7" />
    </svg>
  )
}

function RainIcon({ size }: { size: number | string }) {
  return (
    <svg viewBox="0 0 42 42" fill="none" style={{ width: size, height: size, display: 'block' }}>
      <CloudShape fill="#DCE5F0" />
      {[13, 21, 29].map((x, i) => (
        <ellipse
          key={x} cx={x} cy="32" rx="1.6" ry="3" fill="#9CC7F5"
          style={{ animation: 'weatherRainDrop 1.1s linear infinite', animationDelay: `${i * 0.25}s` }}
        />
      ))}
    </svg>
  )
}

function StormIcon({ size }: { size: number | string }) {
  return (
    <svg viewBox="0 0 42 42" fill="none" style={{ width: size, height: size, display: 'block' }}>
      <CloudShape fill="#C9C3E4" />
      <polygon
        points="24,26 18,35 22,35 19,42 30,30 25,30 27,26"
        fill="#FFD34D"
        style={{ animation: 'weatherBoltFlash 1.8s ease-in-out infinite' }}
      />
    </svg>
  )
}

function SnowIcon({ size }: { size: number | string }) {
  return (
    <svg viewBox="0 0 42 42" fill="none" style={{ width: size, height: size, display: 'block' }}>
      <CloudShape fill="#CFEFF7" />
      {[13, 21, 29].map((x, i) => (
        <circle
          key={x} cx={x} cy="32" r="1.8" fill="var(--stat-cyan)"
          style={{ transformOrigin: `${x}px 32px`, animation: 'weatherSnowFall 2.6s linear infinite', animationDelay: `${i * 0.4}s` }}
        />
      ))}
    </svg>
  )
}

const CONDITION_VISUALS: Record<WeatherCondition, ConditionVisual> = {
  clear: { icon: (isDay, size) => (isDay ? <SunIcon size={size} /> : <MoonIcon size={size} />) },
  clouds: { icon: (isDay, size) => <CloudsIcon isDay={isDay} size={size} /> },
  fog: { icon: (_isDay, size) => <FogIcon size={size} /> },
  rain: { icon: (_isDay, size) => <RainIcon size={size} /> },
  storm: { icon: (_isDay, size) => <StormIcon size={size} /> },
  snow: { icon: (_isDay, size) => <SnowIcon size={size} /> },
}

function getGradient(condition: WeatherCondition, isDay: boolean, mode: 'light' | 'dark'): string {
  const key = (condition === 'clear' || condition === 'clouds')
    ? `${condition}-${isDay ? 'day' : 'night'}`
    : condition
  const [top, bottom] = SKY[key] ?? SKY['clouds-day']
  // Modo claro: o mesmo céu, lavado na superfície do painel — a condição continua
  // reconhecível pela cor e o texto (tokens) fica escuro e legível por cima.
  if (mode === 'light') {
    return `linear-gradient(180deg, color-mix(in srgb, ${top} 30%, var(--surface-1)) 0%, color-mix(in srgb, ${bottom} 42%, var(--surface-1)) 100%)`
  }
  return `linear-gradient(180deg, ${top} 0%, ${bottom} 100%)`
}

// Nuvens e lua são quase brancas: no céu claro precisam de sombra para não sumir.
const LIGHT_ICON_SHADOW = 'drop-shadow(0 2px 4px rgba(0, 0, 0, 0.22))'

const TREND_TEXT: Record<WeatherWidgetData['temp_trend'], string> = {
  up: 'Hoje a temperatura será mais alta que a de ontem',
  down: 'Hoje a temperatura será mais baixa que a de ontem',
  same: 'Hoje a temperatura fica parecida com a de ontem',
}

const TREND_TAG: Record<WeatherWidgetData['temp_trend'], string> = {
  up: 'Acima de ontem',
  down: 'Abaixo de ontem',
  same: 'Estável',
}

export function WeatherWidget({
  widget,
  compactForScale = false,
  mode = 'dark',
}: {
  widget: WeatherWidgetData
  compactForScale?: boolean
  mode?: 'light' | 'dark'
}) {
  const form = getWidgetForm(widget)
  const isLoading = widget.value === '--'
  const numeric = Number.parseFloat(widget.value)
  const hasReading = !isLoading && Number.isFinite(numeric)
  const visual = CONDITION_VISUALS[widget.condition] ?? CONDITION_VISUALS.clouds
  const gradient = getGradient(widget.condition, widget.is_day ?? true, mode)
  const iconFilter = mode === 'light' ? LIGHT_ICON_SHADOW : undefined
  const conditionText = isLoading ? 'Sincronizando' : CONDITION_TEXT[widget.condition] ?? 'Clima'

  const iconSize = form.stage ? 76 : form.roomy ? 58 : form.single ? 36 : 44
  // Local é dado, não rótulo: sem `city` o card NÃO cai no label do tipo
  // ("Clima"), senão o nome genérico volta pela porta dos fundos.
  const place = (widget.city ?? '').trim()
  const forecast = widget.forecast ?? []
  const forecastTemps = forecast.map(d => d.temp).filter(t => Number.isFinite(t))
  const fMin = forecastTemps.length ? Math.min(...forecastTemps) : 0
  const fMax = forecastTemps.length ? Math.max(...forecastTemps) : 1
  const fRange = fMax - fMin || 1

  return (
    <div
      className="widget-card h-full flex flex-col relative overflow-hidden"
      data-layout={compactForScale ? 'scaled-compact' : 'standard'}
      style={{
        background: gradient,
        boxShadow: `inset 0 1px 0 rgba(255,255,255,0.16), inset 0 0 0 1px rgba(255,255,255,0.04), 0 4px 24px rgba(0,0,0,${mode === 'light' ? 0.18 : 0.45})`,
        padding: form.single ? '10px 14px' : form.roomy ? '18px 20px 16px' : compactForScale ? '14px 16px 12px' : '18px 20px 16px',
        gap: form.single ? 4 : 8,
        // Sem leitura: céu dessatura — estado de carregamento/erro sem perder o card
        filter: hasReading ? undefined : 'saturate(0.45)',
        transition: 'filter 400ms ease',
      }}
    >
      {form.single ? (
        // ── 1 linha: faixa horizontal (leitura + cidade/condição + previsão) ──
        <div className="flex items-center" style={{ gap: S(12), minWidth: 0, height: '100%' }}>
          <Readout
            value={hasReading ? Math.round(numeric) : '--'}
            unit={widget.unit}
            valueSize={form.narrow ? 36 : 42}
            unitSize={16}
            accent={ink(75)}
            loading={!hasReading && isLoading}
            className="weather-readout"
          />
          <div className="flex flex-col" style={{ minWidth: 0, flex: 1 }}>
            {place && (
              <span
                className="truncate"
                style={{ fontFamily: 'var(--font-sans)', fontSize: S(12), fontWeight: 600, color: 'var(--text-primary)', lineHeight: 1.15 }}
              >
                {place}
              </span>
            )}
            <span
              className="truncate"
              style={{ fontFamily: 'var(--font-mono)', fontSize: S(9), color: ink(62), letterSpacing: '0.06em', textTransform: 'uppercase' }}
            >
              {conditionText} · {TREND_TAG[widget.temp_trend ?? 'same']}
            </span>
          </div>
          {/* 1 linha larga: previsão inline (espaço extra vira contexto) */}
          {forecast.length > 0 && !form.narrow && (
            <div className="flex items-center" style={{ gap: 6, flexShrink: 0 }}>
              {forecast.map(day => (
                <div
                  key={day.label}
                  className="flex flex-col items-center"
                  style={{ background: ink(10), borderRadius: 8, padding: '3px 6px', minWidth: S(40) }}
                >
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: S(8), color: ink(55), letterSpacing: '0.04em' }}>
                    {day.label}
                  </span>
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: S(12), fontWeight: 600, color: 'var(--text-primary)', fontFeatureSettings: '"tnum"' }}>
                    {day.temp}°
                  </span>
                </div>
              ))}
            </div>
          )}
          {hasReading && <div style={{ flexShrink: 0, filter: iconFilter }}>{visual.icon(widget.is_day ?? true, S(iconSize))}</div>}
        </div>
      ) : (
        <>
          {/* Topo: temperatura + cidade/condição à esquerda, ícone hero à direita */}
          <div className="flex items-start justify-between" style={{ minWidth: 0 }}>
            <div className="flex flex-col" style={{ minWidth: 0 }}>
              <Readout
                value={hasReading ? Math.round(numeric) : '--'}
                unit={widget.unit}
                valueSize={form.roomy ? 62 : 46}
                unitSize={form.roomy ? 22 : 18}
                accent={ink(75)}
                loading={!hasReading && isLoading}
                className="weather-readout"
              />
              <div className="flex items-center" style={{ gap: S(6), marginTop: compactForScale ? 5 : 8, minWidth: 0 }}>
                {place && (
                  <>
                    <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke={ink(70)} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ flexShrink: 0 }}>
                      <path d="M12 21s7-6.5 7-12a7 7 0 0 0-14 0c0 5.5 7 12 7 12z" />
                      <circle cx="12" cy="9" r="2.5" />
                    </svg>
                    <span
                      className="truncate"
                      style={{ fontFamily: 'var(--font-sans)', fontSize: S(13), color: ink(78), fontWeight: 500 }}
                    >
                      {place}
                    </span>
                  </>
                )}
                <span
                  style={{ fontFamily: 'var(--font-mono)', fontSize: S(9), color: ink(55), letterSpacing: '0.06em', textTransform: 'uppercase', flexShrink: 0 }}
                >
                  {conditionText}
                </span>
              </div>
            </div>
            {hasReading && <div style={{ flexShrink: 0, filter: iconFilter }}>{visual.icon(widget.is_day ?? true, S(iconSize))}</div>}
          </div>

          {/* 3–4 linhas: frase comparativa (contexto qualitativo) */}
          {form.roomy && hasReading && (
            <span
              style={{
                fontFamily: 'var(--font-sans)',
                fontSize: S(12),
                color: ink(68),
                lineHeight: 1.35,
                maxWidth: '78%',
              }}
            >
              {TREND_TEXT[widget.temp_trend ?? 'same']}
            </span>
          )}

          {/* Previsão: barras de temperatura calibradas entre os dias */}
          {forecast.length > 0 && (
            <div className="flex gap-1.5" style={{ marginTop: 'auto', minWidth: 0 }}>
              {forecast.map((day) => {
                const barPct = forecastTemps.length > 1
                  ? 18 + ((day.temp - fMin) / fRange) * 82
                  : 45
                return (
                  <div
                    key={day.label}
                    className="flex-1 flex flex-col items-center justify-end"
                    style={{
                      background: ink(10),
                      borderRadius: 10,
                      padding: form.roomy ? '6px 2px' : '4px 2px',
                      minWidth: 0,
                      gap: 4,
                      height: S(form.roomy ? 58 : 42),
                    }}
                  >
                    <span style={{ fontFamily: 'var(--font-mono)', fontSize: S(8), color: ink(55), letterSpacing: '0.04em' }}>
                      {day.label}
                    </span>
                    <span style={{ fontFamily: 'var(--font-mono)', fontSize: S(12), fontWeight: 600, color: 'var(--text-primary)', fontFeatureSettings: '"tnum"' }}>
                      {day.temp}°
                    </span>
                    <div style={{ width: '54%', height: S(form.roomy ? 18 : 8), borderRadius: 999, background: ink(16), display: 'flex', alignItems: 'flex-end', overflow: 'hidden' }}>
                      <div style={{ width: '100%', height: `${barPct}%`, background: ink(80), borderRadius: 999, transition: 'height 400ms cubic-bezier(0.22, 1, 0.36, 1)' }} />
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </>
      )}
    </div>
  )
}
