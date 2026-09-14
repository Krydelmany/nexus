export function runCoreMutation<T>(connected: boolean, mutation: () => T): T | undefined {
  if (!connected) return undefined
  return mutation()
}
