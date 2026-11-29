import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useBookmarkedNews } from '../../hooks/useBookmarkedNews'
import { BookmarkedNewsList } from '../BookmarkedNewsList'
import { NewsList } from '../NewsList'
import { TagPills } from '../TagPills'
import { NewsTabs } from '.'

vi.mock('./useNewsTabs', async () => {
  const { useState } = await import('react')
  return {
    useNewsTabs: ({ hasTopStories }: { hasTopStories: boolean }) => {
      const [tab, setTab] = useState<string | undefined>()
      const [saved, setSaved] = useState('news')
      return {
        activeTab: tab ?? (hasTopStories ? 'top' : 'recent'),
        selectTab: setTab,
        savedTab: saved,
        selectSavedTab: setSaved,
      }
    },
  }
})

vi.mock('../../hooks/useBookmarkedNews', () => ({
  useBookmarkedNews: vi.fn(),
}))

vi.mock('../NewsList', () => ({
  NewsList: vi.fn(() => <div>Recent list</div>),
}))

vi.mock('../BookmarkedNewsList', () => ({
  BookmarkedNewsList: vi.fn(() => <div>Bookmarked list</div>),
}))

vi.mock('../TagPills', () => ({
  TagPills: vi.fn(() => <div>Tag pills</div>),
}))

const useBookmarkedNewsMock = vi.mocked(useBookmarkedNews)
const NewsListMock = vi.mocked(NewsList)
const BookmarkedNewsListMock = vi.mocked(BookmarkedNewsList)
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
    TagPillsMock.mockClear()
    useBookmarkedNewsMock.mockReturnValue(bookmarkedNewsState())
  })

  it('renders the Bookmarked tab trigger and no Summary tab', () => {
    render(<NewsTabs />)

    expect(screen.getByRole('tab', { name: 'Bookmarked' })).toBeInTheDocument()
    expect(
      screen.queryByRole('tab', { name: /^Summary/ }),
    ).not.toBeInTheDocument()
  })

  it('shows the All news panel by default', () => {
    render(<NewsTabs />)

    expect(screen.getByText('Tag pills')).toBeInTheDocument()
    expect(screen.getByText('Recent list')).toBeInTheDocument()
    expect(screen.queryByText('Bookmarked list')).not.toBeInTheDocument()
  })

  it('does not render tag pills on the Bookmarked panel', async () => {
    render(<NewsTabs />)

    await userEvent.click(screen.getByRole('tab', { name: /^Bookmarked/ }))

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

  it('labels the feed tab All news', () => {
    render(<NewsTabs />)
    expect(screen.getByRole('tab', { name: 'All news' })).toBeInTheDocument()
  })

  it('has no Top stories tab when no panel is given', () => {
    render(<NewsTabs />)

    expect(
      screen.queryByRole('tab', { name: 'Top stories' }),
    ).not.toBeInTheDocument()
  })

  it('has no Briefing tab', () => {
    render(<NewsTabs topStoriesPanel={<p>Top stories panel</p>} />)

    expect(
      screen.queryByRole('tab', { name: /Briefing/ }),
    ).not.toBeInTheDocument()
  })

  it('orders the tabs Top stories, All news, Bookmarked', () => {
    render(<NewsTabs topStoriesPanel={<p>Top stories panel</p>} />)

    expect(
      screen.getAllByRole('tab').map((tab) => tab.textContent.trim()),
    ).toEqual(['Top stories', 'All news', 'Bookmarked'])
  })

  it('shows the Top stories panel by default when given', () => {
    render(<NewsTabs topStoriesPanel={<p>Top stories panel</p>} />)

    expect(screen.getByText('Top stories panel')).toBeInTheDocument()
    expect(screen.queryByText('Recent list')).not.toBeInTheDocument()
  })

  it('switches from Top stories to All news', async () => {
    render(<NewsTabs topStoriesPanel={<p>Top stories panel</p>} />)

    await userEvent.click(screen.getByRole('tab', { name: 'All news' }))

    expect(screen.getByText('Recent list')).toBeInTheDocument()
    expect(screen.queryByText('Top stories panel')).not.toBeInTheDocument()
  })

  describe('with a saved stories panel', () => {
    const renderWithStories = (count = 0) =>
      render(
        <NewsTabs
          bookmarkedStoriesPanel={<div>Saved stories list</div>}
          bookmarkedStoriesCount={count}
        />,
      )

    it('counts saved news and stories together on the Bookmarked badge', () => {
      useBookmarkedNewsMock.mockReturnValue(bookmarkedNewsState({ total: 3 }))

      renderWithStories(2)

      expect(
        screen.getByRole('tab', { name: 'Bookmarked 5' }),
      ).toBeInTheDocument()
    })

    it('splits Bookmarked into News and Stories, News first', async () => {
      useBookmarkedNewsMock.mockReturnValue(bookmarkedNewsState({ total: 3 }))
      renderWithStories(2)

      await userEvent.click(screen.getByRole('tab', { name: /^Bookmarked/ }))

      const subTabs = within(
        screen.getByRole('tablist', { name: 'Bookmarked' }),
      ).getAllByRole('tab')
      expect(subTabs.map((t) => t.textContent)).toEqual(['News 3', 'Stories 2'])
      expect(screen.getByText('Bookmarked list')).toBeInTheDocument()
    })

    it('shows the saved stories under the Stories sub-tab', async () => {
      renderWithStories()

      await userEvent.click(screen.getByRole('tab', { name: /^Bookmarked/ }))
      await userEvent.click(screen.getByRole('tab', { name: /^Stories/ }))

      expect(screen.getByText('Saved stories list')).toBeInTheDocument()
    })

    it('has no sub-tabs without a saved stories panel', async () => {
      render(<NewsTabs />)

      await userEvent.click(screen.getByRole('tab', { name: /^Bookmarked/ }))

      expect(
        screen.queryByRole('tablist', { name: 'Bookmarked' }),
      ).not.toBeInTheDocument()
      expect(screen.getByText('Bookmarked list')).toBeInTheDocument()
    })
  })
})
