import { render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { NewsVoteButtons } from '../NewsVoteButtons'
import { useNewsList } from './useNewsList'
import { NewsList } from '.'

vi.mock('./useNewsList', () => ({
  useNewsList: vi.fn(),
}))

vi.mock('../NewsVoteButtons', () => ({
  NewsVoteButtons: vi.fn(() => null),
}))

const useNewsListMock = vi.mocked(useNewsList)
const NewsVoteButtonsMock = vi.mocked(NewsVoteButtons)

const NOW = new Date('2026-08-03T12:00:00Z')

const baseState = {
  isLoading: false,
  isFetchingNextPage: false,
  isError: false,
  hasNextPage: false,
  sentinelRef: { current: null },
}

describe('NewsList', () => {
  beforeEach(() => {
    useNewsListMock.mockReset()
    NewsVoteButtonsMock.mockClear()
    vi.useFakeTimers()
    vi.setSystemTime(NOW)
  })

  afterEach(() => {
    vi.useRealTimers()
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

  it('keeps the cached list on screen while it is being refetched in the background', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [
        {
          id: '1',
          type: 'entry',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: NOW.toISOString(),
          external_id: null,
          news_source: { id: 's1', name: 'Reuters' },
          tag: null,
        },
      ],
    })

    render(<NewsList />)

    expect(screen.getByText('Breaking news')).toBeInTheDocument()
    expect(screen.queryByText('Loading news…')).not.toBeInTheDocument()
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

  it('renders each news item as a title with its source and relative time', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [
        {
          id: '1',
          type: 'entry',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: new Date(NOW.getTime() - 22 * 60 * 1000).toISOString(),
          external_id: null,
          news_source: { id: 's1', name: 'Reuters' },
          tag: null,
        },
      ],
    })

    render(<NewsList />)

    expect(screen.getByRole('link', { name: 'Breaking news' })).toHaveAttribute(
      'href',
      'https://example.com/1',
    )
    expect(screen.getByText('Reuters').closest('p')).toHaveTextContent(
      'Reuters | 22 minutes ago',
    )
  })

  it('renders the tag as a badge between the source and the relative time when the entry has one', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [
        {
          id: '1',
          type: 'entry',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: new Date(NOW.getTime() - 22 * 60 * 1000).toISOString(),
          external_id: null,
          news_source: { id: 's1', name: 'Reuters' },
          tag: {
            id: 't1',
            title: 'Football',
            category: { id: 'c1', name: 'Sports' },
          },
        },
      ],
    })

    render(<NewsList />)

    expect(screen.getByText('Football')).toBeInTheDocument()
    expect(screen.getByText('Reuters').closest('p')).toHaveTextContent(
      'Reuters | Football | 22 minutes ago',
    )
  })

  it('renders multiple news items as separate list entries', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [
        {
          id: '1',
          type: 'entry',
          title: 'First story',
          url: 'https://example.com/1',
          date: new Date(NOW.getTime() - 60 * 60 * 1000).toISOString(),
          external_id: null,
          news_source: { id: 's1', name: 'Reuters' },
          tag: null,
        },
        {
          id: '2',
          type: 'entry',
          title: 'Second story',
          url: 'https://example.com/2',
          date: new Date(NOW.getTime() - 2 * 24 * 60 * 60 * 1000).toISOString(),
          external_id: null,
          news_source: { id: 's2', name: 'AP' },
          tag: null,
        },
      ],
    })

    render(<NewsList />)

    expect(screen.getAllByRole('listitem')).toHaveLength(2)
    expect(screen.getByText('Reuters').closest('p')).toHaveTextContent(
      'Reuters | 1 hour ago',
    )
    expect(screen.getByText('AP').closest('p')).toHaveTextContent(
      'AP | 2 days ago',
    )
  })

  it('renders a spinner at the bottom of the list while fetching the next page', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [
        {
          id: '1',
          type: 'entry',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: NOW.toISOString(),
          external_id: null,
          news_source: { id: 's1', name: 'Reuters' },
          tag: null,
        },
      ],
      hasNextPage: true,
      isFetchingNextPage: true,
    })

    render(<NewsList />)

    expect(screen.getByText('Breaking news')).toBeInTheDocument()
    expect(screen.getByRole('status', { name: 'Loading' })).toBeInTheDocument()
  })

  it('does not render a bottom spinner while waiting for the user to scroll further, before a next page fetch has started', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [
        {
          id: '1',
          type: 'entry',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: NOW.toISOString(),
          external_id: null,
          news_source: { id: 's1', name: 'Reuters' },
          tag: null,
        },
      ],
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
      news: [
        {
          id: '1',
          type: 'entry',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: NOW.toISOString(),
          external_id: null,
          news_source: { id: 's1', name: 'Reuters' },
          tag: null,
        },
      ],
      hasNextPage: false,
      isFetchingNextPage: false,
    })

    render(<NewsList />)

    expect(
      screen.queryByRole('status', { name: 'Loading' }),
    ).not.toBeInTheDocument()
  })

  it('renders vote buttons for each entry seeded with its current vote', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [
        {
          id: '1',
          type: 'entry',
          title: 'First story',
          url: 'https://example.com/1',
          date: NOW.toISOString(),
          external_id: null,
          news_source: { id: 's1', name: 'Reuters' },
          tag: null,
          vote: 'upvote',
        },
        {
          id: '2',
          type: 'entry',
          title: 'Second story',
          url: 'https://example.com/2',
          date: NOW.toISOString(),
          external_id: null,
          news_source: { id: 's2', name: 'AP' },
          tag: null,
          vote: null,
        },
      ],
    })

    render(<NewsList />)

    expect(NewsVoteButtonsMock.mock.calls.map(([props]) => props)).toEqual([
      { newsEntryId: '1', vote: 'upvote' },
      { newsEntryId: '2', vote: null },
    ])
  })

  it('skips group items, rendering only the standalone entries alongside them', () => {
    useNewsListMock.mockReturnValue({
      ...baseState,
      news: [
        {
          id: 'g1',
          type: 'group',
          title: 'EU offers Canada associate membership',
          tag: {
            id: 't1',
            title: 'World',
            category: { id: 'c1', name: 'World' },
          },
          entries: [
            {
              id: '1',
              title: 'EU chief backs plan for Canada',
              url: 'https://example.com/1',
              date: NOW.toISOString(),
              external_id: null,
              news_source: { id: 's1', name: 'Reuters' },
              tag: null,
            },
          ],
        },
        {
          id: '2',
          type: 'entry',
          title: 'Second story',
          url: 'https://example.com/2',
          date: NOW.toISOString(),
          external_id: null,
          news_source: { id: 's2', name: 'AP' },
          tag: null,
        },
      ],
    })

    render(<NewsList />)

    expect(screen.getAllByRole('listitem')).toHaveLength(1)
    expect(
      screen.queryByText('EU offers Canada associate membership'),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByText('EU chief backs plan for Canada'),
    ).not.toBeInTheDocument()
    expect(screen.getByText('Second story')).toBeInTheDocument()
  })
})
