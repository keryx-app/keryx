import { render } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useIntersectionObserver } from './useIntersectionObserver'

class MockIntersectionObserver {
  static instances: MockIntersectionObserver[] = []
  callback: IntersectionObserverCallback
  observe = vi.fn()
  disconnect = vi.fn()
  unobserve = vi.fn()

  constructor(callback: IntersectionObserverCallback) {
    this.callback = callback
    MockIntersectionObserver.instances.push(this)
  }
}

type SentinelProps = {
  onIntersect: () => void
  enabled?: boolean
}

const Sentinel = ({ onIntersect, enabled }: SentinelProps) => {
  const ref = useIntersectionObserver({ onIntersect, enabled })
  return <div ref={ref} />
}

describe('useIntersectionObserver', () => {
  beforeEach(() => {
    MockIntersectionObserver.instances = []
    vi.stubGlobal('IntersectionObserver', MockIntersectionObserver)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('observes the sentinel element', () => {
    render(<Sentinel onIntersect={vi.fn()} />)

    expect(MockIntersectionObserver.instances).toHaveLength(1)
    expect(MockIntersectionObserver.instances[0].observe).toHaveBeenCalledWith(
      expect.any(HTMLDivElement),
    )
  })

  it('calls onIntersect when the sentinel becomes visible', () => {
    const onIntersect = vi.fn()
    render(<Sentinel onIntersect={onIntersect} />)

    const [observer] = MockIntersectionObserver.instances
    observer.callback(
      [{ isIntersecting: true } as IntersectionObserverEntry],
      observer as unknown as IntersectionObserver,
    )

    expect(onIntersect).toHaveBeenCalledTimes(1)
  })

  it('does not call onIntersect when the sentinel is not intersecting', () => {
    const onIntersect = vi.fn()
    render(<Sentinel onIntersect={onIntersect} />)

    const [observer] = MockIntersectionObserver.instances
    observer.callback(
      [{ isIntersecting: false } as IntersectionObserverEntry],
      observer as unknown as IntersectionObserver,
    )

    expect(onIntersect).not.toHaveBeenCalled()
  })

  it('does not create an observer when disabled', () => {
    render(<Sentinel onIntersect={vi.fn()} enabled={false} />)

    expect(MockIntersectionObserver.instances).toHaveLength(0)
  })

  it('disconnects the observer on unmount', () => {
    const { unmount } = render(<Sentinel onIntersect={vi.fn()} />)
    const [observer] = MockIntersectionObserver.instances

    unmount()

    expect(observer.disconnect).toHaveBeenCalledTimes(1)
  })

  it('disconnects and stops observing once enabled becomes false', () => {
    const { rerender } = render(
      <Sentinel onIntersect={vi.fn()} enabled={true} />,
    )
    const [firstObserver] = MockIntersectionObserver.instances

    rerender(<Sentinel onIntersect={vi.fn()} enabled={false} />)

    expect(firstObserver.disconnect).toHaveBeenCalledTimes(1)
    expect(MockIntersectionObserver.instances).toHaveLength(1)
  })
})
