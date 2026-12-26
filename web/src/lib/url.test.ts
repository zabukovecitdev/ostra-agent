import { describe, expect, it } from 'vitest'

import { hostname, isSafeHref } from './url'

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

describe('hostname', () => {
  it('removes www and keeps text that is not a URL', () => {
    expect(hostname('https://www.example.com/a')).toBe('example.com')
    expect(hostname('not a url')).toBe('not a url')
  })
})
