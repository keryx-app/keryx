import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useUserNews } from '../../hooks/useUserNews'
import { NewsTable } from '.'

vi.mock('../../hooks/useUserNews', () => ({
  useUserNews: vi.fn(),
}))

const useUserNewsMock = vi.mocked(useUserNews)

describe('NewsTable', () => {
  beforeEach(() => {
    useUserNewsMock.mockReset()
  })

  it('renders a loading message while news are being fetched', () => {
    useUserNewsMock.mockReturnValue({
      news: [],
      isLoading: true,
      isError: false,
    })

    render(<NewsTable />)

    expect(screen.getByText('Loading news…')).toBeInTheDocument()
  })

  it('renders an error message when the request fails', () => {
    useUserNewsMock.mockReturnValue({
      news: [],
      isLoading: false,
      isError: true,
    })

    render(<NewsTable />)

    expect(screen.getByText('Failed to load news.')).toBeInTheDocument()
  })

  it('renders an empty state when there is no news', () => {
    useUserNewsMock.mockReturnValue({
      news: [],
      isLoading: false,
      isError: false,
    })

    render(<NewsTable />)

    expect(screen.getByText('No news to show.')).toBeInTheDocument()
  })

  it('renders the news items in a table', () => {
    useUserNewsMock.mockReturnValue({
      news: [
        {
          id: '1',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: '2026-07-30T00:00:00Z',
          external_id: null,
          news_source: { id: 's1', name: 'Example Source' },
        },
      ],
      isLoading: false,
      isError: false,
    })

    render(<NewsTable />)

    expect(screen.getByRole('link', { name: 'Breaking news' })).toHaveAttribute(
      'href',
      'https://example.com/1',
    )
    expect(screen.getByText('Example Source')).toBeInTheDocument()
  })
})
