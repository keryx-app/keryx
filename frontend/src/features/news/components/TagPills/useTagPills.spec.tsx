import type { ReactNode } from 'react'
import { renderHook } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useNavigate, useSearch } from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useFeedTags } from '../../hooks/useFeedTags'
import { useTagPills } from './useTagPills'

vi.mock('@tanstack/react-router', () => ({
  useSearch: vi.fn(),
  useNavigate: vi.fn(),
}))

vi.mock('../../hooks/useFeedTags', () => ({
  useFeedTags: vi.fn(),
}))

const useSearchMock = vi.mocked(useSearch)
const useNavigateMock = vi.mocked(useNavigate)
const useFeedTagsMock = vi.mocked(useFeedTags)

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
}

const footballTag = {
  id: 't1',
  title: 'Football',
  category: { id: 'c1', name: 'Sports' },
}
const aiTag = {
  id: 't2',
  title: 'AI',
  category: { id: 'c2', name: 'Technology' },
}

describe('useTagPills', () => {
  const navigateMock = vi.fn()

  beforeEach(() => {
    navigateMock.mockReset()
    useNavigateMock.mockReturnValue(navigateMock)
    useFeedTagsMock.mockReturnValue({
      tags: [footballTag, aiTag],
      isLoading: false,
    })
  })

  it('exposes the tags and isLoading from useFeedTags and the current tagId from the URL', () => {
    useSearchMock.mockReturnValue({ tagId: 't1' })

    const { result } = renderHook(() => useTagPills(), {
      wrapper: createWrapper(),
    })

    expect(result.current.tags).toEqual([footballTag, aiTag])
    expect(result.current.isLoading).toBe(false)
    expect(result.current.selectedTagId).toBe('t1')
  })

  it('exposes isLoading true while useFeedTags is loading', () => {
    useSearchMock.mockReturnValue({ tagId: undefined })
    useFeedTagsMock.mockReturnValue({ tags: [], isLoading: true })

    const { result } = renderHook(() => useTagPills(), {
      wrapper: createWrapper(),
    })

    expect(result.current.isLoading).toBe(true)
  })

  it('has no selected tag when the URL has no tagId', () => {
    useSearchMock.mockReturnValue({ tagId: undefined })

    const { result } = renderHook(() => useTagPills(), {
      wrapper: createWrapper(),
    })

    expect(result.current.selectedTagId).toBeUndefined()
  })

  it('navigates with the chosen tagId merged into the existing search params', () => {
    useSearchMock.mockReturnValue({ tagId: undefined })

    const { result } = renderHook(() => useTagPills(), {
      wrapper: createWrapper(),
    })
    result.current.selectTag('t2')

    expect(navigateMock).toHaveBeenCalledWith({ search: expect.any(Function) })
    const [[{ search: searchUpdater }]] = navigateMock.mock.calls
    expect(searchUpdater({ tagId: undefined })).toEqual({ tagId: 't2' })
  })

  it('navigates with tagId cleared when selecting "All"', () => {
    useSearchMock.mockReturnValue({ tagId: 't1' })

    const { result } = renderHook(() => useTagPills(), {
      wrapper: createWrapper(),
    })
    result.current.selectTag(undefined)

    const [[{ search: searchUpdater }]] = navigateMock.mock.calls
    expect(searchUpdater({ tagId: 't1' })).toEqual({ tagId: undefined })
  })
})
