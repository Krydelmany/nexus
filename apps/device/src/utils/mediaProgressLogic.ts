/**
 * Lógica pura de interpolação da barra de progresso do media player.
 * Extraída do MediaProgressSlider para permitir testes unitários.
 */

export interface ProgressAnchor {
  pos: number      // posição âncora recebida do servidor (anchorPosRef)
  time: number     // timestamp em ms de quando a âncora foi definida (anchorTimeRef)
  playing: boolean // estado de reprodução (playingRef)
  duration: number // duração total da faixa (durationRef)
}

/** Calcula a posição interpolada atual — equivale ao tick do rAF */
export function computeInterpolatedPos(anchor: ProgressAnchor, now: number): number {
  if (!anchor.playing) return anchor.pos
  const elapsed = (now - anchor.time) / 1000
  let pos = anchor.pos + elapsed
  if (anchor.duration > 0) pos = Math.min(pos, anchor.duration)
  return pos
}

/**
 * Atualiza a âncora quando o servidor envia uma nova position_s.
 * Equivale ao useEffect([widget.position_s]).
 */
export function applyServerPositionUpdate(
  anchor: ProgressAnchor,
  newPos: number,
  now: number,
): ProgressAnchor {
  return { ...anchor, pos: newPos, time: now }
}

/**
 * Atualiza a âncora quando o estado playing muda.
 * Equivale ao useEffect([widget.playing]).
 *
 * Ao pausar: congela a posição atual.
 * Ao retomar: reseta anchorTime para evitar salto causado pelo tempo de pausa.
 */
export function applyPlayingChange(
  anchor: ProgressAnchor,
  newPlaying: boolean,
  currentPos: number,
  now: number,
): ProgressAnchor {
  if (!newPlaying) {
    // Pausa — congela na posição recebida
    return { ...anchor, playing: false, pos: currentPos }
  }
  // Retomada — reseta o timestamp para não incluir o tempo de pausa no elapsed
  return { ...anchor, playing: newPlaying, time: now }
}
