import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useNewsSourceStatsTable } from './useNewsSourceStatsTable'
import { NewsSourceStatsTable } from '.'

vi.mock('./useNewsSourceStatsTable', () => ({
  useNewsSourceStatsTable: vi.fn(),
}))

const useNewsSourceStatsTableMock = vi.mocked(useNewsSourceStatsTable)

const baseState = {
  newsSources: [],
  isLoading: false,
  isError: false,
  sortBy: null,
  sortDir: 'asc' as const,
  toggleSort: vi.fn(),
}

describe('NewsSourceStatsTable', () => {
  beforeEach(() => {
    useNewsSourceStatsTableMock.mockReset()
    baseState.toggleSort.mockReset()
  })

  it('renders a loading message while news sources are being fetched', () => {
    useNewsSourceStatsTableMock.mockReturnValue({
      ...baseState,
      isLoading: true,
    })

    render(<NewsSourceStatsTable />)

    expect(screen.getByText('Loading news sources…')).toBeInTheDocument()
  })

  it('renders an error message when the request fails', () => {
    useNewsSourceStatsTableMock.mockReturnValue({
      ...baseState,
      isError: true,
    })

    render(<NewsSourceStatsTable />)

    expect(screen.getByText('Failed to load news sources.')).toBeInTheDocument()
  })

  it('renders an empty state when there are no news sources', () => {
    useNewsSourceStatsTableMock.mockReturnValue({ ...baseState })

    render(<NewsSourceStatsTable />)

    expect(screen.getByText('No news sources configured.')).toBeInTheDocument()
  })

  it('renders each news source as a table row with its stats', () => {
    useNewsSourceStatsTableMock.mockReturnValue({
      ...baseState,
      newsSources: [
        {
          id: 's1',
          name: 'Reuters',
          feed_url: 'https://reuters.example/feed',
          feed_type: 'rss',
          stats: { total_ingested: 120, ingested_last_24h: 8 },
        },
      ],
    })

    render(<NewsSourceStatsTable />)

    expect(screen.getByText('Reuters')).toBeInTheDocument()
    expect(screen.getByText('https://reuters.example/feed')).toBeInTheDocument()
    expect(screen.getByText('rss')).toBeInTheDocument()
    expect(screen.getByText('120')).toBeInTheDocument()
    expect(screen.getByText('8')).toBeInTheDocument()
  })

  it('renders multiple news sources as separate rows', () => {
    useNewsSourceStatsTableMock.mockReturnValue({
      ...baseState,
      newsSources: [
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

    render(<NewsSourceStatsTable />)

    expect(screen.getAllByRole('row')).toHaveLength(3)
  })

  it('marks the Total ingested header as unsorted by default', () => {
    useNewsSourceStatsTableMock.mockReturnValue({
      ...baseState,
      newsSources: [
        {
          id: 's1',
          name: 'Reuters',
          feed_url: 'https://reuters.example/feed',
          feed_type: 'rss',
          stats: { total_ingested: 120, ingested_last_24h: 8 },
        },
      ],
    })

    render(<NewsSourceStatsTable />)

    expect(
      screen.getByRole('columnheader', { name: 'Total ingested' }),
    ).toHaveAttribute('aria-sort', 'none')
  })

  it('marks the active sort column with its direction', () => {
    useNewsSourceStatsTableMock.mockReturnValue({
      ...baseState,
      sortBy: 'ingested_last_24h',
      sortDir: 'desc',
      newsSources: [
        {
          id: 's1',
          name: 'Reuters',
          feed_url: 'https://reuters.example/feed',
          feed_type: 'rss',
          stats: { total_ingested: 120, ingested_last_24h: 8 },
        },
      ],
    })

    render(<NewsSourceStatsTable />)

    expect(
      screen.getByRole('columnheader', { name: 'Ingested last 24h' }),
    ).toHaveAttribute('aria-sort', 'descending')
  })

  it('calls toggleSort with the clicked field', () => {
    useNewsSourceStatsTableMock.mockReturnValue({
      ...baseState,
      newsSources: [
        {
          id: 's1',
          name: 'Reuters',
          feed_url: 'https://reuters.example/feed',
          feed_type: 'rss',
          stats: { total_ingested: 120, ingested_last_24h: 8 },
        },
      ],
    })

    render(<NewsSourceStatsTable />)

    fireEvent.click(screen.getByRole('button', { name: 'Total ingested' }))

    expect(baseState.toggleSort).toHaveBeenCalledWith('total_ingested')
  })
})
