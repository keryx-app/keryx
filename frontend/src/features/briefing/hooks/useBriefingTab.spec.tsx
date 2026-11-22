import type { ReactNode } from 'react'
import { act, renderHook } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { BriefingOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { useCurrentBriefing } from '../api/useCurrentBriefing'
import { useRefreshBriefing } from '../api/useRefreshBriefing'
import { makeBriefing, makeBriefingItem } from '../testFixtures'
import { useBriefingTab } from './useBriefingTab'

vi.mock('../api/useCurrentBriefing', () => ({ useCurrentBriefing: vi.fn() }))
vi.mock('../api/useRefreshBriefing', () => ({ useRefreshBriefing: vi.fn() }))

const current = makeBriefing({
  id: 'current',
  opened_at: '2026-11-13T09:05:00Z',
})
const draft = makeBriefing({
  id: 'draft',
  items: [
    makeBriefingItem({ candidate_id: 'a' }),
    makeBriefingItem({ candidate_id: 'b' }),
    makeBriefingItem({ candidate_id: 'c' }),
  ],
})

const setup = ({
  shown,
  next = null,
}: {
  shown: BriefingOut
  next?: BriefingOut | null
}) => {
  vi.mocked(useCurrentBriefing).mockReturnValue({
    briefing: shown,
    isLoading: false,
    isError: false,
  })
  const queryClient = new QueryClient()
  queryClient.setQueryData([QueryKeys.Briefing], shown)
  queryClient.setQueryData([QueryKeys.NextBriefing], next)
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  const { result } = renderHook(() => useBriefingTab(), { wrapper })
  return { queryClient, result }
}

describe('useBriefingTab', () => {
  const refresh = vi.fn()

  beforeEach(() => {
    refresh.mockReset().mockResolvedValue(undefined)
    vi.mocked(useRefreshBriefing).mockReturnValue(refresh)
  })

  it('badges the stories waiting in the draft', () => {
    const { result } = setup({ shown: { ...current, new_count: 2 } })
    expect(result.current.badge).toBe(2)
  })

  it('badges the stories of a held next briefing', () => {
    const { result } = setup({ shown: current, next: draft })
    expect(result.current.badge).toBe(3)
  })

  it('shows the held next briefing on tap, then refreshes it', () => {
    const { queryClient, result } = setup({ shown: current, next: draft })

    act(() => result.current.showNextBriefing())

    expect(queryClient.getQueryData([QueryKeys.Briefing])).toEqual(draft)
    expect(queryClient.getQueryData([QueryKeys.NextBriefing])).toBeNull()
    expect(refresh).toHaveBeenCalledTimes(1)
    expect(refresh).toHaveBeenCalledWith()
  })

  it('loads the next briefing on tap when only the count is known', () => {
    const { result } = setup({ shown: { ...current, new_count: 2 } })

    act(() => result.current.showNextBriefing())

    expect(refresh).toHaveBeenCalledWith({ takeNext: true })
  })

  it('does nothing on tap without a badge', () => {
    const { queryClient, result } = setup({ shown: current })

    act(() => result.current.showNextBriefing())

    expect(refresh).not.toHaveBeenCalled()
    expect(queryClient.getQueryData([QueryKeys.Briefing])).toEqual(current)
  })
})
