import { createElement } from 'react'
import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '@/App'
import { t } from '@/i18n'
import { savedRunState, type ResearchRun, type Thread } from '@/lib/threads'

const user = userEvent.setup()
let saved: Thread[] = []
let stream: FakeStream

class FakeStream extends EventTarget {
  close = vi.fn()
  readonly url: string

  constructor(url: string) {
    super()
    this.url = url
    stream = this
  }

  send(type: string, data: unknown) {
    act(() => void this.dispatchEvent(new MessageEvent(type, { data: JSON.stringify(data) })))
  }
}

function makeRun(id: string, topic: string): ResearchRun {
  return {
    id,
    topic,
    resources: [
      { url: 'https://a.com', title: `${topic} docs`, kind: 'article', reason: '' },
      { url: 'https://b.com', title: 'B', kind: 'article', reason: '' },
      { url: 'https://c.com', title: 'C', kind: 'article', reason: '' },
    ],
    fetched_sources: [
      { index: 1, markdown: '# A', error: '' },
      { index: 2, markdown: '', error: 'timeout' },
    ],
    answer: { format: 'summary', overview: { text: `About ${topic}.`, sources: [1] }, steps: [], next_topics: [] },
  }
}

async function fakeApi(url: string, options?: RequestInit) {
  const id = url.split('/research/threads/')[1]
  if (!id) return Response.json(saved.map((thread) => ({ id: thread.id, title: thread.title, updated_at: '' })))
  const thread = saved.find((item) => item.id === id)
  if (!thread) return new Response(null, { status: 404 })
  if (options?.method !== 'DELETE') return Response.json(thread)
  saved = saved.filter((item) => item.id !== id)

  return new Response(null, { status: 204 })
}

async function confirmDelete(title: string) {
  const item = screen.getByLabelText(t.threads.deleteThread(title)).closest('li')!
  await user.click(within(item).getByText(t.threads.delete))
}

beforeEach(() => {
  saved = [
    { id: 't1', title: 'rust', runs: [makeRun('r1', 'rust'), makeRun('r2', 'rust async')] },
    { id: 't2', title: 'go', runs: [makeRun('r3', 'go')] },
  ]
  window.history.replaceState(null, '', '/?lang=en')
  vi.stubGlobal('fetch', vi.fn(fakeApi))
  vi.stubGlobal('EventSource', FakeStream)
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('savedRunState', () => {
  it('restores the read status and the text of each page', () => {
    const state = savedRunState(makeRun('r1', 'rust'))

    expect(state).toMatchObject({
      phase: 'done',
      topic: 'rust',
      resources: [
        { fetchStatus: 'read', markdown: '# A' },
        { fetchStatus: 'failed', error: 'timeout' },
        { fetchStatus: 'not_fetched' },
      ],
      answer: { overview: { text: 'About rust.' } },
    })
  })
})

describe('threads', () => {
  it('opens a thread at its last search and can show an earlier one', async () => {
    render(createElement(App))
    await user.click(await screen.findByTitle('rust'))

    expect(await screen.findByText('About rust async.')).toBeTruthy()
    expect(window.location.search).toBe('?lang=en&thread=t1')
    await user.click(within(screen.getByRole('group', { name: t.threads.searches })).getByText('rust'))
    expect(screen.getByText('About rust.')).toBeTruthy()
  })

  it('opens the thread from the address', async () => {
    window.history.replaceState(null, '', '/?thread=t2')
    render(createElement(App))

    expect(await screen.findByText('About go.')).toBeTruthy()
  })

  it('goes to a new thread when the address has a deleted thread', async () => {
    window.history.replaceState(null, '', '/?thread=gone')
    render(createElement(App))

    expect(await screen.findByText(t.errors.thread_not_found.title)).toBeTruthy()
    expect(screen.getByText(t.intro)).toBeTruthy()
    expect(window.location.search).toBe('')
  })

  it('adds a search to the open thread, and starts without a thread after New thread', async () => {
    render(createElement(App))
    await user.click(await screen.findByTitle('go'))
    await screen.findByText('About go.')
    await user.type(screen.getByLabelText(t.topicLabel), 'channels{Enter}')
    expect(stream.url).toContain('thread_id=t2')
    stream.send('result', { resources: [] })
    stream.send('done', {})

    await user.click(screen.getByText(t.threads.new))
    expect(screen.getByText(t.intro)).toBeTruthy()
    await user.type(screen.getByLabelText(t.topicLabel), 'zig{Enter}')
    expect(stream.url).not.toContain('thread_id')
  })

  it('puts a saved search in the list and in the address, and keeps its answer', async () => {
    render(createElement(App))
    await user.type(screen.getByLabelText(t.topicLabel), 'zig{Enter}')
    const run = makeRun('r4', 'zig')
    saved = [{ id: 't3', title: 'zig', runs: [run] }, ...saved]
    stream.send('result', { resources: run.resources })
    stream.send('answer', run.answer)
    stream.send('thread', { id: 't3' })
    stream.send('done', {})

    expect(await screen.findByTitle('zig')).toBeTruthy()
    expect(screen.getByText('About zig.')).toBeTruthy()
    expect(window.location.search).toContain('thread=t3')
  })

  it('keeps the page when another thread is deleted', async () => {
    render(createElement(App))
    await user.click(await screen.findByTitle('go'))
    await screen.findByText('About go.')
    await confirmDelete('rust')

    await waitFor(() => expect(screen.queryByTitle('rust')).toBeNull())
    expect(screen.getByText('About go.')).toBeTruthy()
  })

  it('goes to a new thread when the open thread is deleted', async () => {
    render(createElement(App))
    await user.click(await screen.findByTitle('go'))
    await screen.findByText('About go.')
    await confirmDelete('go')

    expect(await screen.findByText(t.intro)).toBeTruthy()
    await waitFor(() => expect(screen.queryByTitle('go')).toBeNull())
    expect(window.location.search).toBe('?lang=en')
  })

  it('keeps the thread in the list when the delete fails', async () => {
    render(createElement(App))
    await screen.findByTitle('go')
    vi.stubGlobal('fetch', vi.fn(async () => new Response(null, { status: 500 })))
    await confirmDelete('go')

    expect(await screen.findByText(t.threads.deleteFailed)).toBeTruthy()
    expect(screen.getByTitle('go')).toBeTruthy()
  })

  it('starts a new thread after a search in a thread that was deleted in another tab', async () => {
    render(createElement(App))
    await user.click(await screen.findByTitle('go'))
    await screen.findByText('About go.')
    saved = []
    await user.type(screen.getByLabelText(t.topicLabel), 'channels{Enter}')
    stream.send('error', { code: 'thread_not_found', message: '' })

    await waitFor(() => expect(screen.queryByTitle('go')).toBeNull())
    await user.type(screen.getByLabelText(t.topicLabel), '{Enter}')
    expect(stream.url).not.toContain('thread_id')
  })

  it('ignores a list that arrives after a newer list', async () => {
    render(createElement(App))
    await screen.findByTitle('go')
    const lateLists: (() => void)[] = []
    vi.stubGlobal('fetch', async (url: string, options?: RequestInit) => {
      const response = await fakeApi(url, options)
      if (url.endsWith('/threads')) await new Promise<void>((resolve) => lateLists.push(resolve))

      return response
    })
    await confirmDelete('go')
    await confirmDelete('rust')
    await waitFor(() => expect(lateLists).toHaveLength(2))
    await act(async () => lateLists[1]!())
    await act(async () => lateLists[0]!())

    expect(screen.queryByTitle('rust')).toBeNull()
  })

  it('tells that a saved search has no links', async () => {
    saved = [{ id: 't4', title: 'empty', runs: [{ ...makeRun('r5', 'empty'), resources: [], answer: null }] }]
    render(createElement(App))
    await user.click(await screen.findByTitle('empty'))

    expect((await screen.findAllByText(new RegExp(t.errors.no_result.title))).length).toBeGreaterThan(0)
  })
})
