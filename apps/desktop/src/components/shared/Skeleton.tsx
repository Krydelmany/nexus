import type { CSSProperties, ReactNode } from 'react'
import './skeleton.css'

interface SkeletonProps {
  width?: number | string
  height?: number | string
  radius?: number | string
  className?: string
  style?: CSSProperties
}

/** Um bloco de carregamento. Decorativo: quem o agrupa é o `SkeletonRegion`. */
export function Skeleton({ width, height = 14, radius, className, style }: SkeletonProps) {
  return (
    <span
      className={['nx-skeleton', className].filter(Boolean).join(' ')}
      aria-hidden="true"
      style={{ width, height, borderRadius: radius, ...style }}
    />
  )
}

/** Linhas de texto: a última é mais curta, como um parágrafo de verdade. */
export function SkeletonText({ lines = 3, className }: { lines?: number; className?: string }) {
  return (
    <span className={['nx-skeleton-text', className].filter(Boolean).join(' ')} aria-hidden="true">
      {Array.from({ length: lines }, (_, index) => (
        <Skeleton key={index} width={index === lines - 1 && lines > 1 ? '62%' : '100%'} height={12} />
      ))}
    </span>
  )
}

interface SkeletonRegionProps {
  /** O que leitores de tela ouvem enquanto os blocos aparecem. */
  label: string
  children: ReactNode
  className?: string
}

/**
 * O que está carregando, no formato do conteúdo que vem. Leitor de tela ouve só `label`;
 * os blocos são `aria-hidden`.
 */
export function SkeletonRegion({ label, children, className }: SkeletonRegionProps) {
  return (
    <div className={['nx-skeleton-region', className].filter(Boolean).join(' ')} role="status" aria-busy="true">
      <span className="nx-visually-hidden">{label}</span>
      {children}
    </div>
  )
}
