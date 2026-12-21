import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import { SafeMarkdown, isSafeHref, parseInlineMarkdown, parseMarkdownBlocks } from './markdown'

describe('isSafeHref', () => {
  it('allows absolute http and https only', () => {
    expect(isSafeHref('https://example.com')).toBe(true)
    expect(isSafeHref('http://example.com/path')).toBe(true)
    expect(isSafeHref('javascript:alert(1)')).toBe(false)
    expect(isSafeHref('data:text/html,hi')).toBe(false)
  })

  it('rejects relative and protocol-relative URLs', () => {
    expect(isSafeHref('/docs/async')).toBe(false)
    expect(isSafeHref('page.html')).toBe(false)
    expect(isSafeHref('#top')).toBe(false)
    expect(isSafeHref('//example.com/a')).toBe(false)
  })
})

describe('parseInlineMarkdown', () => {
  it('parses code, bold, italic, and links', () => {
    expect(parseInlineMarkdown('a `code` **bold** *italic* [x](https://a.test)')).toEqual([
      'a ',
      { type: 'code', text: 'code' },
      ' ',
      { type: 'bold', text: 'bold' },
      ' ',
      { type: 'italic', text: 'italic' },
      ' ',
      { type: 'link', text: 'x', href: 'https://a.test' },
    ])
  })
})

describe('parseMarkdownBlocks', () => {
  it('parses headings, lists, quotes, and fenced code', () => {
    const blocks = parseMarkdownBlocks(
      ['# Title', '', 'Hello **world**', '', '- one', '- two', '', '1. a', '', '> quote', '', '```', 'code', '```'].join(
        '\n',
      ),
    )
    expect(blocks[0]).toEqual({ type: 'heading', level: 1, text: 'Title' })
    expect(blocks).toContainEqual({ type: 'paragraph', text: 'Hello **world**' })
    expect(blocks).toContainEqual({ type: 'ul', items: ['one', 'two'] })
    expect(blocks).toContainEqual({ type: 'ol', items: ['a'] })
    expect(blocks).toContainEqual({ type: 'blockquote', text: 'quote' })
    expect(blocks).toContainEqual({ type: 'code', text: 'code' })
  })
})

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
})
