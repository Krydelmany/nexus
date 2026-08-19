import { useTheme } from '../../contexts/ThemeContext'

/**
 * ConstellationLogo — a logo do Nexus como constelação viva.
 *
 * 12 dots que VIAJAM entre formas (não é crossfade): cada dot mantém identidade
 * e transiciona `transform: translate` com stagger, se rearranjando da forma
 * NEXUS (centro + hexágono + linhas) para glifos temáticos (`</>`, sol, raio,
 * lua, lâmpada, gráfico) e de volta. A maioria das formas também tem linhas
 * conectando os dots (`SHAPE_LINES`) pra reforçar a leitura do glifo — só `sun`
 * fica sem, já reconhecível pelos dots sozinhos. Mesmo padrão de fade pra
 * todas: entram com atraso, depois que os dots assentam.
 *
 * `prefers-reduced-motion` é coberto pelo seletor global de index.css
 * (transition-duration → 0.01ms): os dots pulam direto para a nova forma.
 */

export type ConstellationShape = 'nexus' | 'code' | 'sun' | 'zap' | 'moon' | 'note' | 'bulb' | 'chart'

type Dot = { x: number; y: number; r: number; o?: number } // o = opacity (default 1)

// Vértices do hexágono (raio 16, centro 24,24) — usados pelos dots e pelas linhas.
const HEX: Array<[number, number]> = [
  [40, 24], [32, 37.9], [16, 37.9], [8, 24], [16, 10.1], [32, 10.1],
]

// Cada forma tem exatamente 12 dots; o índice é a identidade do dot através das
// transformações (dot 0 é sempre o "protagonista": centro do nexus → topo da
// slash no code → núcleo do sol → chifre do raio → chifre da lua → cabeça 1 da nota).
const SHAPES: Record<ConstellationShape, Dot[]> = {
  nexus: [
    { x: 24, y: 24, r: 4.2 },
    { x: HEX[0][0], y: HEX[0][1], r: 2.6 },
    { x: HEX[1][0], y: HEX[1][1], r: 1.9 },
    { x: HEX[2][0], y: HEX[2][1], r: 2.6 },
    { x: HEX[3][0], y: HEX[3][1], r: 1.9 },
    { x: HEX[4][0], y: HEX[4][1], r: 2.6 },
    { x: HEX[5][0], y: HEX[5][1], r: 1.9 },
    // Estacionados no centro, invisíveis — emergem do núcleo ao formar um glifo.
    { x: 24, y: 24, r: 0.8, o: 0 },
    { x: 24, y: 24, r: 0.8, o: 0 },
    { x: 24, y: 24, r: 0.8, o: 0 },
    { x: 24, y: 24, r: 0.8, o: 0 },
    { x: 24, y: 24, r: 0.8, o: 0 },
  ],
  // Chevrons bem afastados e slash com endpoints distantes — o glifo respira.
  code: [
    { x: 28.5, y: 12, r: 2.6 },   // slash (topo)
    { x: 43, y: 24, r: 2.5 },     // > ponta
    { x: 38.5, y: 30, r: 1.8 },
    { x: 14, y: 36, r: 2.3 },     // < base
    { x: 5, y: 24, r: 2.5 },      // < ponta
    { x: 14, y: 12, r: 2.3 },     // < topo
    { x: 38.5, y: 18, r: 1.8 },
    { x: 9.5, y: 18, r: 1.8 },
    { x: 9.5, y: 30, r: 1.8 },
    { x: 34, y: 12, r: 2.3 },     // > topo
    { x: 34, y: 36, r: 2.3 },     // > base
    { x: 19.5, y: 36, r: 2.6 },   // slash (base)
  ],
  sun: [
    { x: 24, y: 24, r: 4.6 },     // núcleo
    { x: 38, y: 24, r: 2 },
    { x: 33.9, y: 33.9, r: 2 },
    { x: 24, y: 38, r: 2 },
    { x: 14.1, y: 33.9, r: 2 },
    { x: 10, y: 24, r: 2 },
    { x: 14.1, y: 14.1, r: 2 },
    { x: 24, y: 10, r: 2 },
    { x: 33.9, y: 14.1, r: 2 },
    // Anel interno sugerindo o disco
    { x: 31, y: 24, r: 1.3 },
    { x: 20.5, y: 30.1, r: 1.3 },
    { x: 20.5, y: 17.9, r: 1.3 },
  ],
  // Polígono do raio (proporção do ícone zap padrão, escalado 2× no viewBox 48).
  // Dots 0-5 = vértices (a linha do SHAPE_LINES conecta na mesma ordem); dots 6-11
  // = meio de cada aresta, reforçando a linha sem virar decoração solta.
  zap: [
    { x: 26, y: 4, r: 2.8 },      // topo do raio (protagonista)
    { x: 6, y: 28, r: 2.2 },
    { x: 24, y: 28, r: 1.8 },
    { x: 22, y: 44, r: 2.6 },     // ponta de baixo
    { x: 42, y: 20, r: 2.2 },
    { x: 24, y: 20, r: 1.8 },
    { x: 16, y: 16, r: 1.3 },     // meio da aresta 0-1
    { x: 15, y: 28, r: 1.3 },     // meio da aresta 1-2
    { x: 23, y: 36, r: 1.3 },     // meio da aresta 2-3
    { x: 32, y: 32, r: 1.3 },     // meio da aresta 3-4
    { x: 33, y: 20, r: 1.3 },     // meio da aresta 4-5
    { x: 25, y: 12, r: 1.3 },     // meio da aresta 5-0
  ],
  // Crescente de verdade: 9 dots igualmente espaçados (a cada 33.75°) no arco
  // externo de 270° (raio 18, centro 24,24) + 3 no arco interno de 180° que corta
  // pelo próprio centro — espaçamento uniforme é o que faz a curva ler como
  // redonda (grupos desiguais de antes pareciam retos em alguns trechos).
  moon: [
    { x: 42, y: 24, r: 2.6 },       // chifre 0° (protagonista)
    { x: 38.97, y: 34.01, r: 2 },   // externo 33.75°
    { x: 30.89, y: 40.63, r: 2 },   // externo 67.5°
    { x: 20.46, y: 41.65, r: 2 },   // externo 101.25°
    { x: 11.27, y: 36.73, r: 2 },   // externo 135°
    { x: 6.35, y: 27.54, r: 2 },    // externo 168.75° (barriga)
    { x: 7.37, y: 17.11, r: 2 },    // externo 202.5°
    { x: 13.99, y: 9.03, r: 2 },    // externo 236.25°
    { x: 24, y: 6, r: 2.2 },        // chifre 270°
    { x: 20.27, y: 15, r: 1.4 },    // arco interno (corte)
    { x: 24, y: 24, r: 1.4 },       // arco interno — passa pelo centro
    { x: 33, y: 27.73, r: 1.4 },    // arco interno
  ],
  // Duas colcheias ligadas por trave (♫) — mesmo desenho do ícone de "Mídia"
  // usado logo abaixo na tela (CATEGORY_ICONS.media/SUGGESTION_ICONS), então fica
  // consistente E muito mais reconhecível como "música" do que uma nota só com
  // bandeirola. Cada cabeça = 4 dots ao redor de um círculo de verdade
  // (SHAPE_LINES); o dot "0°" de cada cabeça é onde a haste encosta.
  note: [
    { x: 17.5, y: 37, r: 2.6 },   // cabeça 1, encosto da haste (protagonista)
    { x: 13, y: 41.5, r: 2.2 },   // cabeça 1
    { x: 8.5, y: 37, r: 2.2 },    // cabeça 1
    { x: 13, y: 32.5, r: 2.2 },   // cabeça 1
    { x: 17.5, y: 24.5, r: 1.6 }, // haste 1
    { x: 17.5, y: 12, r: 1.8 },   // topo da haste 1 / trave
    { x: 38.5, y: 7, r: 1.8 },    // trave / topo da haste 2
    { x: 38.5, y: 18.5, r: 1.6 }, // haste 2
    { x: 38.5, y: 30, r: 2.4 },   // cabeça 2, encosto da haste
    { x: 34, y: 34.5, r: 2 },     // cabeça 2
    { x: 29.5, y: 30, r: 2 },     // cabeça 2
    { x: 34, y: 25.5, r: 2 },     // cabeça 2
  ],
  // Lâmpada: contorno arredondado, filamento e base curta. Os dots acompanham a
  // silhueta para continuar legível mesmo antes das linhas terminarem o fade-in.
  bulb: [
    { x: 24, y: 5, r: 2.7 },       // topo (protagonista)
    { x: 34, y: 9, r: 2 },
    { x: 39, y: 18, r: 2.3 },
    { x: 35, y: 28, r: 2 },
    { x: 29, y: 34, r: 1.7 },
    { x: 29, y: 40, r: 2 },
    { x: 19, y: 40, r: 2 },
    { x: 19, y: 34, r: 1.7 },
    { x: 13, y: 28, r: 2 },
    { x: 9, y: 18, r: 2.3 },
    { x: 14, y: 9, r: 2 },
    { x: 24, y: 27, r: 2.2 },      // filamento
  ],
  // Gráfico crescente: seis pontos formam a série e seis desenham os eixos.
  // A subida irregular evita parecer apenas um raio ou uma seta.
  chart: [
    { x: 7, y: 34, r: 2.5 },       // início da série (protagonista)
    { x: 14, y: 29, r: 1.8 },
    { x: 21, y: 32, r: 2.1 },
    { x: 29, y: 21, r: 2.1 },
    { x: 36, y: 24, r: 1.8 },
    { x: 43, y: 10, r: 2.6 },      // pico
    { x: 7, y: 10, r: 1.5 },
    { x: 7, y: 22, r: 1.5 },
    { x: 7, y: 42, r: 2 },         // origem dos eixos
    { x: 20, y: 42, r: 1.5 },
    { x: 32, y: 42, r: 1.5 },
    { x: 43, y: 42, r: 2 },
  ],
}

// Linhas conectando dots — só existem pra formas onde uma linha reforça a leitura
// do glifo (sol já é reconhecível só pelos dots). Mesmo estilo/timing pra todas:
// fade-in com atraso (depois que os dots assentam), fade-out imediato ao trocar de
// forma. `points` vira um polyline (M...L...L...); `path` é usado quando a forma
// precisa de curva de verdade (arco/elipse) em vez de segmentos retos.
type ShapeLine = { shape: ConstellationShape } & ({ points: Array<[number, number]> } | { path: string })

const SHAPE_LINES: ShapeLine[] = [
  // nexus — os 6 raios do hexágono, do centro a cada vértice.
  ...HEX.map(([x, y]): ShapeLine => ({
    shape: 'nexus',
    points: [[24, 24], [x, y]],
  })),
  // zap — contorno fechado do raio (mesma ordem dos 6 dots-vértice em SHAPES.zap).
  {
    shape: 'zap',
    points: [[26, 4], [6, 28], [24, 28], [22, 44], [42, 20], [24, 20], [26, 4]],
  },
  // code — "<", ">" e "/", usando as coordenadas já existentes dos dots do glifo.
  { shape: 'code', points: [[14, 12], [5, 24], [14, 36]] },
  { shape: 'code', points: [[34, 12], [43, 24], [34, 36]] },
  { shape: 'code', points: [[28.5, 12], [19.5, 36]] },
  // moon — crescente de verdade: arco externo 270° (raio 18) + arco interno 180°
  // que corta pelo centro. Mesma curva que os dots de SHAPES.moon amostram.
  { shape: 'moon', path: 'M24,6 A12,12 0 0 0 42,24 A18,18 0 1 1 24,6 Z' },
  // note — duas colcheias ligadas por trave (♫): haste 1 sobe, trave cruza pra
  // haste 2, que desce até a segunda cabeça. As cabeças são círculos de verdade.
  { shape: 'note', points: [[17.5, 37], [17.5, 12], [38.5, 7], [38.5, 30]] },
  { shape: 'note', path: 'M8.5,37 A4.5,4.5 0 1 0 17.5,37 A4.5,4.5 0 1 0 8.5,37 Z' },
  { shape: 'note', path: 'M29.5,30 A4.5,4.5 0 1 0 38.5,30 A4.5,4.5 0 1 0 29.5,30 Z' },
  // bulb — bojo, pescoço/base e filamento em Y.
  { shape: 'bulb', path: 'M24,5 C15,5 9,10.5 9,18 C9,24 12.5,28 19,34 L19,40 L29,40 L29,34 C35.5,28 39,24 39,18 C39,10.5 33,5 24,5 Z' },
  { shape: 'bulb', points: [[18.5,20], [24,27], [29.5,20]] },
  { shape: 'bulb', points: [[19,36], [29,36]] },
  // chart — eixos fixos e série ascendente.
  { shape: 'chart', points: [[7,10], [7,42], [43,42]] },
  { shape: 'chart', points: [[7,34], [14,29], [21,32], [29,21], [36,24], [43,10]] },
]

const SPRING = 'cubic-bezier(0.16, 1, 0.3, 1)'

export function ConstellationLogo({
  shape,
  size = 48,
  color,
}: {
  shape: ConstellationShape
  size?: number
  color?: string
}) {
  const { T } = useTheme()
  const c = color ?? T.cyan
  const dots = SHAPES[shape]
  const isNexus = shape === 'nexus'

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="none"
      style={{ overflow: 'visible', flexShrink: 0 }}
    >
      {/* Linhas — só a(s) da forma ativa ficam visíveis; mesmo fade-in atrasado /
          fade-out imediato pra todas, reforçando o glifo sem virar decoração fixa */}
      {SHAPE_LINES.map((ln, i) => {
        const active = shape === ln.shape
        const d = 'path' in ln ? ln.path : `M ${ln.points.map(([x, y]) => `${x},${y}`).join(' L ')}`
        return (
          <path
            key={`ln-${i}`}
            d={d}
            fill="none"
            stroke={c}
            strokeWidth={1.4}
            strokeLinecap="round"
            strokeLinejoin="round"
            style={{
              opacity: active ? 0.5 : 0,
              transition: `opacity 0.5s ease ${active ? '0.65s' : '0s'}`,
            }}
          />
        )
      })}

      {dots.map((d, i) => (
        <g
          key={`d-${i}`}
          style={{
            transform: `translate(${d.x}px, ${d.y}px)`,
            opacity: d.o ?? 1,
            transition: `transform 0.95s ${SPRING} ${i * 0.055}s, opacity 0.5s ease ${i * 0.055}s`,
          }}
        >
          <circle
            r={d.r}
            fill={c}
            style={{
              transition: 'r 0.6s ease',
              // Respiração só no núcleo da forma nexus — fora dela o dot 0 vira
              // parte do glifo e pulsar sozinho lê como uma bola estranha.
              animation: i === 0 && isNexus ? 'logoCenterIdle 3s ease-in-out infinite' : undefined,
            }}
          />
        </g>
      ))}
    </svg>
  )
}
