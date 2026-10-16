import './confirm-button.css'

interface TrashIconProps {
  size?: number
}

/**
 * Lixeira com tampa articulada. A tampa levanta quando o botão que hospeda o ícone
 * (`.nx-trash-host`) recebe hover ou está armado — a animação vive em confirm-button.css.
 */
export function TrashIcon({ size = 16 }: TrashIconProps) {
  return (
    <svg
      className="nx-trash"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path className="nx-trash__lid" d="M3 6h18M8 6V4h8v2" />
      <path d="M19 6l-1 14H6L5 6" />
    </svg>
  )
}
