import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { NewsFeedEntry } from '../NewsFeedEntry'
import { useBookmarkedNewsList } from './useBookmarkedNewsList'
import { BookmarkedNewsList } from '.'

vi.mock('./useBookmarkedNewsList', () => ({
  useBookmarkedNewsList: vi.fn(),
}))

vi.mock('../NewsFeedEntry', () => ({
  NewsFeedEntry: vi.fn(() => null),
}))

const useBookmarkedNewsListMock = vi.mocked(useBookmarkedNewsList)
const NewsFeedEntryMock = vi.mocked(NewsFeedEntry)

const baseState = {
  isLoading: false,
  isRefetching: false,
  isFetchingNextPage: false,
  isError: false,
  hasNextPage: false,
  sentinelRef: { current: null },
}

const entry = {
  id: '1',
  type: 'entry' as const,
  title: 'Breaking news',
  url: 'https://example.com/1',
  date: '2026-08-03T12:00:00Z',
  external_id: null,
  news_feed: { id: 's1', name: 'Reuters' },
  is_paywalled: false,
  tag: null,
  bookmarked: true,
}

describe('BookmarkedNewsList', () => {
  beforeEach(() => {
    useBookmarkedNewsListMock.mockReset()
    NewsFeedEntryMock.mockClear()
  })

  it('renders a loading message and spinner while bookmarks are being fetched for the first time', () => {
    useBookmarkedNewsListMock.mockReturnValue({
      ...baseState,
      news: [],
      isLoading: true,
    })

    render(<BookmarkedNewsList />)

    expect(screen.getByText('Loading bookmarks…')).toBeInTheDocument()
    expect(screen.getByRole('status', { name: 'Loading' })).toBeInTheDocument()
  })

  it('renders an error message when the request fails', () => {
    useBookmarkedNewsListMock.mockReturnValue({
      ...baseState,
      news: [],
      isError: true,
    })

    render(<BookmarkedNewsList />)

    expect(screen.getByText('Failed to load bookmarks.')).toBeInTheDocument()
  })

  it('renders an empty state when there are no bookmarks', () => {
    useBookmarkedNewsListMock.mockReturnValue({
      ...baseState,
      news: [],
    })

    render(<BookmarkedNewsList />)

    expect(screen.getByText('No bookmarked news yet.')).toBeInTheDocument()
  })

  it('renders a NewsFeedEntry for each bookmarked entry', () => {
    useBookmarkedNewsListMock.mockReturnValue({
      ...baseState,
      news: [entry],
    })

    render(<BookmarkedNewsList />)

    expect(screen.getAllByRole('listitem')).toHaveLength(1)
    expect(NewsFeedEntryMock.mock.calls.map(([props]) => props)).toEqual([
      { entry },
    ])
  })

  it('renders a spinner at the bottom of the list while fetching the next page', () => {
    useBookmarkedNewsListMock.mockReturnValue({
      ...baseState,
      news: [entry],
      hasNextPage: true,
      isFetchingNextPage: true,
    })

    render(<BookmarkedNewsList />)

    expect(screen.getByRole('status', { name: 'Loading' })).toBeInTheDocument()
  })

  it('renders a refreshing loader above the existing bookmarks during a background refetch', () => {
    useBookmarkedNewsListMock.mockReturnValue({
      ...baseState,
      news: [entry],
      isRefetching: true,
    })

    render(<BookmarkedNewsList />)

    expect(screen.getByText('Refreshing bookmarks…')).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent(
      'Refreshing bookmarks…',
    )
    expect(screen.getAllByRole('listitem')).toHaveLength(1)
    expect(screen.queryByText('Loading bookmarks…')).not.toBeInTheDocument()
  })

  it('renders the refreshing loader above the empty state during a background refetch', () => {
    useBookmarkedNewsListMock.mockReturnValue({
      ...baseState,
      news: [],
      isRefetching: true,
    })

    render(<BookmarkedNewsList />)

    expect(screen.getByText('Refreshing bookmarks…')).toBeInTheDocument()
    expect(screen.getByText('No bookmarked news yet.')).toBeInTheDocument()
  })

  it('does not render the refreshing loader when no refetch is in flight', () => {
    useBookmarkedNewsListMock.mockReturnValue({
      ...baseState,
      news: [entry],
    })

    render(<BookmarkedNewsList />)

    expect(screen.queryByText('Refreshing bookmarks…')).not.toBeInTheDocument()
  })
})
