import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { storyChatUrl, useStoryChat } from './useStoryChat'

const CITATION = {
  ref: 'a1',
  article_id: 'article-1',
  publisher: 'Reuters',
  title: 'Ministers agree a gas cap',
  url: 'https://example.com/a1',
}

const sse = (event: string, data: object) =>
  `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`

/** A stream the test feeds chunk by chunk, then ends. */
const controlledStream = () => {
  const encoder = new TextEncoder()
  let controller!: ReadableStreamDefaultController<Uint8Array>
  const body = new ReadableStream<Uint8Array>({
    start(c) {
      controller = c
    },
  })
  return {
    body,
    push: (chunk: string) => controller.enqueue(encoder.encode(chunk)),
    end: () => controller.close(),
  }
}

const streamResponse = (body: ReadableStream<Uint8Array>) =>
  new Response(body, {
    status: 200,
    headers: { 'Content-Type': 'text/event-stream' },
  })

const answerResponse = (...chunks: string[]) => {
  const stream = controlledStream()
  chunks.forEach(stream.push)
  stream.end()
  return streamResponse(stream.body)
}

const jsonResponse = (status: number, body: object = {}) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })

const DONE = sse('done', { citations: [CITATION], remaining_today: 29 })

describe('useStoryChat', () => {
  let fetchMock: ReturnType<typeof vi.fn>

  beforeEach(() => {
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  const sentBody = (call = 0) =>
    JSON.parse(fetchMock.mock.calls[call][1].body as string) as {
      messages: { role: string; content: string }[]
    }

  it('starts empty and idle', () => {
    const { result } = renderHook(() => useStoryChat('story-1'))

    expect(result.current.messages).toEqual([])
    expect(result.current.status).toEqual({ kind: 'idle' })
    expect(result.current.remainingToday).toBeNull()
  })

  it('shows the answer as chunks arrive, then its citations', async () => {
    const stream = controlledStream()
    fetchMock.mockResolvedValue(streamResponse(stream.body))
    const { result } = renderHook(() => useStoryChat('story-1'))

    act(() => result.current.send('  What was agreed?  '))
    expect(result.current.status).toEqual({ kind: 'streaming' })

    stream.push(sse('delta', { text: 'Ministers ' }))
    await waitFor(() =>
      expect(result.current.messages.at(-1)?.text).toBe('Ministers '),
    )
    stream.push(sse('delta', { text: 'agreed a cap [a1].' }))
    await waitFor(() =>
      expect(result.current.messages.at(-1)?.text).toBe(
        'Ministers agreed a cap [a1].',
      ),
    )
    expect(result.current.status).toEqual({ kind: 'streaming' })

    stream.push(DONE)
    stream.end()
    await waitFor(() => expect(result.current.status).toEqual({ kind: 'idle' }))

    expect(result.current.messages.map((m) => [m.role, m.text])).toEqual([
      ['user', 'What was agreed?'],
      ['assistant', 'Ministers agreed a cap [a1].'],
    ])
    expect(result.current.messages[1].citations).toEqual([CITATION])
    expect(result.current.remainingToday).toBe(29)

    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe(storyChatUrl('story-1'))
    expect(init.method).toBe('POST')
    expect(init.credentials).toBe('include')
    expect(sentBody().messages).toEqual([
      { role: 'user', content: 'What was agreed?' },
    ])
  })

  it('sends the whole conversation with a follow-up', async () => {
    fetchMock
      .mockResolvedValueOnce(
        answerResponse(sse('delta', { text: 'A cap [a1].' }), DONE),
      )
      .mockResolvedValueOnce(
        answerResponse(sse('delta', { text: 'Germany.' }), DONE),
      )
    const { result } = renderHook(() => useStoryChat('story-1'))

    act(() => result.current.send('What was agreed?'))
    await waitFor(() => expect(result.current.status).toEqual({ kind: 'idle' }))
    act(() => result.current.send('Who objected?'))
    await waitFor(() => expect(result.current.messages).toHaveLength(4))
    await waitFor(() => expect(result.current.status).toEqual({ kind: 'idle' }))

    expect(sentBody(1).messages).toEqual([
      { role: 'user', content: 'What was agreed?' },
      { role: 'assistant', content: 'A cap [a1].' },
      { role: 'user', content: 'Who objected?' },
    ])
  })

  it('marks an answer that breaks off as cut off, and retry asks again', async () => {
    fetchMock
      .mockResolvedValueOnce(
        answerResponse(
          sse('delta', { text: 'Ministers ' }),
          sse('error', { code: 'cut_off', message: 'The answer was cut off.' }),
        ),
      )
      .mockResolvedValueOnce(
        answerResponse(sse('delta', { text: 'A cap [a1].' }), DONE),
      )
    const { result } = renderHook(() => useStoryChat('story-1'))

    act(() => result.current.send('What was agreed?'))
    await waitFor(() =>
      expect(result.current.status).toEqual({ kind: 'cutOff' }),
    )
    expect(result.current.messages.at(-1)?.text).toBe('Ministers ')

    act(() => result.current.retry())
    await waitFor(() => expect(result.current.status).toEqual({ kind: 'idle' }))

    expect(sentBody(1).messages).toEqual([
      { role: 'user', content: 'What was agreed?' },
    ])
    expect(result.current.messages.map((m) => m.text)).toEqual([
      'What was agreed?',
      'A cap [a1].',
    ])
  })

  it('treats a stream that ends without done as cut off', async () => {
    fetchMock.mockResolvedValue(
      answerResponse(sse('delta', { text: 'Ministers ' })),
    )
    const { result } = renderHook(() => useStoryChat('story-1'))

    act(() => result.current.send('What was agreed?'))

    await waitFor(() =>
      expect(result.current.status).toEqual({ kind: 'cutOff' }),
    )
  })

  it('reports the daily limit with its reset time (429)', async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(429, {
        detail: 'Used up',
        daily_limit: 30,
        resets_at: '2026-12-20T00:00:00+00:00',
      }),
    )
    const { result } = renderHook(() => useStoryChat('story-1'))

    act(() => result.current.send('What was agreed?'))

    await waitFor(() =>
      expect(result.current.status).toEqual({
        kind: 'limitReached',
        resetsAt: '2026-12-20T00:00:00+00:00',
      }),
    )
    expect(result.current.remainingToday).toBe(0)
    expect(result.current.messages.map((m) => m.role)).toEqual(['user'])
  })

  it.each([
    [409, 'tooLong'],
    [404, 'notFound'],
    [503, 'unavailable'],
  ])('maps a %i refusal to %s', async (status, kind) => {
    fetchMock.mockResolvedValue(jsonResponse(status, { detail: 'No' }))
    const { result } = renderHook(() => useStoryChat('story-1'))

    act(() => result.current.send('What was agreed?'))

    await waitFor(() => expect(result.current.status).toEqual({ kind }))
  })

  it('is unavailable when the request fails outright', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    const { result } = renderHook(() => useStoryChat('story-1'))

    act(() => result.current.send('What was agreed?'))

    await waitFor(() =>
      expect(result.current.status).toEqual({ kind: 'unavailable' }),
    )
  })

  it('replaces a failed question when the reader asks another', async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse(503))
      .mockResolvedValueOnce(answerResponse(DONE))
    const { result } = renderHook(() => useStoryChat('story-1'))

    act(() => result.current.send('First try'))
    await waitFor(() =>
      expect(result.current.status).toEqual({ kind: 'unavailable' }),
    )
    act(() => result.current.send('Second try'))
    await waitFor(() => expect(result.current.status).toEqual({ kind: 'idle' }))

    expect(sentBody(1).messages).toEqual([
      { role: 'user', content: 'Second try' },
    ])
  })

  it('ignores blank questions and questions while streaming', async () => {
    const stream = controlledStream()
    fetchMock.mockResolvedValue(streamResponse(stream.body))
    const { result } = renderHook(() => useStoryChat('story-1'))

    act(() => result.current.send('   '))
    expect(fetchMock).not.toHaveBeenCalled()

    act(() => result.current.send('What was agreed?'))
    act(() => result.current.send('And then?'))

    expect(fetchMock).toHaveBeenCalledTimes(1)
    stream.end()
  })

  it('reset starts a new conversation', async () => {
    fetchMock.mockResolvedValue(answerResponse(DONE))
    const { result } = renderHook(() => useStoryChat('story-1'))
    act(() => result.current.send('What was agreed?'))
    await waitFor(() => expect(result.current.status).toEqual({ kind: 'idle' }))

    act(() => result.current.reset())

    expect(result.current.messages).toEqual([])
  })

  it('starts over and abandons the stream when the story changes', async () => {
    const stream = controlledStream()
    fetchMock.mockResolvedValue(streamResponse(stream.body))
    const { result, rerender } = renderHook(
      ({ storyId }) => useStoryChat(storyId),
      { initialProps: { storyId: 'story-1' } },
    )
    act(() => result.current.send('What was agreed?'))
    await waitFor(() => expect(fetchMock).toHaveBeenCalled())
    const signal = fetchMock.mock.calls[0][1].signal as AbortSignal

    rerender({ storyId: 'story-2' })

    expect(signal.aborted).toBe(true)
    expect(result.current.messages).toEqual([])
    expect(result.current.status).toEqual({ kind: 'idle' })
  })
})
