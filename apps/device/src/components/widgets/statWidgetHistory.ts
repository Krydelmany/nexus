export const STAT_HISTORY_LENGTH = 20

export function appendStatSample(history: number[], value: string): number[] {
  const num = parseFloat(value)
  return Number.isNaN(num) ? history : [...history, num].slice(-STAT_HISTORY_LENGTH)
}
