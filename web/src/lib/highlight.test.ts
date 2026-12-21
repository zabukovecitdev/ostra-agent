import { describe, expect, it } from 'vitest'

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
  it('reads offsetWidth between remove and add so the animation can restart', () => {
    const order: string[] = []
    const el = {
      classList: {
        remove: (name: string) => {
          order.push(`remove:${name}`)
        },
        add: (name: string) => {
          order.push(`add:${name}`)
        },
      },
      get offsetWidth() {
        order.push('offsetWidth')
        return 1
      },
    }

    applySourceHighlightClass(el, true)
    expect(order).toEqual(['remove:source-highlight', 'offsetWidth', 'add:source-highlight'])

    order.length = 0
    applySourceHighlightClass(el, false)
    expect(order).toEqual(['remove:source-highlight'])
  })
})
