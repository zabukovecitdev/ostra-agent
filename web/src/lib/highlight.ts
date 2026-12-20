export type SourceHighlight = { index: number; key: number }

/** Starts or restarts a source highlight for the full duration. */
export function nextSourceHighlight(prev: SourceHighlight | null, index: number): SourceHighlight {
  return { index, key: (prev?.key ?? 0) + 1 }
}
