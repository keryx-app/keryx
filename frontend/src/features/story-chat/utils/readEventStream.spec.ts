import { describe, expect, it } from 'vitest'

import { readEventStream } from './readEventStream'
import type { ServerSentEvent } from './readEventStream'

const streamOf = (...chunks: string[]) => {
  const encoder = new TextEncoder()
  return new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
      controller.close()
    },
  })
}

const readAll = async (body: ReadableStream<Uint8Array>) => {
  const events: ServerSentEvent[] = []
  for await (const event of readEventStream(body)) events.push(event)
  return events
}

describe('readEventStream', () => {
  it('yields each named event with its data', async () => {
    const events = await readAll(
      streamOf(
        'event: delta\ndata: {"text":"Hi"}\n\n',
        'event: done\ndata: {"citations":[]}\n\n',
      ),
    )

    expect(events).toEqual([
      { event: 'delta', data: '{"text":"Hi"}' },
      { event: 'done', data: '{"citations":[]}' },
    ])
  })

  it('joins events split across chunks', async () => {
    const events = await readAll(
      streamOf('event: del', 'ta\ndata: {"te', 'xt":"Hi"}\n', '\n'),
    )

    expect(events).toEqual([{ event: 'delta', data: '{"text":"Hi"}' }])
  })

  it('skips comments and drops an unfinished last event', async () => {
    const events = await readAll(
      streamOf(': keep-alive\n\n', 'event: delta\ndata: {}\n\n', 'event: done'),
    )

    expect(events).toEqual([{ event: 'delta', data: '{}' }])
  })

  it('reads CRLF line endings and unnamed events', async () => {
    const events = await readAll(streamOf('data: plain\r\n\r\n'))

    expect(events).toEqual([{ event: 'message', data: 'plain' }])
  })
})
