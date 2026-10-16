import { Skeleton, SkeletonRegion } from './Skeleton'
import './dialog.css'
import './page.css'

/**
 * O que aparece enquanto o código de uma tela (ou de um diálogo) ainda está chegando:
 * a forma da tela, não um "Carregando…". Usados como `fallback` dos `Suspense` do App.
 */
export function PageSkeleton({ label = 'Carregando a tela' }: { label?: string }) {
  return (
    <div className="nx-page" aria-busy="true">
      <div className="nx-page__inner">
        <SkeletonRegion label={label}>
          <Skeleton width={220} height={28} radius={8} />
          <Skeleton width="min(420px, 70%)" height={13} style={{ marginTop: 14 }} />
          <div className="nx-card" style={{ marginTop: 36 }}>
            {[0, 1, 2].map(index => (
              <div key={index} className="nx-row">
                <div className="nx-row__text">
                  <Skeleton width={`${34 + index * 12}%`} height={13} />
                  <Skeleton width="58%" height={11} />
                </div>
                <Skeleton width={72} height={28} radius={14} />
              </div>
            ))}
          </div>
        </SkeletonRegion>
      </div>
    </div>
  )
}

export function DialogSkeleton({ label = 'Abrindo' }: { label?: string }) {
  return (
    <div className="nx-dialog-backdrop" data-placement="center">
      <div className="nx-dialog" style={{ padding: 24, gap: 18 }}>
        <SkeletonRegion label={label}>
          <Skeleton width={140} height={20} radius={8} />
          <div style={{ display: 'flex', gap: 8 }}>
            <Skeleton width={96} height={34} radius={17} />
            <Skeleton width={84} height={34} radius={17} />
            <Skeleton width={90} height={34} radius={17} />
          </div>
          <Skeleton width="100%" height={42} radius={12} />
          <Skeleton width="100%" height={38} radius={12} />
        </SkeletonRegion>
      </div>
    </div>
  )
}
