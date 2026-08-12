import { render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useUserNews } from '../../hooks/useUserNews'
import { NewsList } from '.'

vi.mock('../../hooks/useUserNews', () => ({
  useUserNews: vi.fn(),
}))

const useUserNewsMock = vi.mocked(useUserNews)

const NOW = new Date('2026-08-03T12:00:00Z')

describe('NewsList', () => {
  beforeEach(() => {
    useUserNewsMock.mockReset()
    vi.useFakeTimers()
    vi.setSystemTime(NOW)
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('renders a loading message and spinner while news are being fetched for the first time', () => {
    useUserNewsMock.mockReturnValue({
      news: [],
      isLoading: true,
      isFetching: true,
      isError: false,
    })

    render(<NewsList />)

    expect(screen.getByText('Loading news…')).toBeInTheDocument()
    expect(screen.getByRole('status', { name: 'Loading' })).toBeInTheDocument()
  })

  it('renders the loading message while a cached list is being refetched after invalidation', () => {
    useUserNewsMock.mockReturnValue({
      news: [
        {
          id: '1',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: NOW.toISOString(),
          external_id: null,
          news_source: { id: 's1', name: 'Reuters' },
          tag: null,
        },
      ],
      isLoading: false,
      isFetching: true,
      isError: false,
    })

    render(<NewsList />)

    expect(screen.getByText('Loading news…')).toBeInTheDocument()
    expect(screen.queryByText('Breaking news')).not.toBeInTheDocument()
  })

  it('renders an error message when the request fails', () => {
    useUserNewsMock.mockReturnValue({
      news: [],
      isLoading: false,
      isFetching: false,
      isError: true,
    })

    render(<NewsList />)

    expect(screen.getByText('Failed to load news.')).toBeInTheDocument()
  })

  it('renders an empty state when there is no news', () => {
    useUserNewsMock.mockReturnValue({
      news: [],
      isLoading: false,
      isFetching: false,
      isError: false,
    })

    render(<NewsList />)

    expect(screen.getByText('No news to show.')).toBeInTheDocument()
  })

  it('renders each news item as a title with its source and relative time', () => {
    useUserNewsMock.mockReturnValue({
      news: [
        {
          id: '1',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: new Date(NOW.getTime() - 22 * 60 * 1000).toISOString(),
          external_id: null,
          news_source: { id: 's1', name: 'Reuters' },
          tag: null,
        },
      ],
      isLoading: false,
      isFetching: false,
      isError: false,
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
    useUserNewsMock.mockReturnValue({
      news: [
        {
          id: '1',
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
      isLoading: false,
      isFetching: false,
      isError: false,
    })

    render(<NewsList />)

    expect(screen.getByText('Football')).toBeInTheDocument()
    expect(screen.getByText('Reuters').closest('p')).toHaveTextContent(
      'Reuters | Football | 22 minutes ago',
    )
  })

  it('renders multiple news items as separate list entries', () => {
    useUserNewsMock.mockReturnValue({
      news: [
        {
          id: '1',
          title: 'First story',
          url: 'https://example.com/1',
          date: new Date(NOW.getTime() - 60 * 60 * 1000).toISOString(),
          external_id: null,
          news_source: { id: 's1', name: 'Reuters' },
          tag: null,
        },
        {
          id: '2',
          title: 'Second story',
          url: 'https://example.com/2',
          date: new Date(NOW.getTime() - 2 * 24 * 60 * 60 * 1000).toISOString(),
          external_id: null,
          news_source: { id: 's2', name: 'AP' },
          tag: null,
        },
      ],
      isLoading: false,
      isFetching: false,
      isError: false,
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
})
