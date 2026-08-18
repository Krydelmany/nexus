export function closeMenuOnFocusLeave(
  container: { contains(target: Node | null): boolean },
  relatedTarget: EventTarget | null,
  onLeave: () => void,
) {
  if (!container.contains(relatedTarget as Node | null)) {
    onLeave()
  }
}
