import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@/lib/research', async () => {
  const actual = await vi.importActual<typeof import('./lib/research')>('./lib/research')
  return {
    ...actual,
    useResearch: () => ({
      state: {
        phase: 'done',
        topic: 'rust async',
        steps: [],
        resources: [
          {
            url: 'https://example.com/docs',
            title: 'Docs',
            kind: 'documentation',
            reason: 'Official docs',
          },
        ],
        answer: {
          format: 'guide',
          overview: { text: 'Start here.', sources: [1] },
          steps: [{ title: 'Learn basics', explanation: 'Read the intro.', try_this: '', sources: [1] }],
          next_topics: ['Tokio'],
        },
      },
      start: vi.fn(),
      reset: vi.fn(),
    }),
  }
})

import App from './App'

describe('App heading structure', () => {
  it('renders a page h1 and a Sources h2 after it', () => {
    const html = renderToStaticMarkup(createElement(App))
    const h1 = html.indexOf('<h1')
    const h2 = html.indexOf('<h2')
    expect(h1).toBeGreaterThanOrEqual(0)
    expect(h2).toBeGreaterThan(h1)
    expect(html).toMatch(/<h1[^>]*>Research<\/h1>/)
    expect(html).toMatch(/<h2[^>]*>Sources<\/h2>/)
    // Guide step titles stay plain text, not headings.
    expect(html).not.toMatch(/<h3/)
    expect(html).toContain('Learn basics')
  })
})
