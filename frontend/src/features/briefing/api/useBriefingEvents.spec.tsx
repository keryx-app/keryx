import { renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  BRIEFING_EVENTS_URL,
  RETRY_MAX_MS,
  RETRY_MIN_MS,
  useBriefingEvents,
} from './useBriefingEvents'
import { useRefreshBriefing } from './useRefreshBriefing'

vi.mock('./useRefreshBriefing', () => ({ useRefreshBriefing: vi.fn() }))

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

describe('useBriefingEvents', () => {
  const refresh = vi.fn()

  beforeEach(() => {
    vi.useFakeTimers()
    FakeEventSource.instances = []
    vi.stubGlobal('EventSource', FakeEventSource)
    refresh.mockReset().mockResolvedValue(undefined)
    vi.mocked(useRefreshBriefing).mockReturnValue(refresh)
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('subscribes to the briefing events stream', () => {
    renderHook(() => useBriefingEvents())
    expect(FakeEventSource.instances).toHaveLength(1)
    expect(latest().url).toBe(BRIEFING_EVENTS_URL)
  })

  it('refreshes on briefing.updated', () => {
    renderHook(() => useBriefingEvents())
    latest().emit('briefing.updated')
    expect(refresh).toHaveBeenCalledTimes(1)
  })

  it('refreshes on every (re)connect to catch missed events', () => {
    renderHook(() => useBriefingEvents())
    latest().open()
    latest().fail(FakeEventSource.CONNECTING) // browser retries by itself
    latest().open()
    expect(refresh).toHaveBeenCalledTimes(2)
    expect(FakeEventSource.instances).toHaveLength(1)
  })

  it('reconnects itself after the browser gives up, backing off', () => {
    renderHook(() => useBriefingEvents())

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
    renderHook(() => useBriefingEvents())
    for (let attempt = 0; attempt < 10; attempt += 1) {
      latest().fail(FakeEventSource.CLOSED)
      vi.advanceTimersByTime(RETRY_MAX_MS)
    }
    expect(FakeEventSource.instances).toHaveLength(11)
  })

  it('closes the stream and stops retrying on unmount', () => {
    const { unmount } = renderHook(() => useBriefingEvents())
    const source = latest()
    source.fail(FakeEventSource.CLOSED)
    unmount()
    vi.advanceTimersByTime(RETRY_MAX_MS)
    expect(source.closed).toBe(true)
    expect(FakeEventSource.instances).toHaveLength(1)
  })
})
