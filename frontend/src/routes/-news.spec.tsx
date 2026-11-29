import type { ReactNode } from 'react'
import { render } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { NewsTabs } from '@/features/news/components/NewsTabs'
import { useSavedStories } from '@/features/stories/api/queries/useSavedStories'
import { SavedStoriesList } from '@/features/stories/components/SavedStoriesList'
import { useMarkSeen } from '@/features/top-stories/api/queries/useMarkSeen'
import { TopStoriesPanel } from '@/features/top-stories/components/TopStoriesPanel'

import { Route } from './news'

vi.mock('@/features/user/components/RequireAuth', () => ({
  RequireAuth: ({ children }: { children: ReactNode }) => <>{children}</>,
}))
vi.mock('@/features/news/components/HidePaywalledToggle', () => ({
  HidePaywalledToggle: () => null,
}))
vi.mock('@/features/news/components/NewsTabs', () => ({
  NewsTabs: vi.fn(() => null),
}))

vi.mock('@/features/stories/api/queries/useSavedStories', () => ({
  useSavedStories: vi.fn(),
}))
vi.mock('@/features/stories/components/SavedStoriesList', () => ({
  SavedStoriesList: vi.fn(() => null),
}))

vi.mock('@/features/top-stories/api/queries/useMarkSeen', () => ({
  useMarkSeen: vi.fn(),
}))
vi.mock('@/features/top-stories/components/TopStoriesPanel', () => ({
  TopStoriesPanel: vi.fn(() => null),
}))

const navigate = vi.fn()
const useSearchMock = vi.fn()

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    useSearch: (...args: unknown[]) => useSearchMock(...args),
    useNavigate: () => navigate,
    Link: ({ to, children }: { to: string; children?: ReactNode }) => (
      <a href={to}>{children}</a>
    ),
  }
})

describe('/news route', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(useMarkSeen).mockReturnValue({
      previousSeenAt: '2026-11-20T12:00:00Z',
      isLoading: false,
    })
    useSearchMock.mockReturnValue({})
    vi.mocked(useSavedStories).mockReturnValue({
      total: 4,
    } as ReturnType<typeof useSavedStories>)
  })

  const topStoriesProps = () => {
    const News = Route.options.component!
    render(<News />)
    const { topStoriesPanel } = vi.mocked(NewsTabs).mock.calls[0][0]
    render(<>{topStoriesPanel}</>)
    return vi.mocked(TopStoriesPanel).mock.calls[0][0]
  }

  it('stamps the visit and fills the Top stories slot with the previous one', () => {
    const props = topStoriesProps()

    expect(vi.mocked(useMarkSeen)).toHaveBeenCalled()
    expect(props.previousSeenAt).toBe('2026-11-20T12:00:00Z')
  })

  it('defaults Top stories to Past 24h', () => {
    expect(topStoriesProps().period).toBe('day')
  })

  it('reads the period from the URL', () => {
    useSearchMock.mockReturnValue({ period: 'week' })
    expect(topStoriesProps().period).toBe('week')
  })

  it('writes a period to the URL, leaving Past 24h out', () => {
    const { onPeriodChange } = topStoriesProps()
    type Search = { tab?: string; period?: string }

    onPeriodChange('month')
    const toMonth = navigate.mock.calls[0][0].search as (s: Search) => Search
    expect(toMonth({ tab: 'top' })).toEqual({ tab: 'top', period: 'month' })

    onPeriodChange('day')
    const toDay = navigate.mock.calls[1][0].search as (s: Search) => Search
    expect(toDay({ tab: 'top', period: 'month' })).toEqual({
      tab: 'top',
      period: undefined,
    })
  })

  it('validates the period, dropping unknown values', () => {
    const validate = Route.options.validateSearch as (
      search: Record<string, unknown>,
    ) => { period?: string }

    expect(validate({ period: 'week' }).period).toBe('week')
    expect(validate({ period: 'year' }).period).toBeUndefined()
    expect(validate({}).period).toBeUndefined()
  })

  it('defaults Top stories to personalized', () => {
    expect(topStoriesProps().personalized).toBe(true)
  })

  it('reads an unpersonalized Top stories from the URL', () => {
    useSearchMock.mockReturnValue({ personalized: false })
    expect(topStoriesProps().personalized).toBe(false)
  })

  it('writes only an unpersonalized Top stories to the URL', () => {
    const { onPersonalizedChange } = topStoriesProps()
    type Search = { tab?: string; personalized?: false }

    onPersonalizedChange(false)
    const toOff = navigate.mock.calls[0][0].search as (s: Search) => Search
    expect(toOff({ tab: 'top' })).toEqual({ tab: 'top', personalized: false })

    onPersonalizedChange(true)
    const toOn = navigate.mock.calls[1][0].search as (s: Search) => Search
    expect(toOn({ tab: 'top', personalized: false })).toEqual({
      tab: 'top',
      personalized: undefined,
    })
  })

  it('validates personalized, keeping only false', () => {
    const validate = Route.options.validateSearch as (
      search: Record<string, unknown>,
    ) => { personalized?: false }

    expect(validate({ personalized: false }).personalized).toBe(false)
    expect(validate({ personalized: true }).personalized).toBeUndefined()
    expect(validate({ personalized: 'no' }).personalized).toBeUndefined()
  })

  it('fills the Top stories and saved stories slots of the tabs', () => {
    const News = Route.options.component!
    render(<News />)

    const props = vi.mocked(NewsTabs).mock.calls[0][0]
    expect(Object.keys(props).sort()).toEqual([
      'bookmarkedStoriesCount',
      'bookmarkedStoriesPanel',
      'topStoriesPanel',
    ])
    expect(props.bookmarkedStoriesCount).toBe(4)
    render(<>{props.bookmarkedStoriesPanel}</>)
    expect(SavedStoriesList).toHaveBeenCalled()
  })

  it('keeps only a known Bookmarked sub-tab from the URL', () => {
    const validate = Route.options.validateSearch as (
      search: Record<string, unknown>,
    ) => { saved?: string }

    expect(validate({ saved: 'stories' }).saved).toBe('stories')
    expect(validate({ saved: 'news' }).saved).toBeUndefined()
    expect(validate({ saved: 'nonsense' }).saved).toBeUndefined()
  })
})
