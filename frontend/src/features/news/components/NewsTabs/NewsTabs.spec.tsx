import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useBookmarkedNews } from '../../hooks/useBookmarkedNews'
import { useLatestSummary } from '../../hooks/useLatestSummary'
import { BookmarkedNewsList } from '../BookmarkedNewsList'
import { NewsList } from '../NewsList'
import { SummaryCard } from '../SummaryCard'
import { TagPills } from '../TagPills'
import { NewsTabs } from '.'

vi.mock('./useNewsTabs', async () => {
  const { useState } = await import('react')
  return {
    useNewsTabs: ({ hasBriefing }: { hasBriefing: boolean }) => {
      const [tab, setTab] = useState<string | undefined>()
      return {
        activeTab: tab ?? (hasBriefing ? 'briefing' : 'recent'),
        selectTab: setTab,
      }
    },
  }
})

vi.mock('../../hooks/useBookmarkedNews', () => ({
  useBookmarkedNews: vi.fn(),
}))

vi.mock('../../hooks/useLatestSummary', () => ({
  useLatestSummary: vi.fn(),
}))

vi.mock('../NewsList', () => ({
  NewsList: vi.fn(() => <div>Recent list</div>),
}))

vi.mock('../BookmarkedNewsList', () => ({
  BookmarkedNewsList: vi.fn(() => <div>Bookmarked list</div>),
}))

vi.mock('../SummaryCard', () => ({
  SummaryCard: vi.fn(() => <div>Summary card</div>),
}))

vi.mock('../TagPills', () => ({
  TagPills: vi.fn(() => <div>Tag pills</div>),
}))

const useBookmarkedNewsMock = vi.mocked(useBookmarkedNews)
const NewsListMock = vi.mocked(NewsList)
const BookmarkedNewsListMock = vi.mocked(BookmarkedNewsList)
const SummaryCardMock = vi.mocked(SummaryCard)
const TagPillsMock = vi.mocked(TagPills)
const useLatestSummaryMock = vi.mocked(useLatestSummary)

const bookmarkedNewsState = (overrides = {}) => ({
  news: [],
  total: 0,
  isLoading: false,
  isFetching: false,
  isFetchingNextPage: false,
  isError: false,
  hasNextPage: false,
  fetchNextPage: vi.fn(),
  ...overrides,
})

const latestSummaryState = (summaryOverrides?: Record<string, unknown>) => ({
  summary: summaryOverrides
    ? {
        id: 's1',
        status: 'completed' as const,
        window_start: '2026-09-20T00:00:00Z',
        window_end: '2026-09-20T12:00:00Z',
        error: null,
        created_at: '2026-09-20T12:00:00Z',
        completed_at: '2026-09-20T12:00:00Z',
        topics: [],
        is_stale: false,
        stale_reasons: [],
        ...summaryOverrides,
      }
    : null,
  quota: null,
  isLoading: false,
  isError: false,
})

describe('NewsTabs', () => {
  beforeEach(() => {
    useBookmarkedNewsMock.mockReset()
    NewsListMock.mockClear()
    BookmarkedNewsListMock.mockClear()
    SummaryCardMock.mockClear()
    TagPillsMock.mockClear()
    useBookmarkedNewsMock.mockReturnValue(bookmarkedNewsState())
    useLatestSummaryMock.mockReset()
    useLatestSummaryMock.mockReturnValue(latestSummaryState())
  })

  it('renders the Bookmarked and Summary tab triggers', () => {
    render(<NewsTabs />)

    expect(screen.getByRole('tab', { name: /^Bookmarked/ })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Summary' })).toBeInTheDocument()
  })

  it('shows the All news panel by default, without the summary card', () => {
    render(<NewsTabs />)

    expect(screen.getByText('Tag pills')).toBeInTheDocument()
    expect(screen.getByText('Recent list')).toBeInTheDocument()
    expect(screen.queryByText('Summary card')).not.toBeInTheDocument()
    expect(screen.queryByText('Bookmarked list')).not.toBeInTheDocument()
  })

  it('does not render tag pills on the Bookmarked panel', async () => {
    render(<NewsTabs />)

    await userEvent.click(screen.getByRole('tab', { name: /^Bookmarked/ }))

    expect(screen.queryByText('Summary card')).not.toBeInTheDocument()
    expect(screen.queryByText('Tag pills')).not.toBeInTheDocument()
  })

  it('shows the bookmark count badge when there are bookmarks', () => {
    useBookmarkedNewsMock.mockReturnValue(bookmarkedNewsState({ total: 3 }))

    render(<NewsTabs />)

    expect(
      screen.getByRole('tab', { name: 'Bookmarked 3' }),
    ).toBeInTheDocument()
  })

  it('hides the badge when there are no bookmarks', () => {
    render(<NewsTabs />)

    expect(screen.getByRole('tab', { name: 'Bookmarked' })).toBeInTheDocument()
  })

  it('switches to the Bookmarked panel when its tab is clicked', async () => {
    render(<NewsTabs />)

    await userEvent.click(screen.getByRole('tab', { name: /^Bookmarked/ }))

    expect(screen.getByText('Bookmarked list')).toBeInTheDocument()
    expect(screen.queryByText('Recent list')).not.toBeInTheDocument()
  })

  it('shows only the summary card on the Summary panel', async () => {
    render(<NewsTabs />)

    await userEvent.click(screen.getByRole('tab', { name: 'Summary' }))

    expect(screen.getByText('Summary card')).toBeInTheDocument()
    expect(screen.queryByText('Tag pills')).not.toBeInTheDocument()
    expect(screen.queryByText('Recent list')).not.toBeInTheDocument()
  })

  it('marks the Summary tab as out of date when the summary is stale', () => {
    useLatestSummaryMock.mockReturnValue(
      latestSummaryState({ is_stale: true, stale_reasons: ['age'] }),
    )

    render(<NewsTabs />)

    expect(
      screen.getByRole('tab', { name: 'Summary (out of date)' }),
    ).toBeInTheDocument()
  })

  it('does not mark the Summary tab when the summary is fresh', () => {
    useLatestSummaryMock.mockReturnValue(latestSummaryState({}))

    render(<NewsTabs />)

    expect(screen.getByRole('tab', { name: 'Summary' })).toBeInTheDocument()
  })

  it('does not mark the Summary tab while a summary is pending', () => {
    useLatestSummaryMock.mockReturnValue(
      latestSummaryState({ status: 'pending', is_stale: true }),
    )

    render(<NewsTabs />)

    expect(screen.getByRole('tab', { name: 'Summary' })).toBeInTheDocument()
  })

  it('has no Briefing tab when no briefing panel is given', () => {
    render(<NewsTabs />)

    expect(
      screen.queryByRole('tab', { name: 'Briefing' }),
    ).not.toBeInTheDocument()
  })

  it('puts a Briefing tab first and shows its panel by default when given', () => {
    render(<NewsTabs briefingPanel={<div>Briefing panel</div>} />)

    const tabs = screen.getAllByRole('tab')
    expect(tabs[0]).toHaveAccessibleName('Briefing')
    expect(screen.getByText('Briefing panel')).toBeInTheDocument()
    expect(screen.queryByText('Recent list')).not.toBeInTheDocument()
  })

  it('switches from the Briefing panel to All news', async () => {
    render(<NewsTabs briefingPanel={<div>Briefing panel</div>} />)

    await userEvent.click(screen.getByRole('tab', { name: 'All news' }))

    expect(screen.getByText('Recent list')).toBeInTheDocument()
    expect(screen.queryByText('Briefing panel')).not.toBeInTheDocument()
  })

  it('labels the feed tab All news', () => {
    render(<NewsTabs />)
    expect(screen.getByRole('tab', { name: 'All news' })).toBeInTheDocument()
  })

  it('shows the new-stories badge on the Briefing tab', () => {
    render(<NewsTabs briefingPanel={<p>Briefing</p>} briefingBadge={3} />)
    expect(screen.getByRole('tab', { name: 'Briefing 3' })).toBeInTheDocument()
  })

  it('shows no badge when nothing new is waiting', () => {
    render(<NewsTabs briefingPanel={<p>Briefing</p>} briefingBadge={0} />)
    expect(screen.getByRole('tab', { name: 'Briefing' })).toBeInTheDocument()
  })

  it('lets the tab row scroll sideways at phone width', () => {
    render(<NewsTabs briefingPanel={<p>Briefing</p>} />)
    expect(screen.getByRole('tablist')).toHaveClass('overflow-x-auto')
  })
})
