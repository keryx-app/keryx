import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useNewsFeedStatsTable } from './useNewsFeedStatsTable'
import { NewsFeedStatsTable } from '.'

vi.mock('./useNewsFeedStatsTable', () => ({
  useNewsFeedStatsTable: vi.fn(),
}))

const useNewsFeedStatsTableMock = vi.mocked(useNewsFeedStatsTable)

const baseState = {
  newsFeeds: [],
  isLoading: false,
  isError: false,
  sortBy: null,
  sortDir: 'asc' as const,
  toggleSort: vi.fn(),
}

describe('NewsFeedStatsTable', () => {
  beforeEach(() => {
    useNewsFeedStatsTableMock.mockReset()
    baseState.toggleSort.mockReset()
  })

  it('renders a loading message while news feeds are being fetched', () => {
    useNewsFeedStatsTableMock.mockReturnValue({
      ...baseState,
      isLoading: true,
    })

    render(<NewsFeedStatsTable />)

    expect(screen.getByText('Loading news feeds…')).toBeInTheDocument()
  })

  it('renders an error message when the request fails', () => {
    useNewsFeedStatsTableMock.mockReturnValue({
      ...baseState,
      isError: true,
    })

    render(<NewsFeedStatsTable />)

    expect(screen.getByText('Failed to load news feeds.')).toBeInTheDocument()
  })

  it('renders an empty state when there are no news feeds', () => {
    useNewsFeedStatsTableMock.mockReturnValue({ ...baseState })

    render(<NewsFeedStatsTable />)

    expect(screen.getByText('No news feeds configured.')).toBeInTheDocument()
  })

  it('renders each news feed as a table row with its stats', () => {
    useNewsFeedStatsTableMock.mockReturnValue({
      ...baseState,
      newsFeeds: [
        {
          id: 's1',
          name: 'Reuters',
          feed_url: 'https://reuters.example/feed',
          feed_type: 'rss',
          stats: { total_ingested: 120, ingested_last_24h: 8 },
        },
      ],
    })

    render(<NewsFeedStatsTable />)

    expect(screen.getByText('Reuters')).toBeInTheDocument()
    expect(screen.getByText('https://reuters.example/feed')).toBeInTheDocument()
    expect(screen.getByText('rss')).toBeInTheDocument()
    expect(screen.getByText('120')).toBeInTheDocument()
    expect(screen.getByText('8')).toBeInTheDocument()
  })

  it('renders multiple news feeds as separate rows', () => {
    useNewsFeedStatsTableMock.mockReturnValue({
      ...baseState,
      newsFeeds: [
        {
          id: 's1',
          name: 'Reuters',
          feed_url: 'https://reuters.example/feed',
          feed_type: 'rss',
          stats: { total_ingested: 120, ingested_last_24h: 8 },
        },
        {
          id: 's2',
          name: 'AP',
          feed_url: 'https://ap.example/feed',
          feed_type: 'rss',
          stats: { total_ingested: 60, ingested_last_24h: 2 },
        },
      ],
    })

    render(<NewsFeedStatsTable />)

    expect(screen.getAllByRole('row')).toHaveLength(3)
  })

  it('marks the Total ingested header as unsorted by default', () => {
    useNewsFeedStatsTableMock.mockReturnValue({
      ...baseState,
      newsFeeds: [
        {
          id: 's1',
          name: 'Reuters',
          feed_url: 'https://reuters.example/feed',
          feed_type: 'rss',
          stats: { total_ingested: 120, ingested_last_24h: 8 },
        },
      ],
    })

    render(<NewsFeedStatsTable />)

    expect(
      screen.getByRole('columnheader', { name: 'Total ingested' }),
    ).toHaveAttribute('aria-sort', 'none')
  })

  it('marks the active sort column with its direction', () => {
    useNewsFeedStatsTableMock.mockReturnValue({
      ...baseState,
      sortBy: 'ingested_last_24h',
      sortDir: 'desc',
      newsFeeds: [
        {
          id: 's1',
          name: 'Reuters',
          feed_url: 'https://reuters.example/feed',
          feed_type: 'rss',
          stats: { total_ingested: 120, ingested_last_24h: 8 },
        },
      ],
    })

    render(<NewsFeedStatsTable />)

    expect(
      screen.getByRole('columnheader', { name: 'Ingested last 24h' }),
    ).toHaveAttribute('aria-sort', 'descending')
  })

  it('calls toggleSort with the clicked field', () => {
    useNewsFeedStatsTableMock.mockReturnValue({
      ...baseState,
      newsFeeds: [
        {
          id: 's1',
          name: 'Reuters',
          feed_url: 'https://reuters.example/feed',
          feed_type: 'rss',
          stats: { total_ingested: 120, ingested_last_24h: 8 },
        },
      ],
    })

    render(<NewsFeedStatsTable />)

    fireEvent.click(screen.getByRole('button', { name: 'Total ingested' }))

    expect(baseState.toggleSort).toHaveBeenCalledWith('total_ingested')
  })
})
