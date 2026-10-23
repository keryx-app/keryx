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

const makeTags = (count: number) =>
  Array.from({ length: count }, (_, index) => ({
    id: `tag-${index}`,
    title: `Tag ${index}`,
    category: { id: 'c1', name: 'Sports' },
  }))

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

  it('exposes the tags and isLoading from useFeedTags and resolves the selected tag id from the URL slug', () => {
    useSearchMock.mockReturnValue({ tag: 'football' })

    const { result } = renderHook(() => useTagPills(), {
      wrapper: createWrapper(),
    })

    expect(result.current.tags).toEqual([footballTag, aiTag])
    expect(result.current.isLoading).toBe(false)
    expect(result.current.selectedTagId).toBe('t1')
  })

  it('exposes isLoading true while useFeedTags is loading', () => {
    useSearchMock.mockReturnValue({ tag: undefined })
    useFeedTagsMock.mockReturnValue({ tags: [], isLoading: true })

    const { result } = renderHook(() => useTagPills(), {
      wrapper: createWrapper(),
    })

    expect(result.current.isLoading).toBe(true)
  })

  it('has no selected tag when the URL has no tag slug', () => {
    useSearchMock.mockReturnValue({ tag: undefined })

    const { result } = renderHook(() => useTagPills(), {
      wrapper: createWrapper(),
    })

    expect(result.current.selectedTagId).toBeUndefined()
  })

  it('has no selected tag when the URL slug matches nothing in the feed', () => {
    useSearchMock.mockReturnValue({ tag: 'nonexistent' })

    const { result } = renderHook(() => useTagPills(), {
      wrapper: createWrapper(),
    })

    expect(result.current.selectedTagId).toBeUndefined()
  })

  it('navigates with the chosen tag slugified from the selected tag title', () => {
    useSearchMock.mockReturnValue({ tag: undefined })

    const { result } = renderHook(() => useTagPills(), {
      wrapper: createWrapper(),
    })
    result.current.selectTag('t2')

    expect(navigateMock).toHaveBeenCalledWith({ search: expect.any(Function) })
    const [[{ search: searchUpdater }]] = navigateMock.mock.calls
    expect(searchUpdater({ tag: undefined })).toEqual({ tag: 'ai' })
  })

  it('navigates with the tag slug cleared when selecting "All"', () => {
    useSearchMock.mockReturnValue({ tag: 'football' })

    const { result } = renderHook(() => useTagPills(), {
      wrapper: createWrapper(),
    })
    result.current.selectTag(undefined)

    const [[{ search: searchUpdater }]] = navigateMock.mock.calls
    expect(searchUpdater({ tag: 'football' })).toEqual({ tag: undefined })
  })

  it('exposes only the first 9 tags, in the order the backend returned them', () => {
    useSearchMock.mockReturnValue({ tag: undefined })
    const tags = makeTags(12)
    useFeedTagsMock.mockReturnValue({ tags, isLoading: false })

    const { result } = renderHook(() => useTagPills(), {
      wrapper: createWrapper(),
    })

    expect(result.current.tags).toEqual(tags.slice(0, 9))
  })

  it('exposes every tag when there are fewer than 9', () => {
    useSearchMock.mockReturnValue({ tag: undefined })
    const tags = makeTags(3)
    useFeedTagsMock.mockReturnValue({ tags, isLoading: false })

    const { result } = renderHook(() => useTagPills(), {
      wrapper: createWrapper(),
    })

    expect(result.current.tags).toEqual(tags)
  })

  it('still resolves a selected tag from the URL slug when it is beyond the first 9', () => {
    useSearchMock.mockReturnValue({ tag: 'tag-10' })
    useFeedTagsMock.mockReturnValue({ tags: makeTags(12), isLoading: false })

    const { result } = renderHook(() => useTagPills(), {
      wrapper: createWrapper(),
    })

    expect(result.current.selectedTagId).toBe('tag-10')
  })
})
