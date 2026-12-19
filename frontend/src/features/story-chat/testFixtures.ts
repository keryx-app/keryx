import { vi } from 'vitest'

/** Test helpers for story chat: event-stream and JSON `fetch` responses. */

export const citation = (ref: string, publisher: string) => ({
  ref,
  article_id: `id-${ref}`,
  publisher,
  title: `${publisher} article`,
  url: `https://example.com/${ref}`,
})

export const sse = (event: string, data: object) =>
  `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`

export const answerResponse = (...chunks: string[]) => {
  const encoder = new TextEncoder()
  return new Response(
    new ReadableStream<Uint8Array>({
      start(controller) {
        chunks.forEach((c) => controller.enqueue(encoder.encode(c)))
        controller.close()
      },
    }),
    { status: 200, headers: { 'Content-Type': 'text/event-stream' } },
  )
}

export const jsonResponse = (status: number, body: object = {}) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })

/** Makes every `matchMedia` query match or not. */
export const stubScreen = (desktop: boolean) =>
  vi.stubGlobal(
    'matchMedia',
    vi.fn(() => ({
      matches: desktop,
      addEventListener: () => {},
      removeEventListener: () => {},
    })),
  )
