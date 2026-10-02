import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useBookmarkedNews } from '../../hooks/useBookmarkedNews'
import { BookmarkedNewsList } from '../BookmarkedNewsList'
import { NewsList } from '../NewsList'
import { SummaryCard } from '../SummaryCard'
import { TagPills } from '../TagPills'
import { NewsTabs } from '.'

vi.mock('../../hooks/useBookmarkedNews', () => ({
  useBookmarkedNews: vi.fn(),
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

describe('NewsTabs', () => {
  beforeEach(() => {
    useBookmarkedNewsMock.mockReset()
    NewsListMock.mockClear()
    BookmarkedNewsListMock.mockClear()
    SummaryCardMock.mockClear()
    TagPillsMock.mockClear()
    useBookmarkedNewsMock.mockReturnValue(bookmarkedNewsState())
  })

  it('renders both tab triggers', () => {
    render(<NewsTabs />)

    expect(screen.getByRole('tab', { name: 'Recent news' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /^Bookmarked/ })).toBeInTheDocument()
  })

  it('shows the Recent news panel by default', () => {
    render(<NewsTabs />)

    expect(screen.getByText('Summary card')).toBeInTheDocument()
    expect(screen.getByText('Tag pills')).toBeInTheDocument()
    expect(screen.getByText('Recent list')).toBeInTheDocument()
    expect(screen.queryByText('Bookmarked list')).not.toBeInTheDocument()
  })

  it('does not render the summary card or tag pills on the Bookmarked panel', async () => {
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
})
