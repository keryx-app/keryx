import type { ReactNode } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { QueryKeys } from '@/lib/query-keys'

import {
  RETRY_MAX_MS,
  RETRY_MIN_MS,
  storyEventsUrl,
  useStoryEvents,
} from './useStoryEvents'

class FakeEventSource {
  static readonly CONNECTING = 0
  static readonly OPEN = 1
  static readonly CLOSED = 2
  static instances: FakeEventSource[] = []

  readyState = FakeEventSource.CONNECTING
  onopen: (() => void) | null = null
  onerror: (() => void) | null = null
  listeners = new Map<string, () => void>()
  closed = false

  constructor(public url: string) {
    FakeEventSource.instances.push(this)
  }

  addEventListener(type: string, listener: () => void) {
    this.listeners.set(type, listener)
  }

  close() {
    this.closed = true
    this.readyState = FakeEventSource.CLOSED
  }

  // Test helpers
  open() {
    this.readyState = FakeEventSource.OPEN
    this.onopen?.()
  }

  emit(type: string) {
    this.listeners.get(type)?.()
  }

  fail(readyState: number) {
    this.readyState = readyState
    this.onerror?.()
  }
}

const latest = () => FakeEventSource.instances.at(-1)!

describe('useStoryEvents', () => {
  let queryClient: QueryClient
  let refresh: ReturnType<typeof vi.spyOn>
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  const render = (storyId = 'story-1') =>
    renderHook(({ id }) => useStoryEvents(id), {
      wrapper,
      initialProps: { id: storyId },
    })

  beforeEach(() => {
    vi.useFakeTimers()
    FakeEventSource.instances = []
    vi.stubGlobal('EventSource', FakeEventSource)
    queryClient = new QueryClient()
    refresh = vi
      .spyOn(queryClient, 'invalidateQueries')
      .mockResolvedValue(undefined)
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it("subscribes to the story's events stream", () => {
    render()
    expect(FakeEventSource.instances).toHaveLength(1)
    expect(latest().url).toBe('/api/stories/story-1/subscribe')
    expect(storyEventsUrl('a/b')).toBe('/api/stories/a%2Fb/subscribe')
  })

  it('refetches the story on story.updated', () => {
    render()
    latest().emit('story.updated')
    expect(refresh).toHaveBeenCalledTimes(1)
    expect(refresh).toHaveBeenCalledWith({
      queryKey: [QueryKeys.Story, 'story-1'],
    })
  })

  it('resubscribes when the story changes', () => {
    const { rerender } = render()
    const first = latest()
    rerender({ id: 'story-2' })
    expect(first.closed).toBe(true)
    expect(latest().url).toBe('/api/stories/story-2/subscribe')
  })

  it('refreshes on every (re)connect to catch missed events', () => {
    render()
    latest().open()
    latest().fail(FakeEventSource.CONNECTING) // browser retries by itself
    latest().open()
    expect(refresh).toHaveBeenCalledTimes(2)
    expect(FakeEventSource.instances).toHaveLength(1)
  })

  it('reconnects itself after the browser gives up, backing off', () => {
    render()

    const first = latest()
    first.fail(FakeEventSource.CLOSED)
    expect(first.closed).toBe(true)
    vi.advanceTimersByTime(RETRY_MIN_MS - 1)
    expect(FakeEventSource.instances).toHaveLength(1)
    vi.advanceTimersByTime(1)
    expect(FakeEventSource.instances).toHaveLength(2)

    latest().fail(FakeEventSource.CLOSED)
    vi.advanceTimersByTime(RETRY_MIN_MS)
    expect(FakeEventSource.instances).toHaveLength(2)
    vi.advanceTimersByTime(RETRY_MIN_MS)
    expect(FakeEventSource.instances).toHaveLength(3)

    // A successful open resets the delay, and refreshes.
    latest().open()
    expect(refresh).toHaveBeenCalledTimes(1)
    latest().fail(FakeEventSource.CLOSED)
    vi.advanceTimersByTime(RETRY_MIN_MS)
    expect(FakeEventSource.instances).toHaveLength(4)
  })

  it('never waits longer than the maximum delay', () => {
    render()
    for (let attempt = 0; attempt < 10; attempt += 1) {
      latest().fail(FakeEventSource.CLOSED)
      vi.advanceTimersByTime(RETRY_MAX_MS)
    }
    expect(FakeEventSource.instances).toHaveLength(11)
  })

  it('closes the stream and stops retrying on unmount', () => {
    const { unmount } = render()
    const source = latest()
    source.fail(FakeEventSource.CLOSED)
    unmount()
    vi.advanceTimersByTime(RETRY_MAX_MS)
    expect(source.closed).toBe(true)
    expect(FakeEventSource.instances).toHaveLength(1)
  })
})
