import { describe, expect, it, vi } from 'vitest'

import { applySourceHighlightClass, nextSourceHighlight } from './highlight'

describe('nextSourceHighlight', () => {
  it('starts a highlight and restarts it when the same source is activated again', () => {
    const first = nextSourceHighlight(null, 2)
    expect(first).toEqual({ index: 2, key: 1 })

    const again = nextSourceHighlight(first, 2)
    expect(again).toEqual({ index: 2, key: 2 })

    const other = nextSourceHighlight(again, 1)
    expect(other).toEqual({ index: 1, key: 3 })
  })
})

describe('applySourceHighlightClass', () => {
  it('removes and re-adds the class on the same node so the animation can restart', () => {
    const remove = vi.fn()
    const add = vi.fn()
    const el = { classList: { remove, add }, offsetWidth: 1 }

    applySourceHighlightClass(el, true)
    expect(remove).toHaveBeenCalledWith('source-highlight')
    expect(add).toHaveBeenCalledWith('source-highlight')

    remove.mockClear()
    add.mockClear()
    applySourceHighlightClass(el, false)
    expect(remove).toHaveBeenCalledWith('source-highlight')
    expect(add).not.toHaveBeenCalled()
  })
})
