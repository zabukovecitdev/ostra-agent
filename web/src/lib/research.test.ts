import { describe, expect, it } from 'vitest'

import { parseAnswer, parseStage, readEventData } from './research'

function message(data: string): MessageEvent<string> {
  return { data } as MessageEvent<string>
}

describe('readEventData', () => {
  it('parses a JSON payload', () => {
    expect(readEventData(message('{"code":"gateway_auth"}'))).toEqual({ code: 'gateway_auth' })
  })

  it('returns null for missing or invalid JSON instead of throwing', () => {
    expect(readEventData(message(''))).toBeNull()
    expect(readEventData(message('{'))).toBeNull()
    expect(readEventData({} as Event)).toBeNull()
  })
})

describe('parseStage', () => {
  it('accepts reading and writing stages from the API', () => {
    expect(parseStage({ stage: 'reading' })).toBe('reading')
    expect(parseStage({ stage: 'writing' })).toBe('writing')
    expect(parseStage({ stage: 'ranking' })).toBe('ranking')
  })

  it('rejects unknown stages', () => {
    expect(parseStage({ stage: 'thinking' })).toBeNull()
    expect(parseStage(null)).toBeNull()
  })
})

describe('parseAnswer', () => {
  it('parses a guide answer from the SSE payload shape', () => {
    expect(
      parseAnswer({
        format: 'guide',
        overview: { text: 'Intro.', sources: [1, 2] },
        steps: [
          { title: 'One', explanation: 'First.', try_this: 'Try.', sources: [1] },
          { title: 'Two', explanation: 'Second.', try_this: '', sources: [2] },
          { title: 'Three', explanation: 'Third.', sources: [1, 99] },
        ],
        next_topics: ['Next', '', 3],
      }),
    ).toEqual({
      format: 'guide',
      overview: { text: 'Intro.', sources: [1, 2] },
      steps: [
        { title: 'One', explanation: 'First.', try_this: 'Try.', sources: [1] },
        { title: 'Two', explanation: 'Second.', try_this: '', sources: [2] },
        { title: 'Three', explanation: 'Third.', try_this: '', sources: [1, 99] },
      ],
      next_topics: ['Next'],
    })
  })

  it('parses a summary with empty steps', () => {
    expect(
      parseAnswer({
        format: 'summary',
        overview: { text: 'Short summary.', sources: [2] },
        steps: [],
        next_topics: ['Tokio'],
      }),
    ).toEqual({
      format: 'summary',
      overview: { text: 'Short summary.', sources: [2] },
      steps: [],
      next_topics: ['Tokio'],
    })
  })

  it('returns null when the payload is incomplete', () => {
    expect(parseAnswer(null)).toBeNull()
    expect(parseAnswer({ format: 'guide' })).toBeNull()
    expect(parseAnswer({ format: 'other', overview: { text: 'x', sources: [] } })).toBeNull()
  })
})
