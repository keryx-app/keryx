import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { describe, expect, it } from 'vitest'

import { QueryKeys } from '@/lib/query-keys'

import { makeBriefing } from '../testFixtures'
import { useNextBriefing } from './useNextBriefing'

describe('useNextBriefing', () => {
  it('is null until a next briefing is held, then returns it', async () => {
    const queryClient = new QueryClient()
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    )
    const { result } = renderHook(() => useNextBriefing(), { wrapper })

    expect(result.current).toBeNull()

    const next = makeBriefing({ id: 'draft' })
    act(() => {
      queryClient.setQueryData([QueryKeys.NextBriefing], next)
    })
    await waitFor(() => expect(result.current).toEqual(next))
  })
})
