import { describe, expect, it } from 'vitest'

import {
  applyReadStatus,
  applyResearchEvent,
  clearInFlightReading,
  markNextReading,
  numberList,
  parseAnswer,
  parseStage,
  readEventData,
  stringList,
  trackResources,
  type Answer,
  type ResearchState,
  type Resource,
} from './research'

function message(data: string): MessageEvent<string> {
  return { data } as MessageEvent<string>
}

const topic = 'rust async'

const link: Resource = {
  url: 'https://example.com/a',
  title: 'A',
  kind: 'article',
  reason: 'good',
}

const videoLink: Resource = {
  url: 'https://example.com/video',
  title: 'Video',
  kind: 'video',
  reason: 'talk',
}

const trackedLink = trackResources([link])[0]!

const summary: Answer = {
  format: 'summary',
  overview: { text: 'Tokio is an async runtime.', sources: [1] },
  steps: [],
  next_topics: ['Futures'],
}

function running(partial: Partial<Extract<ResearchState, { phase: 'running' }>> = {}): Extract<
  ResearchState,
  { phase: 'running' }
> {
  return {
    phase: 'running',
    topic,
    stage: 'exploring',
    done: 0,
    total: 0,
    steps: [],
    ...partial,
  }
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

describe('numberList', () => {
  it('keeps positive integers in order and drops duplicates', () => {
    expect(numberList([1, 2, 2, 1, 3, 0, -1, 1.5, 'x'])).toEqual([1, 2, 3])
  })
})

describe('stringList', () => {
  it('keeps non-empty strings in order and drops duplicates', () => {
    expect(stringList(['Tokio', 'Tokio', ' Futures ', '', 3])).toEqual(['Tokio', 'Futures'])
  })
})

describe('parseAnswer', () => {
  it('parses a guide answer from the SSE payload shape', () => {
    expect(
      parseAnswer({
        format: 'guide',
        overview: { text: 'Intro.', sources: [1, 2, 2], code: 'x' },
        steps: [
          {
            title: 'One',
            explanation: 'First.',
            try_this: 'Try.',
            sources: [1],
            code: [{ language: 'bash', text: 'npm ci' }, { text: 'npm test' }, { text: '' }, null],
          },
          { title: 'Two', explanation: 'Second.', try_this: '', sources: [2] },
          { title: 'Three', explanation: 'Third.', sources: [1, 99] },
        ],
        next_topics: ['Next', 'Next', '', 3],
      }),
    ).toEqual({
      format: 'guide',
      overview: { text: 'Intro.', sources: [1, 2], code: [] },
      steps: [
        {
          title: 'One',
          explanation: 'First.',
          try_this: 'Try.',
          sources: [1],
          code: [
            { language: 'bash', text: 'npm ci' },
            { language: '', text: 'npm test' },
          ],
        },
        { title: 'Two', explanation: 'Second.', try_this: '', sources: [2], code: [] },
        { title: 'Three', explanation: 'Third.', try_this: '', sources: [1, 99], code: [] },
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
      overview: { text: 'Short summary.', sources: [2], code: [] },
      steps: [],
      next_topics: ['Tokio'],
    })
  })

  it('returns null when the payload is incomplete', () => {
    expect(parseAnswer(null)).toBeNull()
    expect(parseAnswer({ format: 'guide' })).toBeNull()
    expect(parseAnswer({ format: 'other', overview: { text: 'x', sources: [] } })).toBeNull()
    expect(parseAnswer({ format: 'summary', overview: { text: '   ', sources: [1] } })).toBeNull()
    expect(parseAnswer({ format: 'guide', overview: { text: '', sources: [1] } })).toBeNull()
  })
})

describe('trackResources and fetch status', () => {
  it('marks videos as skipped and other links as not fetched', () => {
    expect(trackResources([link, videoLink])).toEqual([
      { ...link, fetchStatus: 'not_fetched', error: '', markdown: '' },
      { ...videoLink, fetchStatus: 'skipped_video', error: '', markdown: '' },
    ])
  })

  it('marks the next unread source as reading, then applies read/failed by index', () => {
    let resources = trackResources([link, { ...link, url: 'https://example.com/b', title: 'B' }])
    resources = markNextReading(resources)
    expect(resources[0]?.fetchStatus).toBe('reading')
    expect(resources[1]?.fetchStatus).toBe('not_fetched')

    resources = applyReadStatus(
      resources,
      {
        type: 'read',
        url: link.url,
        ok: true,
        done: 1,
        total: 2,
        index: 1,
        markdown: '# Hello\n\nBody',
      },
      true,
    )
    expect(resources[0]).toMatchObject({
      fetchStatus: 'read',
      error: '',
      markdown: '# Hello\n\nBody',
    })
    expect(resources[1]?.fetchStatus).toBe('reading')

    resources = applyReadStatus(
      resources,
      {
        type: 'read',
        url: 'https://example.com/b',
        ok: false,
        done: 2,
        total: 2,
        index: 2,
        error: 'timeout',
        markdown: '',
      },
      true,
    )
    expect(resources[1]).toMatchObject({ fetchStatus: 'failed', error: 'timeout', markdown: '' })
  })

  it('does not mark another source reading when done reaches total', () => {
    let resources = trackResources([
      link,
      { ...link, url: 'https://example.com/b', title: 'B' },
      { ...link, url: 'https://example.com/c', title: 'C' },
    ])
    resources = markNextReading(resources)
    resources = applyReadStatus(
      resources,
      { type: 'read', url: link.url, ok: true, done: 3, total: 3, index: 1 },
      true,
    )
    expect(resources.map((r) => r.fetchStatus)).toEqual(['read', 'not_fetched', 'not_fetched'])
  })

  it('does not stack a second reading badge when one is already in flight', () => {
    const a = { ...trackedLink, fetchStatus: 'reading' as const }
    const b = {
      ...trackedLink,
      url: 'https://example.com/b',
      title: 'B',
      fetchStatus: 'not_fetched' as const,
    }
    const c = {
      ...trackedLink,
      url: 'https://example.com/c',
      title: 'C',
      fetchStatus: 'not_fetched' as const,
    }
    expect(markNextReading([a, b, c]).map((r) => r.fetchStatus)).toEqual([
      'reading',
      'not_fetched',
      'not_fetched',
    ])

    // Out-of-order read for C while A is still reading must not promote B.
    const after = applyReadStatus(
      [a, b, c],
      { type: 'read', url: c.url, ok: true, done: 1, total: 3, index: 3 },
      true,
    )
    expect(after.map((r) => r.fetchStatus)).toEqual(['reading', 'not_fetched', 'read'])
  })

  it('falls back to URL matching when index is missing or invalid', () => {
    let resources = trackResources([link])
    resources = applyReadStatus(
      resources,
      {
        type: 'read',
        url: link.url,
        ok: false,
        done: 1,
        total: 1,
        index: 99,
        error: 'boom',
        markdown: 'should ignore',
      },
      false,
    )
    expect(resources[0]).toMatchObject({ fetchStatus: 'failed', error: 'boom', markdown: '' })
  })

  it('clears an in-flight reading badge back to not_fetched', () => {
    const resources = clearInFlightReading([
      { ...trackedLink, fetchStatus: 'reading' },
      { ...trackedLink, url: 'https://example.com/b', fetchStatus: 'read', error: '' },
    ])
    expect(resources[0]?.fetchStatus).toBe('not_fetched')
    expect(resources[1]?.fetchStatus).toBe('read')
  })
})

describe('applyResearchEvent', () => {
  it('keeps the run open when links arrive, then attaches a late answer and finishes on done', () => {
    let state: ResearchState = running({ stage: 'ranking' })
    state = applyResearchEvent(state, topic, { type: 'result', resources: [link] })
    expect(state).toMatchObject({
      phase: 'running',
      resources: [trackedLink],
      stage: 'ranking',
    })
    expect(state.phase === 'running' && state.steps.at(-1)?.id).toBe('rank')

    state = applyResearchEvent(state, topic, { type: 'status', stage: 'reading' })
    expect(state).toMatchObject({
      phase: 'running',
      resources: [{ ...trackedLink, fetchStatus: 'reading' }],
    })
    state = applyResearchEvent(state, topic, {
      type: 'read',
      url: link.url,
      ok: true,
      done: 1,
      total: 1,
      index: 1,
    })
    state = applyResearchEvent(state, topic, { type: 'status', stage: 'writing' })
    state = applyResearchEvent(state, topic, { type: 'answer', answer: summary })
    expect(state).toMatchObject({
      phase: 'running',
      answer: summary,
      resources: [{ ...trackedLink, fetchStatus: 'read' }],
    })

    state = applyResearchEvent(state, topic, { type: 'done' })
    expect(state).toEqual({
      phase: 'done',
      topic,
      steps: expect.any(Array),
      resources: [{ ...trackedLink, fetchStatus: 'read' }],
      answer: summary,
    })
  })

  it('keeps the plan total when searching starts, then clears it when reading starts', () => {
    let state: ResearchState = running({ stage: 'planning' })
    state = applyResearchEvent(state, topic, {
      type: 'plan',
      queries: ['a', 'b', 'c', 'd', 'e', 'f', 'g'],
    })
    expect(state).toMatchObject({ phase: 'running', total: 7 })

    state = applyResearchEvent(state, topic, { type: 'status', stage: 'searching' })
    expect(state).toMatchObject({ phase: 'running', stage: 'searching', done: 0, total: 7 })

    state = applyResearchEvent(state, topic, {
      type: 'search',
      query: 'a',
      hits: 3,
      done: 7,
      total: 7,
    })
    state = applyResearchEvent(state, topic, { type: 'status', stage: 'ranking' })
    expect(state).toMatchObject({ phase: 'running', stage: 'ranking', done: 0, total: 0 })

    state = applyResearchEvent(state, topic, { type: 'result', resources: [link] })
    state = applyResearchEvent(state, topic, { type: 'status', stage: 'reading' })
    expect(state).toMatchObject({ phase: 'running', stage: 'reading', done: 0, total: 0 })

    state = applyResearchEvent(state, topic, {
      type: 'read',
      url: link.url,
      ok: true,
      done: 1,
      total: 3,
    })
    expect(state).toMatchObject({ phase: 'running', stage: 'reading', done: 1, total: 3 })
  })

  it('trims and dedupes related topics from the topics event', () => {
    const state = applyResearchEvent(running(), topic, {
      type: 'topics',
      related: [' Tokio ', 'Tokio', '', 'Pin', 'Pin'],
    })
    expect(state).toMatchObject({
      phase: 'running',
      steps: [{ id: 'topics', tags: ['Tokio', 'Pin'] }],
    })
    expect(state.phase === 'running' && state.steps[0]?.label).toContain('2')
  })

  it('finishes with links only when there is no answer', () => {
    let state: ResearchState = running({ stage: 'ranking' })
    state = applyResearchEvent(state, topic, { type: 'result', resources: [link] })
    state = applyResearchEvent(state, topic, { type: 'done' })
    expect(state).toEqual({
      phase: 'done',
      topic,
      steps: expect.any(Array),
      resources: [trackedLink],
    })
    expect('answer' in state && state.answer).toBeFalsy()
  })

  it('finishes with links only when writing starts but no answer arrives', () => {
    let state: ResearchState = running({ stage: 'ranking' })
    state = applyResearchEvent(state, topic, { type: 'result', resources: [link] })
    state = applyResearchEvent(state, topic, { type: 'status', stage: 'reading' })
    state = applyResearchEvent(state, topic, { type: 'status', stage: 'writing' })
    expect(state).toMatchObject({
      phase: 'running',
      stage: 'writing',
      resources: [trackedLink],
    })
    expect('answer' in state && state.answer).toBeFalsy()

    state = applyResearchEvent(state, topic, { type: 'done' })
    expect(state).toEqual({
      phase: 'done',
      topic,
      steps: expect.any(Array),
      resources: [trackedLink],
    })
    expect('answer' in state && state.answer).toBeFalsy()
  })

  it('keeps links and shows an error notice when the API fails after result', () => {
    let state: ResearchState = running({
      stage: 'reading',
      resources: [{ ...trackedLink, fetchStatus: 'reading' }],
    })
    state = applyResearchEvent(state, topic, { type: 'error', code: 'gateway_unreachable' })
    expect(state).toEqual({
      phase: 'error',
      topic,
      steps: [],
      code: 'gateway_unreachable',
      resources: [trackedLink],
    })
  })

  it('keeps a late answer with the links when the API fails after both', () => {
    let state: ResearchState = running({
      stage: 'writing',
      resources: [trackedLink],
      answer: summary,
    })
    state = applyResearchEvent(state, topic, { type: 'error', code: 'langfuse_error' })
    expect(state).toMatchObject({
      phase: 'error',
      code: 'langfuse_error',
      resources: [trackedLink],
      answer: summary,
    })
  })

  it('shows only the error when failure happens before any links', () => {
    const state = applyResearchEvent(running(), topic, { type: 'error', code: 'gateway_auth' })
    expect(state).toEqual({
      phase: 'error',
      topic,
      steps: [],
      code: 'gateway_auth',
    })
  })

  it('keeps links on disconnect after result, and errors when no links arrived', () => {
    const withLinks = applyResearchEvent(
      running({ resources: [trackedLink], answer: summary }),
      topic,
      { type: 'disconnect' },
    )
    expect(withLinks).toMatchObject({ phase: 'done', resources: [trackedLink], answer: summary })

    const withoutLinks = applyResearchEvent(running(), topic, { type: 'disconnect' })
    expect(withoutLinks).toEqual({
      phase: 'error',
      topic,
      steps: [],
      code: 'service_unreachable',
    })
  })

  it('reports no_result when done arrives without links', () => {
    expect(applyResearchEvent(running(), topic, { type: 'done' })).toEqual({
      phase: 'error',
      topic,
      steps: [],
      code: 'no_result',
    })
  })
})
