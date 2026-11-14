import type { ReactNode } from 'react'
import { renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AxiosError, AxiosHeaders } from 'axios'
import type { AxiosResponse } from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { QueryKeys } from '@/lib/query-keys'

import { makeBriefing } from '../testFixtures'
import { briefingsApi } from './briefingsApi'
import { useCurrentBriefing } from './useCurrentBriefing'

vi.mock('./briefingsApi', () => ({
  briefingsApi: { getCurrentBriefing: vi.fn() },
}))

const getCurrentBriefingMock = vi.mocked(briefingsApi.getCurrentBriefing)

const setup = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return { queryClient, ...renderHook(() => useCurrentBriefing(), { wrapper }) }
}

const notFound = () =>
  new AxiosError('Not Found', 'ERR_BAD_REQUEST', undefined, undefined, {
    status: 404,
    statusText: 'Not Found',
    headers: {},
    config: { headers: new AxiosHeaders() },
    data: { detail: 'No briefing yet' },
  } as AxiosResponse)

describe('useCurrentBriefing', () => {
  beforeEach(() => {
    getCurrentBriefingMock.mockReset()
  })

  it('returns the current briefing', async () => {
    const briefing = makeBriefing()
    getCurrentBriefingMock.mockResolvedValue({
      data: briefing,
    } as AxiosResponse)

    const { result } = setup()

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.briefing).toEqual(briefing)
    expect(result.current.isError).toBe(false)
  })

  it('returns null when there is no briefing yet (404)', async () => {
    getCurrentBriefingMock.mockRejectedValue(notFound())

    const { result } = setup()

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.briefing).toBeNull()
    expect(result.current.isError).toBe(false)
  })

  it('reports other failures as errors', async () => {
    getCurrentBriefingMock.mockRejectedValue(new Error('network'))

    const { result } = setup()

    await waitFor(() => expect(result.current.isError).toBe(true))
    expect(result.current.briefing).toBeNull()
  })

  it('never goes stale, so focus and remounts do not refetch it', async () => {
    getCurrentBriefingMock.mockResolvedValue({
      data: makeBriefing(),
    } as AxiosResponse)

    const { queryClient, result } = setup()

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    const query = queryClient
      .getQueryCache()
      .find({ queryKey: [QueryKeys.Briefing] })
    expect(query?.isStale()).toBe(false)
    // The refetch flags are observer options, so read them from the hook's
    // observer on the cached query.
    const options = query?.observers[0]?.options
    expect(options?.refetchOnWindowFocus).toBe(false)
    expect(options?.refetchOnReconnect).toBe(false)
  })
})
