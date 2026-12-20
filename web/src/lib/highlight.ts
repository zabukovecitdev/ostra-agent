export type SourceHighlight = { index: number; key: number }

/** Starts or restarts a source highlight for the full duration. */
export function nextSourceHighlight(prev: SourceHighlight | null, index: number): SourceHighlight {
  return { index, key: (prev?.key ?? 0) + 1 }
}

type HighlightTarget = {
  classList: { remove: (name: string) => void; add: (name: string) => void }
  offsetWidth: number
}

/**
 * Restarts the highlight CSS class on the same node.
 * Callers keep the DOM node mounted so focus on a child link is not lost.
 */
export function applySourceHighlightClass(el: HighlightTarget, active: boolean): void {
  el.classList.remove('source-highlight')
  if (!active) return
  void el.offsetWidth
  el.classList.add('source-highlight')
}
