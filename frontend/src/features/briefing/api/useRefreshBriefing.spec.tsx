import type { ReactNode } from 'react'
import { act, renderHook } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { BriefingOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { makeBriefing, makeBriefingItem } from '../testFixtures'
import { fetchCurrentBriefing } from './useCurrentBriefing'
import { useRefreshBriefing } from './useRefreshBriefing'

vi.mock('./useCurrentBriefing', () => ({ fetchCurrentBriefing: vi.fn() }))

const fetchMock = vi.mocked(fetchCurrentBriefing)

const opened = '2026-11-13T09:05:00Z'
const pendingItem = makeBriefingItem({
  summary: null,
  summary_pending: true,
})
const filledItem = makeBriefingItem({
  summary: 'Filled in.',
  summary_pending: false,
})

const setup = (displayed: BriefingOut | null) => {
  const queryClient = new QueryClient()
  queryClient.setQueryData([QueryKeys.Briefing], displayed)
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  const { result } = renderHook(() => useRefreshBriefing(), { wrapper })
  return {
    queryClient,
    refresh: result.current,
    displayed: () =>
      queryClient.getQueryData<BriefingOut>([QueryKeys.Briefing]),
    next: () =>
      queryClient.getQueryData<BriefingOut | null>([QueryKeys.NextBriefing]),
  }
}

describe('useRefreshBriefing', () => {
  beforeEach(() => {
    fetchMock.mockReset()
  })

  it('fills pending text into the briefing on screen', async () => {
    fetchMock.mockResolvedValue(
      makeBriefing({ opened_at: opened, items: [filledItem] }),
    )
    const { refresh, displayed, next } = setup(
      makeBriefing({ opened_at: opened, items: [pendingItem] }),
    )

    await act(() => refresh())

    expect(displayed()?.items[0].summary).toBe('Filled in.')
    expect(next()).toBeNull()
  })

  it('holds a different briefing as the next one', async () => {
    const draft = makeBriefing({ id: 'draft' })
    fetchMock.mockResolvedValue(draft)
    const current = makeBriefing({ id: 'current', opened_at: opened })
    const { refresh, displayed, next } = setup(current)

    await act(() => refresh())

    expect(displayed()).toEqual(current)
    expect(next()).toEqual(draft)
  })

  it('shows the different briefing straight away with takeNext', async () => {
    const draft = makeBriefing({ id: 'draft' })
    fetchMock.mockResolvedValue(draft)
    const { refresh, displayed, next } = setup(
      makeBriefing({ id: 'current', opened_at: opened }),
    )

    await act(() => refresh({ takeNext: true }))

    expect(displayed()).toEqual(draft)
    expect(next()).toBeNull()
  })

  it('swallows a failed fetch and keeps what is shown', async () => {
    fetchMock.mockRejectedValue(new Error('network'))
    const current = makeBriefing({ opened_at: opened })
    const { refresh, displayed } = setup(current)

    await expect(act(() => refresh())).resolves.toBeUndefined()
    expect(displayed()).toEqual(current)
  })

  it('drops a response that arrives after a newer refresh started', async () => {
    let resolveOld: (value: BriefingOut) => void = () => {}
    fetchMock
      .mockImplementationOnce(
        () => new Promise((resolve) => (resolveOld = resolve)),
      )
      .mockResolvedValueOnce(
        makeBriefing({ opened_at: opened, items: [filledItem] }),
      )
    const { refresh, displayed } = setup(
      makeBriefing({ opened_at: opened, items: [pendingItem] }),
    )

    const older = refresh()
    await act(() => refresh())
    await act(async () => {
      resolveOld(makeBriefing({ opened_at: opened, items: [pendingItem] }))
      await older
    })

    expect(displayed()?.items[0].summary).toBe('Filled in.')
  })

  it('keeps a dropped takeNext call intent for the newest refresh', async () => {
    let resolveTap: (value: BriefingOut) => void = () => {}
    const draft = makeBriefing({ id: 'draft' })
    fetchMock
      .mockImplementationOnce(
        () => new Promise((resolve) => (resolveTap = resolve)),
      )
      .mockResolvedValueOnce(draft)
    const current = makeBriefing({ id: 'current', opened_at: opened })
    const { refresh, displayed, next } = setup(current)

    const tap = refresh({ takeNext: true })
    await act(() => refresh())

    expect(displayed()).toEqual(draft)
    expect(next()).toBeNull()

    await act(async () => {
      resolveTap(makeBriefing({ id: 'other' }))
      await tap
    })

    expect(displayed()).toEqual(draft)
    expect(next()).toBeNull()
  })

  it('keeps the order of a briefing opened while the open is in flight', async () => {
    const first = makeBriefingItem({ candidate_id: 'first' })
    const second = makeBriefingItem({ candidate_id: 'second' })
    fetchMock.mockResolvedValue(
      makeBriefing({ opened_at: null, items: [second, first] }),
    )
    const { refresh, displayed } = setup(
      makeBriefing({ opened_at: opened, items: [first, second] }),
    )

    await act(() => refresh())

    expect(displayed()?.items.map((item) => item.candidate_id)).toEqual([
      'first',
      'second',
    ])
  })

  it('writes nothing once the cache is cleared mid-fetch (logout)', async () => {
    let resolveFetch: (value: BriefingOut) => void = () => {}
    fetchMock.mockImplementationOnce(
      () => new Promise((resolve) => (resolveFetch = resolve)),
    )
    const { queryClient, refresh, displayed, next } = setup(
      makeBriefing({ opened_at: opened, items: [pendingItem] }),
    )

    const pending = refresh()
    queryClient.clear()
    await act(async () => {
      resolveFetch(makeBriefing({ id: 'other' }))
      await pending
    })

    expect(displayed()).toBeUndefined()
    expect(next()).toBeUndefined()
  })
})
