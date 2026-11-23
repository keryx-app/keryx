import { act, renderHook } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { sendStoryExpand } from '@/api/readerEvents'

import { useCurrentBriefing } from '../../api/useCurrentBriefing'
import { useOpenBriefing } from '../../api/useOpenBriefing'
import { makeBriefing, makeBriefingItem } from '../../testFixtures'
import { useBriefingPage } from './useBriefingPage'

vi.mock('../../api/useCurrentBriefing', () => ({
  useCurrentBriefing: vi.fn(),
}))
vi.mock('../../api/useOpenBriefing', () => ({ useOpenBriefing: vi.fn() }))
vi.mock('@/api/readerEvents', () => ({
  sendStoryExpand: vi.fn(() => Promise.resolve()),
}))

const sendStoryExpandMock = vi.mocked(sendStoryExpand)

const useCurrentBriefingMock = vi.mocked(useCurrentBriefing)
const useOpenBriefingMock = vi.mocked(useOpenBriefing)

const lead = makeBriefingItem({
  candidate_id: 'lead-1',
  tier: 'lead',
  position: 1,
})
const topic = makeBriefingItem({
  candidate_id: 'topic-1',
  tier: 'topics',
  position: 2,
  is_new: false,
  tags: [{ id: 't-ai', title: 'AI' }],
})
const also = makeBriefingItem({
  candidate_id: 'also-1',
  tier: 'also',
  position: 3,
  is_paywalled: true,
})

const loaded = (overrides = {}) => ({
  briefing: makeBriefing({ items: [lead, topic, also], ...overrides }),
  isLoading: false,
  isError: false,
})

describe('useBriefingPage', () => {
  const openBriefing = vi.fn()

  beforeEach(() => {
    openBriefing.mockReset()
    sendStoryExpandMock.mockClear()
    useOpenBriefingMock.mockReturnValue({ openBriefing })
    useCurrentBriefingMock.mockReturnValue(loaded())
  })

  it('is loading while the briefing loads', () => {
    useCurrentBriefingMock.mockReturnValue({
      briefing: null,
      isLoading: true,
      isError: false,
    })
    expect(renderHook(() => useBriefingPage()).result.current.status).toBe(
      'loading',
    )
  })

  it('is empty with no briefing or no items', () => {
    useCurrentBriefingMock.mockReturnValue({
      briefing: null,
      isLoading: false,
      isError: false,
    })
    expect(renderHook(() => useBriefingPage()).result.current.status).toBe(
      'empty',
    )
    useCurrentBriefingMock.mockReturnValue(loaded({ items: [] }))
    expect(renderHook(() => useBriefingPage()).result.current.status).toBe(
      'empty',
    )
  })

  it('groups, numbers and counts the items', () => {
    const { result } = renderHook(() => useBriefingPage())

    expect(result.current.status).toBe('ready')
    expect(result.current.tiers.map((tier) => tier.id)).toEqual([
      'lead',
      'topics',
      'also',
    ])
    expect(result.current.storyCount).toBe(3)
    expect(result.current.newCount).toBe(2)
    expect(result.current.remainingCount).toBe(31)
  })

  it('opens an unopened briefing once', () => {
    const { rerender } = renderHook(() => useBriefingPage())
    rerender()

    expect(openBriefing).toHaveBeenCalledTimes(1)
    expect(openBriefing).toHaveBeenCalledWith('briefing-1')
  })

  it('does not reopen an opened briefing', () => {
    useCurrentBriefingMock.mockReturnValue(
      loaded({ opened_at: '2026-11-13T09:00:00Z' }),
    )
    renderHook(() => useBriefingPage())
    expect(openBriefing).not.toHaveBeenCalled()
  })

  it('starts with only the lead expanded and toggles items', () => {
    const { result } = renderHook(() => useBriefingPage())

    expect(result.current.isOpen('lead-1')).toBe(true)
    expect(result.current.isOpen('topic-1')).toBe(false)

    act(() => result.current.toggleItem('topic-1'))
    expect(result.current.isOpen('topic-1')).toBe(true)
    act(() => result.current.toggleItem('lead-1'))
    expect(result.current.isOpen('lead-1')).toBe(false)
  })

  it('expands and collapses every expandable item', () => {
    const { result } = renderHook(() => useBriefingPage())

    expect(result.current.allExpanded).toBe(false)
    act(() => result.current.toggleAll())
    expect(result.current.allExpanded).toBe(true)
    expect(result.current.isOpen('topic-1')).toBe(true)
    act(() => result.current.toggleAll())
    expect(result.current.isOpen('lead-1')).toBe(false)
  })

  it('sends nothing for the lead, which starts expanded', () => {
    renderHook(() => useBriefingPage())

    expect(sendStoryExpandMock).not.toHaveBeenCalled()
  })

  it('sends one briefing expand with the candidate id when a story is expanded', () => {
    const { result } = renderHook(() => useBriefingPage())

    act(() => result.current.toggleItem('topic-1'))

    expect(sendStoryExpandMock).toHaveBeenCalledTimes(1)
    expect(sendStoryExpandMock).toHaveBeenCalledWith('topic-1', 'briefing')
  })

  it('sends nothing on collapse', () => {
    const { result } = renderHook(() => useBriefingPage())

    act(() => result.current.toggleItem('lead-1'))

    expect(sendStoryExpandMock).not.toHaveBeenCalled()
  })

  it('sends again when the reader re-expands a story they collapsed', () => {
    const { result } = renderHook(() => useBriefingPage())

    act(() => result.current.toggleItem('lead-1'))
    act(() => result.current.toggleItem('lead-1'))

    expect(sendStoryExpandMock).toHaveBeenCalledTimes(1)
    expect(sendStoryExpandMock).toHaveBeenCalledWith('lead-1', 'briefing')
  })

  it('sends nothing for Expand all', () => {
    const { result } = renderHook(() => useBriefingPage())

    act(() => result.current.toggleAll())

    expect(sendStoryExpandMock).not.toHaveBeenCalled()
  })

  it('shows paywalled items too', () => {
    const { result } = renderHook(() => useBriefingPage())

    expect(
      result.current.tiers.flatMap((tier) =>
        tier.items.map(({ item }) => item.candidate_id),
      ),
    ).toContain('also-1')
  })

  it('starts a newly shown briefing with only its lead expanded', () => {
    const { result, rerender } = renderHook(() => useBriefingPage())
    act(() => result.current.toggleItem('topic-1'))
    expect(result.current.isOpen('topic-1')).toBe(true)

    useCurrentBriefingMock.mockReturnValue(loaded({ id: 'briefing-2' }))
    rerender()

    expect(result.current.isOpen('topic-1')).toBe(false)
    expect(result.current.isOpen('lead-1')).toBe(true)
  })

  it('opens the next briefing when it replaces the current one', () => {
    useCurrentBriefingMock.mockReturnValue(
      loaded({ opened_at: '2026-11-13T09:00:00Z' }),
    )
    const { rerender } = renderHook(() => useBriefingPage())
    expect(openBriefing).not.toHaveBeenCalled()

    useCurrentBriefingMock.mockReturnValue(loaded({ id: 'briefing-2' }))
    rerender()

    expect(openBriefing).toHaveBeenCalledWith('briefing-2')
  })
})
