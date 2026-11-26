import { render, screen } from '@testing-library/react'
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

  it('reports clicks on the Briefing tab, even when it is already active', async () => {
    const onBriefingTabClick = vi.fn()
    render(
      <NewsTabs
        briefingPanel={<p>Briefing</p>}
        briefingBadge={3}
        onBriefingTabClick={onBriefingTabClick}
      />,
    )

    await userEvent.click(screen.getByRole('tab', { name: /^Briefing/ }))
    expect(onBriefingTabClick).toHaveBeenCalledTimes(1)

    await userEvent.click(screen.getByRole('tab', { name: 'All news' }))
    await userEvent.click(screen.getByRole('tab', { name: /^Briefing/ }))
    expect(onBriefingTabClick).toHaveBeenCalledTimes(2)
  })

  it('has no Top stories tab when no panel is given', () => {
    render(<NewsTabs briefingPanel={<p>Briefing</p>} />)

    expect(
      screen.queryByRole('tab', { name: 'Top stories' }),
    ).not.toBeInTheDocument()
  })

  it('orders the tabs Briefing, Top stories, All news, Bookmarked', () => {
    render(
      <NewsTabs
        briefingPanel={<p>Briefing</p>}
        topStoriesPanel={<p>Top stories panel</p>}
      />,
    )

    expect(
      screen.getAllByRole('tab').map((tab) => tab.textContent.trim()),
    ).toEqual(['Briefing', 'Top stories', 'All news', 'Bookmarked'])
  })

  it('shows the Top stories panel when its tab is clicked', async () => {
    render(
      <NewsTabs
        briefingPanel={<p>Briefing panel</p>}
        topStoriesPanel={<p>Top stories panel</p>}
      />,
    )

    await userEvent.click(screen.getByRole('tab', { name: 'Top stories' }))

    expect(screen.getByText('Top stories panel')).toBeInTheDocument()
    expect(screen.queryByText('Briefing panel')).not.toBeInTheDocument()
  })
})
