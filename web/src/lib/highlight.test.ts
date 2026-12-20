import { describe, expect, it } from 'vitest'

import { nextSourceHighlight } from './highlight'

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
