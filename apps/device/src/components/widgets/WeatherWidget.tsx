import type { WeatherWidget as WeatherWidgetData, WeatherCondition } from 'shared-types'

/**
 * WeatherWidget — estilo "hero card" (referência: Samsung One UI). A cor NÃO é
 * um acento sutil como no resto dos widgets — aqui ela é o conteúdo: gradiente
 * saturado preenche o card inteiro, sem borda nenhuma. Condição real (WMO
 * weathercode) + dia/noite real (current_weather.is_day) dirigem cor/ícone.
 */

type ConditionVisual = {
  icon: (isDay: boolean) => React.ReactNode
}

// Céus estilo iPhone — gradientes VERTICAIS de cores de céu reais (topo mais
// claro → base mais funda), nunca mistura de acento com preto (rejeitada pelo
// usuário como "degradê feio"). Amigável é o céu certo, não a cor mais gritante.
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

function SunIcon() {
  return (
    <svg width="42" height="42" viewBox="0 0 42 42" fill="none">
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

function MoonIcon() {
  return (
    <svg width="42" height="42" viewBox="0 0 42 42" fill="none">
      <defs>
        <radialGradient id="moonCore" cx="35%" cy="30%" r="75%">
          <stop offset="0%" stopColor="#FFFFFF" />
          <stop offset="100%" stopColor="#D6D2F2" />
        </radialGradient>
      </defs>
      {/* Crescente Lucide — escala calibrada para caber no viewBox de 42:
          bounds do path ≈ 3..21,5 → ×1.7 + 5 = 10..41,5 (scale 1.75 + translate 9
          estourava até ~46 e cortava a lua à direita/embaixo). */}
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

function CloudsIcon({ isDay }: { isDay: boolean }) {
  return (
    <svg width="42" height="42" viewBox="0 0 42 42" fill="none" style={{ animation: 'weatherCloudDrift 6s ease-in-out infinite' }}>
      {!isDay && (
        <circle cx="27" cy="12" r="7" fill="#EDEAFF" opacity="0.95" />
      )}
      <CloudShape fill={isDay ? '#F2F5FA' : '#C3CBDD'} />
    </svg>
  )
}

function FogIcon() {
  return (
    <svg width="42" height="42" viewBox="0 0 42 42" fill="none" style={{ animation: 'weatherFogBreathe 3s ease-in-out infinite' }}>
      <rect x="6" y="14" width="30" height="4" rx="2" fill="var(--text-tertiary)" opacity="0.7" />
      <rect x="3" y="21" width="36" height="4" rx="2" fill="var(--text-tertiary)" />
      <rect x="9" y="28" width="24" height="4" rx="2" fill="var(--text-tertiary)" opacity="0.7" />
    </svg>
  )
}

function RainIcon() {
  return (
    <svg width="42" height="42" viewBox="0 0 42 42" fill="none">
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

function StormIcon() {
  return (
    <svg width="42" height="42" viewBox="0 0 42 42" fill="none">
      <CloudShape fill="#C9C3E4" />
      <polygon
        points="24,26 18,35 22,35 19,42 30,30 25,30 27,26"
        fill="#FFD34D"
        style={{ animation: 'weatherBoltFlash 1.8s ease-in-out infinite' }}
      />
    </svg>
  )
}

function SnowIcon() {
  return (
    <svg width="42" height="42" viewBox="0 0 42 42" fill="none">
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
  clear: { icon: (isDay) => (isDay ? <SunIcon /> : <MoonIcon />) },
  clouds: { icon: (isDay) => <CloudsIcon isDay={isDay} /> },
  fog: { icon: () => <FogIcon /> },
  rain: { icon: () => <RainIcon /> },
  storm: { icon: () => <StormIcon /> },
  snow: { icon: () => <SnowIcon /> },
}

function getGradient(condition: WeatherCondition, isDay: boolean): string {
  const key = (condition === 'clear' || condition === 'clouds')
    ? `${condition}-${isDay ? 'day' : 'night'}`
    : condition
  const [top, bottom] = SKY[key] ?? SKY['clouds-day']
  return `linear-gradient(180deg, ${top} 0%, ${bottom} 100%)`
}

const TREND_TEXT: Record<WeatherWidgetData['temp_trend'], string> = {
  up: 'Hoje a temperatura será mais alta que a de ontem',
  down: 'Hoje a temperatura será mais baixa que a de ontem',
  same: 'Hoje a temperatura fica parecida com a de ontem',
}

export function WeatherWidget({
  widget,
  compactForScale = false,
}: {
  widget: WeatherWidgetData
  compactForScale?: boolean
}) {
  const isLoading = widget.value === '--'
  const visual = CONDITION_VISUALS[widget.condition] ?? CONDITION_VISUALS.clouds
  const gradient = getGradient(widget.condition, widget.is_day ?? true)
  const displayTemp = isLoading ? '--' : Math.round(parseFloat(widget.value))

  const S = (px: number) => `calc(${px}px * var(--ui-scale, 1))`
  const P = (px: number) => `calc(${px}px * var(--primary-ui-scale, var(--ui-scale, 1)))`

  return (
    <div
      className="widget-card h-full rounded-[26px] flex flex-col relative overflow-hidden"
      data-layout={compactForScale ? 'scaled-compact' : 'standard'}
      style={{
        background: gradient,
        // Bevel sutil (realce só no topo) em vez de borda uniforme — a borda
        // completa lida contra um gradiente saturado lia como "contorno de
        // sticker". Isto dá a mesma sensação de profundidade/"é um widget"
        // sem o rim visível ao redor inteiro do card.
        boxShadow: 'inset 0 1px 0 rgba(255,255,255,0.16), inset 0 0 0 1px rgba(255,255,255,0.04), 0 4px 24px rgba(0,0,0,0.45)',
        padding: compactForScale ? '14px 16px 12px' : '18px 20px 16px',
      }}
    >
      {/* Topo: temperatura + cidade à esquerda, ícone hero à direita */}
      <div className="flex items-start justify-between">
        <div className="flex flex-col" style={{ minWidth: 0 }}>
          <span
            className={isLoading ? 'animate-pulse' : ''}
            style={{
              fontFamily: 'var(--font-mono)',
              fontWeight: 700,
              fontSize: P(46),
              color: '#fff',
              lineHeight: 1,
              letterSpacing: '-0.02em',
              fontFeatureSettings: '"tnum"',
            }}
          >
            {displayTemp}°
          </span>
          <div className="flex items-center gap-1" style={{ marginTop: compactForScale ? 5 : 8 }}>
            <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.7)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 21s7-6.5 7-12a7 7 0 0 0-14 0c0 5.5 7 12 7 12z" />
              <circle cx="12" cy="9" r="2.5" />
            </svg>
            <span
              className="truncate"
              style={{ fontFamily: 'var(--font-sans)', fontSize: S(13), color: 'rgba(255,255,255,0.75)', fontWeight: 500 }}
            >
              {widget.city || widget.label}
            </span>
          </div>
        </div>
        {!isLoading && <div style={{ flexShrink: 0 }}>{visual.icon(widget.is_day ?? true)}</div>}
      </div>

      {/* Frase comparativa */}
      {!isLoading && (
        <span
          className="mt-auto"
          style={{
            fontFamily: 'var(--font-sans)',
            fontSize: S(12),
            color: 'rgba(255,255,255,0.65)',
            lineHeight: 1.35,
            paddingTop: compactForScale ? 8 : 14,
            maxWidth: compactForScale ? '100%' : '75%',
          }}
        >
          {TREND_TEXT[widget.temp_trend ?? 'same']}
        </span>
      )}

      {/* Previsão de 3 dias */}
      {widget.forecast && widget.forecast.length > 0 && (
        <div className="flex gap-1.5" style={{ marginTop: compactForScale ? 6 : 10, minWidth: 0 }}>
          {widget.forecast.map((day) => (
            <div
              key={day.label}
              className="flex-1 flex flex-col items-center gap-0.5 rounded-[10px]"
              style={{
                background: 'rgba(255,255,255,0.1)',
                padding: compactForScale ? '4px 2px' : '6px 2px',
                minWidth: 0,
              }}
            >
              <span style={{ fontFamily: 'var(--font-mono)', fontSize: S(8), color: 'rgba(255,255,255,0.55)', letterSpacing: '0.04em' }}>
                {day.label}
              </span>
              <span style={{ fontFamily: 'var(--font-mono)', fontSize: S(12), fontWeight: 600, color: '#fff', fontFeatureSettings: '"tnum"' }}>
                {day.temp}°
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
