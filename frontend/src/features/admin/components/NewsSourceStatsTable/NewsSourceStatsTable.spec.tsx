import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useNewsSourceStatsTable } from './useNewsSourceStatsTable'
import { NewsSourceStatsTable } from '.'

vi.mock('./useNewsSourceStatsTable', () => ({
  useNewsSourceStatsTable: vi.fn(),
}))

const useNewsSourceStatsTableMock = vi.mocked(useNewsSourceStatsTable)

describe('NewsSourceStatsTable', () => {
  beforeEach(() => {
    useNewsSourceStatsTableMock.mockReset()
  })

  it('renders a loading message while news sources are being fetched', () => {
    useNewsSourceStatsTableMock.mockReturnValue({
      newsSources: [],
      isLoading: true,
      isError: false,
    })

    render(<NewsSourceStatsTable />)

    expect(screen.getByText('Loading news sources…')).toBeInTheDocument()
  })

  it('renders an error message when the request fails', () => {
    useNewsSourceStatsTableMock.mockReturnValue({
      newsSources: [],
      isLoading: false,
      isError: true,
    })

    render(<NewsSourceStatsTable />)

    expect(screen.getByText('Failed to load news sources.')).toBeInTheDocument()
  })

  it('renders an empty state when there are no news sources', () => {
    useNewsSourceStatsTableMock.mockReturnValue({
      newsSources: [],
      isLoading: false,
      isError: false,
    })

    render(<NewsSourceStatsTable />)

    expect(screen.getByText('No news sources configured.')).toBeInTheDocument()
  })

  it('renders each news source as a table row with its stats', () => {
    useNewsSourceStatsTableMock.mockReturnValue({
      newsSources: [
        {
          id: 's1',
          name: 'Reuters',
          feed_url: 'https://reuters.example/feed',
          feed_type: 'rss',
          stats: { total_ingested: 120, ingested_last_24h: 8 },
        },
      ],
      isLoading: false,
      isError: false,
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
      isLoading: false,
      isError: false,
    })

    render(<NewsSourceStatsTable />)

    expect(screen.getAllByRole('row')).toHaveLength(3)
  })
})
