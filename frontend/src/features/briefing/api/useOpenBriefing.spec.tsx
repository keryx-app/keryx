import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { AxiosResponse } from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { BriefingOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { makeBriefing } from '../testFixtures'
import { briefingsApi } from './briefingsApi'
import { useOpenBriefing } from './useOpenBriefing'

vi.mock('./briefingsApi', () => ({
  briefingsApi: { openBriefing: vi.fn() },
}))

const openBriefingMock = vi.mocked(briefingsApi.openBriefing)

const setup = (cached: BriefingOut | null) => {
  const queryClient = new QueryClient({
    defaultOptions: { mutations: { retry: false } },
  })
  queryClient.setQueryData([QueryKeys.Briefing], cached)
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return { queryClient, ...renderHook(() => useOpenBriefing(), { wrapper }) }
}

describe('useOpenBriefing', () => {
  beforeEach(() => {
    openBriefingMock.mockReset()
  })

  it('opens the briefing and records opened_at in the cache', async () => {
    openBriefingMock.mockResolvedValue({
      data: { id: 'briefing-1', opened_at: '2026-11-13T09:05:00Z' },
    } as AxiosResponse)
    const { queryClient, result } = setup(makeBriefing({ id: 'briefing-1' }))

    act(() => result.current.openBriefing('briefing-1'))

    await waitFor(() =>
      expect(
        queryClient.getQueryData<BriefingOut>([QueryKeys.Briefing])?.opened_at,
      ).toBe('2026-11-13T09:05:00Z'),
    )
    expect(openBriefingMock).toHaveBeenCalledWith('briefing-1')
  })

  it('leaves a different cached briefing alone', async () => {
    openBriefingMock.mockResolvedValue({
      data: { id: 'briefing-old', opened_at: '2026-11-13T09:05:00Z' },
    } as AxiosResponse)
    const { queryClient, result } = setup(makeBriefing({ id: 'briefing-1' }))

    act(() => result.current.openBriefing('briefing-old'))

    await waitFor(() => expect(openBriefingMock).toHaveBeenCalled())
    expect(
      queryClient.getQueryData<BriefingOut>([QueryKeys.Briefing])?.opened_at,
    ).toBeNull()
  })

  it('records opened_at while the request is still pending', async () => {
    openBriefingMock.mockReturnValue(new Promise(() => {}))
    const { queryClient, result } = setup(makeBriefing({ id: 'briefing-1' }))

    act(() => result.current.openBriefing('briefing-1'))

    await waitFor(() =>
      expect(
        queryClient.getQueryData<BriefingOut>([QueryKeys.Briefing])?.opened_at,
      ).not.toBeNull(),
    )
  })

  it('keeps opened_at when the request fails', async () => {
    openBriefingMock.mockRejectedValue(new Error('network'))
    const { queryClient, result } = setup(makeBriefing({ id: 'briefing-1' }))

    act(() => result.current.openBriefing('briefing-1'))

    await waitFor(() => expect(openBriefingMock).toHaveBeenCalled())
    await waitFor(() =>
      expect(queryClient.getMutationCache().getAll()[0]?.state.status).toBe(
        'error',
      ),
    )
    expect(
      queryClient.getQueryData<BriefingOut>([QueryKeys.Briefing])?.opened_at,
    ).not.toBeNull()
  })
})
