import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { StoryMarker } from '@/components/StoryMarker'

import { NewsFeedEntry } from '../NewsFeedEntry'
import { NewsGroup } from '../NewsGroup'
import { useNewsList } from './useNewsList'
import { NewsList } from '.'

vi.mock('./useNewsList', () => ({
  useNewsList: vi.fn(),
}))

vi.mock('../NewsFeedEntry', () => ({
  NewsFeedEntry: vi.fn(() => null),
}))

vi.mock('../NewsGroup', () => ({
  NewsGroup: vi.fn(() => null),
}))

vi.mock('@/components/StoryMarker', () => ({
  StoryMarker: vi.fn(() => null),
}))

const useNewsListMock = vi.mocked(useNewsList)
const NewsFeedEntryMock = vi.mocked(NewsFeedEntry)
const NewsGroupMock = vi.mocked(NewsGroup)
const StoryMarkerMock = vi.mocked(StoryMarker)

const STORY = {
  id: 'story-1',
  title: 'Lisbon transit strike',
  update_count: 3,
  earlier_updates: [
    { id: 'u0', headline: 'Strike called', date: '2026-08-01T09:00:00Z' },
  ],
}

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
}

const group = {
  id: 'g1',
  type: 'group' as const,
  title: 'EU offers Canada associate membership',
  tag: { id: 't1', title: 'World', category: { id: 'c1', name: 'World' } },
  entries: [
    {
      id: '2',
      title: 'EU chief backs plan for Canada',
      url: 'https://example.com/2',
      date: '2026-08-03T11:00:00Z',
      external_id: null,
      news_feed: { id: 's2', name: 'AP' },
      is_paywalled: false,
      tag: null,
    },
  ],
}

describe('NewsList', () => {
  beforeEach(() => {
    useNewsListMock.mockReset()
    NewsFeedEntryMock.mockClear()
    NewsGroupMock.mockClear()
    StoryMarkerMock.mockClear()
  })

  it('marks an item that is part of a bigger story, linked to it', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [
        { ...entry, story: STORY },
        { ...group, story: STORY },
      ],
    })

    render(<NewsList />)

    expect(StoryMarkerMock).toHaveBeenCalledTimes(2)
    expect(StoryMarkerMock.mock.calls[0][0]).toEqual({
      storyId: 'story-1',
      title: 'Lisbon transit strike',
      updateCount: 3,
      earlierUpdates: STORY.earlier_updates,
    })
  })

  it('shows no marker for a single-update story', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [{ ...entry, story: null }, group],
    })

    render(<NewsList />)

    expect(StoryMarkerMock).not.toHaveBeenCalled()
  })

  it('renders a loading message and spinner while news are being fetched for the first time', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [],
      isLoading: true,
    })

    render(<NewsList />)

    expect(screen.getByText('Loading news…')).toBeInTheDocument()
    expect(screen.getByRole('status', { name: 'Loading' })).toBeInTheDocument()
  })

  it('renders an error message when the request fails', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [],
      isError: true,
    })

    render(<NewsList />)

    expect(screen.getByText('Failed to load news.')).toBeInTheDocument()
  })

  it('renders an empty state when there is no news', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [],
    })

    render(<NewsList />)

    expect(screen.getByText('No news to show.')).toBeInTheDocument()
  })

  it('renders a NewsFeedEntry for each standalone entry', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [entry],
    })

    render(<NewsList />)

    expect(screen.getAllByRole('listitem')).toHaveLength(1)
    expect(NewsFeedEntryMock.mock.calls.map(([props]) => props)).toEqual([
      { entry, source: 'feed' },
    ])
  })

  it('renders multiple entries as separate list items, in feed order', () => {
    const secondEntry = { ...entry, id: '2', title: 'Second story' }
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [entry, secondEntry],
    })

    render(<NewsList />)

    expect(screen.getAllByRole('listitem')).toHaveLength(2)
    expect(NewsFeedEntryMock.mock.calls.map(([props]) => props)).toEqual([
      { entry, source: 'feed' },
      { entry: secondEntry, source: 'feed' },
    ])
  })

  it('renders a NewsGroup for each group item', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [group],
    })

    render(<NewsList />)

    expect(screen.getAllByRole('listitem')).toHaveLength(1)
    expect(NewsGroupMock.mock.calls.map(([props]) => props)).toEqual([
      { group, source: 'feed' },
    ])
  })

  it('renders standalone entries and groups together, preserving feed order', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [group, entry],
    })

    render(<NewsList />)

    expect(screen.getAllByRole('listitem')).toHaveLength(2)
    expect(NewsGroupMock.mock.calls.map(([props]) => props)).toEqual([
      { group, source: 'feed' },
    ])
    expect(NewsFeedEntryMock.mock.calls.map(([props]) => props)).toEqual([
      { entry, source: 'feed' },
    ])
  })

  it('renders a spinner at the bottom of the list while fetching the next page', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [entry],
      hasNextPage: true,
      isFetchingNextPage: true,
    })

    render(<NewsList />)

    expect(screen.getByRole('status', { name: 'Loading' })).toBeInTheDocument()
  })

  it('does not render a bottom spinner while waiting for the user to scroll further, before a next page fetch has started', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [entry],
      hasNextPage: true,
      isFetchingNextPage: false,
    })

    render(<NewsList />)

    expect(
      screen.queryByRole('status', { name: 'Loading' }),
    ).not.toBeInTheDocument()
  })

  it('does not render a bottom spinner once there is no next page', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [entry],
      hasNextPage: false,
      isFetchingNextPage: false,
    })

    render(<NewsList />)

    expect(
      screen.queryByRole('status', { name: 'Loading' }),
    ).not.toBeInTheDocument()
  })

  it('renders a refreshing loader above the existing list during a background refetch', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [entry],
      isRefetching: true,
    })

    render(<NewsList />)

    expect(screen.getByText('Refreshing news…')).toBeInTheDocument()
    expect(screen.getByRole('status', { name: 'Loading' })).toBeInTheDocument()
    // The list stays on screen; it is not swapped for the full-page loader.
    expect(screen.getAllByRole('listitem')).toHaveLength(1)
    expect(screen.queryByText('Loading news…')).not.toBeInTheDocument()
  })

  it('renders the refreshing loader above the empty state during a background refetch', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [],
      isRefetching: true,
    })

    render(<NewsList />)

    expect(screen.getByText('Refreshing news…')).toBeInTheDocument()
    expect(screen.getByText('No news to show.')).toBeInTheDocument()
  })

  it('does not render the refreshing loader when no refetch is in flight', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [entry],
    })

    render(<NewsList />)

    expect(screen.queryByText('Refreshing news…')).not.toBeInTheDocument()
  })

  it('marks breaking items with a red rule and passes the flag to the entry', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [{ ...entry, is_breaking: true }, group],
    })

    render(<NewsList />)

    const [breaking, ordinary] = screen.getAllByRole('listitem')
    expect(breaking).toHaveAttribute('data-breaking', 'true')
    expect(breaking).toHaveClass('shadow-[inset_3px_0_0_#ef4444]')
    expect(ordinary).not.toHaveAttribute('data-breaking')
    expect(ordinary).not.toHaveClass('shadow-[inset_3px_0_0_#ef4444]')
    expect(NewsFeedEntryMock.mock.calls[0][0]).toMatchObject({
      isBreaking: true,
    })
  })
})
