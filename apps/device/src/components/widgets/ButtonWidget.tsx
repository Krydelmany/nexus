import type { ActionPayload, ButtonWidget as ButtonWidgetData } from 'shared-types'

/**
 * ButtonWidget — Physical, tactile personality.
 * Feels like a real flush-mounted control surface button.
 * Icon sits inside a subtle glowing halo; press-down inverts the lighting.
 */
export function ButtonWidget({ widget, onAction }: { widget: ButtonWidgetData, onAction: (a: ActionPayload) => void }) {
  return (
    <button
      onClick={() => onAction(widget.action)}
      className="widget-card w-full h-full flex flex-col items-center justify-center gap-3 cursor-pointer"
      style={{
        // Multi-layer matte surface: slight inner light at the top for 3D depth
        background: `
          linear-gradient(180deg,
            rgba(255,255,255,0.04) 0%,
            var(--surface-1) 20%,
            rgba(17,17,19,0.95) 100%
          )
        `,
        border: '1px solid rgba(255,255,255,0.06)',
        boxShadow: `
          inset 0 1px 0 rgba(255,255,255,0.06),
          inset 0 -1px 0 rgba(0,0,0,0.3),
          0 2px 12px rgba(0,0,0,0.25)
        `,
        minHeight: 92,
        padding: '16px 12px',
        WebkitTapHighlightColor: 'transparent',
        userSelect: 'none',
      }}
    >
      {/* Icon halo */}
      {widget.icon && (
        <div
          className="flex items-center justify-center"
          style={{
            width: 48,
            height: 48,
            borderRadius: 14,
            background: 'rgba(255,255,255,0.035)',
            border: '1px solid rgba(255,255,255,0.05)',
            fontSize: 24,
            lineHeight: 1,
          }}
        >
          {widget.icon}
        </div>
      )}

      <span
        style={{
          color: 'var(--text-secondary)',
          fontFamily: 'var(--font-sans)',
          fontSize: 12,
          fontWeight: 500,
          letterSpacing: '0.04em',
          textAlign: 'center',
          lineHeight: 1.3,
        }}
      >
        {widget.label}
      </span>
    </button>
  )
}
