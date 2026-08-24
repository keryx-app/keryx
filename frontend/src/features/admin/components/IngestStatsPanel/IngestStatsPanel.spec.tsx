import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useIngestStatsPanel } from './useIngestStatsPanel'
import { IngestStatsPanel } from '.'

vi.mock('./useIngestStatsPanel', () => ({
  useIngestStatsPanel: vi.fn(),
}))

const useIngestStatsPanelMock = vi.mocked(useIngestStatsPanel)

const baseState = {
  startDate: '',
  endDate: '',
  setStartDate: vi.fn(),
  setEndDate: vi.fn(),
  reset: vi.fn(),
  distribution: [],
  uncategorizedCount: 0,
  resolvedStartDate: '2026-07-21',
  resolvedEndDate: '2026-08-20',
  isLoading: false,
  isFetching: false,
  isError: false,
  sortBy: null,
  sortDir: 'asc' as const,
  toggleSort: vi.fn(),
}

describe('IngestStatsPanel', () => {
  beforeEach(() => {
    useIngestStatsPanelMock.mockReset()
    baseState.setStartDate.mockReset()
    baseState.setEndDate.mockReset()
    baseState.reset.mockReset()
    baseState.toggleSort.mockReset()
  })

  it('renders a loading message while tagging health is being fetched', () => {
    useIngestStatsPanelMock.mockReturnValue({ ...baseState, isLoading: true })

    render(<IngestStatsPanel />)

    expect(screen.getByText('Loading tagging health…')).toBeInTheDocument()
  })

  it('renders an error message when the request fails', () => {
    useIngestStatsPanelMock.mockReturnValue({ ...baseState, isError: true })

    render(<IngestStatsPanel />)

    expect(
      screen.getByText('Failed to load tagging health.'),
    ).toBeInTheDocument()
  })

  it('renders the resolved date range and uncategorized count', () => {
    useIngestStatsPanelMock.mockReturnValue({
      ...baseState,
      uncategorizedCount: 3,
    })

    render(<IngestStatsPanel />)

    expect(
      screen.getByText(/Showing 2026-07-21 to 2026-08-20/),
    ).toBeInTheDocument()
    expect(screen.getByText(/3 uncategorized entries/)).toBeInTheDocument()
  })

  it('renders each distribution entry as a table row', () => {
    useIngestStatsPanelMock.mockReturnValue({
      ...baseState,
      distribution: [
        {
          tag_id: 't1',
          tag_title: 'Football',
          category_id: 'c1',
          category_name: 'Sports',
          count: 5,
          category_percentage: 62.5,
        },
      ],
    })

    render(<IngestStatsPanel />)

    expect(screen.getByText('Football')).toBeInTheDocument()
    expect(screen.getByText('Sports')).toBeInTheDocument()
    expect(screen.getByText('5')).toBeInTheDocument()
    expect(screen.getByText('62.5%')).toBeInTheDocument()
  })

  it('renders the Category % header and formats the percentage to one decimal', () => {
    useIngestStatsPanelMock.mockReturnValue({
      ...baseState,
      distribution: [
        {
          tag_id: 't1',
          tag_title: 'Football',
          category_id: 'c1',
          category_name: 'Sports',
          count: 5,
          // A whole-number percentage should still render with one decimal.
          category_percentage: 25,
        },
      ],
    })

    render(<IngestStatsPanel />)

    expect(
      screen.getByRole('columnheader', { name: 'Category %' }),
    ).toBeInTheDocument()
    expect(screen.getByText('25.0%')).toBeInTheDocument()
  })

  it('renders an empty state when there is no tagged distribution', () => {
    useIngestStatsPanelMock.mockReturnValue({
      ...baseState,
      distribution: [],
    })

    render(<IngestStatsPanel />)

    expect(
      screen.getByText('No tagged entries in this range.'),
    ).toBeInTheDocument()
  })

  it('calls setStartDate and setEndDate when the filters change', () => {
    useIngestStatsPanelMock.mockReturnValue({ ...baseState })

    render(<IngestStatsPanel />)

    fireEvent.change(screen.getByLabelText('Start date'), {
      target: { value: '2026-08-01' },
    })
    fireEvent.change(screen.getByLabelText('End date'), {
      target: { value: '2026-08-15' },
    })

    expect(baseState.setStartDate).toHaveBeenCalledWith('2026-08-01')
    expect(baseState.setEndDate).toHaveBeenCalledWith('2026-08-15')
  })

  it('calls reset when the Reset button is clicked', () => {
    useIngestStatsPanelMock.mockReturnValue({ ...baseState })

    render(<IngestStatsPanel />)

    fireEvent.click(screen.getByRole('button', { name: 'Reset' }))

    expect(baseState.reset).toHaveBeenCalled()
  })

  it('marks the Count header as unsorted by default', () => {
    useIngestStatsPanelMock.mockReturnValue({
      ...baseState,
      distribution: [
        {
          tag_id: 't1',
          tag_title: 'Football',
          category_id: 'c1',
          category_name: 'Sports',
          count: 5,
          category_percentage: 62.5,
        },
      ],
    })

    render(<IngestStatsPanel />)

    expect(screen.getByRole('columnheader', { name: 'Count' })).toHaveAttribute(
      'aria-sort',
      'none',
    )
  })

  it('marks the Count header with the active sort direction', () => {
    useIngestStatsPanelMock.mockReturnValue({
      ...baseState,
      sortBy: 'count',
      sortDir: 'desc',
      distribution: [
        {
          tag_id: 't1',
          tag_title: 'Football',
          category_id: 'c1',
          category_name: 'Sports',
          count: 5,
          category_percentage: 62.5,
        },
      ],
    })

    render(<IngestStatsPanel />)

    expect(screen.getByRole('columnheader', { name: 'Count' })).toHaveAttribute(
      'aria-sort',
      'descending',
    )
  })

  it('calls toggleSort with "count" when the Count header is clicked', () => {
    useIngestStatsPanelMock.mockReturnValue({
      ...baseState,
      distribution: [
        {
          tag_id: 't1',
          tag_title: 'Football',
          category_id: 'c1',
          category_name: 'Sports',
          count: 5,
          category_percentage: 62.5,
        },
      ],
    })

    render(<IngestStatsPanel />)

    fireEvent.click(screen.getByRole('button', { name: 'Count' }))

    expect(baseState.toggleSort).toHaveBeenCalledWith('count')
  })

  it('marks the Category % header as unsorted by default', () => {
    useIngestStatsPanelMock.mockReturnValue({
      ...baseState,
      distribution: [
        {
          tag_id: 't1',
          tag_title: 'Football',
          category_id: 'c1',
          category_name: 'Sports',
          count: 5,
          category_percentage: 62.5,
        },
      ],
    })

    render(<IngestStatsPanel />)

    expect(
      screen.getByRole('columnheader', { name: 'Category %' }),
    ).toHaveAttribute('aria-sort', 'none')
  })

  it('marks the Category % header with the active sort direction', () => {
    useIngestStatsPanelMock.mockReturnValue({
      ...baseState,
      sortBy: 'category_percentage',
      sortDir: 'desc',
      distribution: [
        {
          tag_id: 't1',
          tag_title: 'Football',
          category_id: 'c1',
          category_name: 'Sports',
          count: 5,
          category_percentage: 62.5,
        },
      ],
    })

    render(<IngestStatsPanel />)

    expect(
      screen.getByRole('columnheader', { name: 'Category %' }),
    ).toHaveAttribute('aria-sort', 'descending')
  })

  it('calls toggleSort with "category_percentage" when the Category % header is clicked', () => {
    useIngestStatsPanelMock.mockReturnValue({
      ...baseState,
      distribution: [
        {
          tag_id: 't1',
          tag_title: 'Football',
          category_id: 'c1',
          category_name: 'Sports',
          count: 5,
          category_percentage: 62.5,
        },
      ],
    })

    render(<IngestStatsPanel />)

    fireEvent.click(screen.getByRole('button', { name: 'Category %' }))

    expect(baseState.toggleSort).toHaveBeenCalledWith('category_percentage')
  })
})
