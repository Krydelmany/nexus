import type { CSSProperties } from 'react'
import type { Theme } from '../../themes'

/**
 * Tokens do Widget Studio.
 *
 *_NAMES são semânticos de propósito_ (fundo, superfície, borda, texto), não
 * numéricos: é o que permite trocar o tema (mono/ios, claro/escuro) sem tocar em
 * nenhuma regra. A ordem segue a escala de 12 passos usada no Radix Colors:
 * fundo → estado do componente → borda/foco → texto.
 */
export function studioThemeVariables(T: Theme): CSSProperties {
  return {
    /* 1–2 · superfícies de fundo */
    '--studio-bg': T.bg,
    '--studio-stage': T.bg,
    '--studio-stage-line': T.spec,

    /* 3–5 · superfícies de componente (normal, elevada, hover) */
    '--studio-surface': T.s1,
    '--studio-surface-raised': T.s2,
    '--studio-surface-hover': T.s3,

    /* 6–8 · bordas e foco */
    '--studio-border': T.border,
    '--studio-border-strong': T.borderV,
    '--studio-focus-ring': T.violet,

    /* 11–12 · texto */
    '--studio-text': T.t1,
    '--studio-muted': T.t2,
    '--studio-text-faint': T.t4,

    /* Acento e estados */
    '--studio-action': T.violet,
    '--studio-action-text': T.violet2,
    '--studio-action-surface': T.violetG,
    '--studio-accent-soft': T.violetG,
    '--studio-success': T.green,
    '--studio-warning': T.amber,
    '--studio-danger': T.rose,
    '--studio-neutral-surface': T.s2,
    '--studio-neutral-hover': T.s3,

    /* Raios, profundidade e tipografia */
    '--studio-radius-sm': '8px',
    '--studio-radius-md': '12px',
    '--studio-radius-lg': '16px',
    '--studio-shadow': T.shadow,
    '--studio-display': "'Outfit', 'Inter', sans-serif",
    '--studio-body': "'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    '--studio-mono': T.mono,
  } as CSSProperties
}
