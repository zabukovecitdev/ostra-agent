import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import { SafeMarkdown } from './SafeMarkdown'

describe('SafeMarkdown', () => {
  it('renders Markdown without executable HTML or javascript links', () => {
    const html = renderToStaticMarkup(
      createElement(SafeMarkdown, {
        markdown: [
          '# Heading',
          '',
          'See [safe](https://example.com) and [bad](javascript:alert(1)).',
          '',
          '<script>alert(1)</script>',
          '',
          '```',
          'const x = 1',
          '```',
        ].join('\n'),
      }),
    )
    expect(html).toContain('<h3')
    expect(html).toContain('href="https://example.com"')
    expect(html).not.toContain('javascript:')
    expect(html).not.toContain('<script>')
    expect(html).toContain('&lt;script&gt;')
    expect(html).toContain('alert(1)')
    expect(html).toContain('<pre')
    expect(html).toContain('const x = 1')
  })

  it('preserves code generics like Vec<String> and Promise<void>', () => {
    const html = renderToStaticMarkup(
      createElement(SafeMarkdown, {
        markdown: 'Use `Vec<String>` or Promise<void> in docs.',
      }),
    )
    expect(html).toContain('Vec&lt;String&gt;')
    expect(html).toContain('Promise&lt;void&gt;')
    expect(html).not.toContain('<String>')
    expect(html).not.toContain('<void>')
  })

  it('maps Markdown heading levels to h3–h6 under the app chrome', () => {
    const html = renderToStaticMarkup(
      createElement(SafeMarkdown, {
        markdown: ['# One', '', '## Two', '', '### Three', '', '#### Four', '', '##### Five', '', '###### Six'].join(
          '\n',
        ),
      }),
    )
    expect(html).toContain('<h3')
    expect(html).toContain('<h4')
    expect(html).toContain('<h5')
    expect(html).toContain('<h6')
    expect(html).not.toContain('<h1')
    expect(html).not.toContain('<h2')
  })

  it('does not turn relative or protocol-relative Markdown links into anchors', () => {
    const html = renderToStaticMarkup(
      createElement(SafeMarkdown, {
        markdown: [
          '[docs](/docs/async)',
          '',
          '[page](page.html)',
          '',
          '[hash](#top)',
          '',
          '[proto](//example.com/a)',
        ].join('\n'),
      }),
    )
    expect(html).not.toContain('href="/docs/async"')
    expect(html).not.toContain('href="page.html"')
    expect(html).not.toContain('href="#top"')
    expect(html).not.toContain('href="//example.com/a"')
    expect(html).toContain('docs')
    expect(html).toContain('page')
    expect(html).toContain('hash')
    expect(html).toContain('proto')
  })

  it('renders inline styles, lists and quotes', () => {
    const html = renderToStaticMarkup(
      createElement(SafeMarkdown, { markdown: '**bold** *italic* `code`\n\n- one\n\n1. two\n\n> quote' }),
    )
    expect(html).toContain('<strong>bold</strong>')
    expect(html).toContain('<em>italic</em>')
    expect(html).toContain('<code>code</code>')
    expect(html).toContain('<ul>')
    expect(html).toContain('<ol>')
    expect(html).toContain('<blockquote>')
  })
})
