import type { CSSProperties } from 'react'
import type { Theme } from '../../themes'

export function studioThemeVariables(T: Theme): CSSProperties {
  return {
    '--studio-bg': T.bg,
    '--studio-device-canvas': T.bg,
    '--studio-surface': T.s1,
    '--studio-surface-raised': T.s2,
    '--studio-surface-soft': T.s3,
    '--studio-border': T.border,
    '--studio-border-strong': T.borderV,
    '--studio-text': T.t1,
    '--studio-muted': T.t2,
    '--studio-subdued': T.t3,
    '--studio-action': T.violet,
    '--studio-action-text': T.violet2,
    '--studio-action-surface': T.violetG,
    '--studio-action-contrast': T.violetT,
    '--studio-neutral-surface': T.s2,
    '--studio-neutral-hover': T.s3,
    '--studio-success': T.green,
    '--studio-warning': T.amber,
    '--studio-danger': T.rose,
    '--studio-display': "'Outfit', 'Inter', sans-serif",
    '--studio-body': "'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    '--studio-mono': T.mono,
    '--studio-shadow': T.shadow,
  } as CSSProperties
}
