import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useSummaryCard } from './useSummaryCard'
import { SummaryCard } from '.'

vi.mock('./useSummaryCard', () => ({
  useSummaryCard: vi.fn(),
}))

const useSummaryCardMock = vi.mocked(useSummaryCard)

const hookState = (overrides = {}) => ({
  summary: null,
  isLoading: false,
  isError: false,
  isTriggering: false,
  quota: {
    can_generate: true,
    used: 3,
    limit: 10,
    resets_at: '2026-12-01T00:00:00Z',
  },
  generate: vi.fn(),
  ...overrides,
})

const baseSummary = {
  id: 's1',
  window_start: '2026-09-20T00:00:00Z',
  window_end: '2026-09-20T12:00:00Z',
  error: null,
  created_at: '2026-09-20T12:00:00Z',
  completed_at: '2026-09-20T12:00:00Z',
  is_stale: false,
  stale_reasons: [] as string[],
}

const topic = {
  id: 't1',
  position: 0,
  tag: {
    id: 'tag-1',
    title: 'Motorsport',
    category: { id: 'c1', name: 'Sport' },
  },
  text: 'Norris took pole at Zandvoort.',
  sources_count: 2,
}

const limitReached = {
  can_generate: false,
  used: 10,
  limit: 10,
  resets_at: '2026-12-01T00:00:00Z',
}

describe('SummaryCard', () => {
  beforeEach(() => {
    useSummaryCardMock.mockReset()
  })

  it('renders the title with a content skeleton while loading, no button', () => {
    useSummaryCardMock.mockReturnValue(hookState({ isLoading: true }))

    render(<SummaryCard />)

    expect(screen.getByText('Catch up on the latest news')).toBeInTheDocument()
    expect(screen.getByText('No summary generated yet')).toBeInTheDocument()
    expect(screen.getAllByRole('status').length).toBeGreaterThan(0)
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('renders the same skeleton while a summary is pending', () => {
    useSummaryCardMock.mockReturnValue(
      hookState({ summary: { ...baseSummary, status: 'pending', topics: [] } }),
    )

    render(<SummaryCard />)

    expect(screen.getByText('Catch up on the latest news')).toBeInTheDocument()
    expect(screen.getAllByRole('status').length).toBeGreaterThan(0)
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('renders nothing on error', () => {
    useSummaryCardMock.mockReturnValue(hookState({ isError: true }))

    const { container } = render(<SummaryCard />)

    expect(container).toBeEmptyDOMElement()
  })

  it('shows a Generate summary button when no summary exists', async () => {
    const state = hookState()
    useSummaryCardMock.mockReturnValue(state)

    render(<SummaryCard />)
    expect(screen.getByText('No summary generated yet')).toBeInTheDocument()
    expect(
      screen.getByText(
        'Get a quick overview of the stories you may have missed.',
      ),
    ).toBeInTheDocument()
    await userEvent.click(
      screen.getByRole('button', { name: 'Generate summary' }),
    )

    expect(state.generate).toHaveBeenCalledOnce()
  })

  it('shows a Retry button when generation failed', async () => {
    const state = hookState({
      summary: { ...baseSummary, status: 'failed', error: 'boom', topics: [] },
    })
    useSummaryCardMock.mockReturnValue(state)

    render(<SummaryCard />)
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))

    expect(state.generate).toHaveBeenCalledOnce()
  })

  it('shows an empty-window message when completed with no topics', () => {
    useSummaryCardMock.mockReturnValue(
      hookState({
        summary: { ...baseSummary, status: 'completed', topics: [] },
      }),
    )

    render(<SummaryCard />)

    expect(
      screen.getByText('Nothing new since your last visit.'),
    ).toBeInTheDocument()
  })

  it('renders each topic with its tag, text, source count and window size', () => {
    useSummaryCardMock.mockReturnValue(
      hookState({
        summary: {
          ...baseSummary,
          status: 'completed',
          topics: [
            {
              id: 't1',
              position: 0,
              tag: {
                id: 'tag-1',
                title: 'Motorsport',
                category: { id: 'c1', name: 'Sport' },
              },
              text: 'Norris took pole at Zandvoort.',
              sources_count: 2,
            },
          ],
        },
      }),
    )

    render(<SummaryCard />)

    expect(
      screen.getByText('Catch up on the last 12 hours'),
    ).toBeInTheDocument()
    expect(screen.getByText('Motorsport')).toBeInTheDocument()
    expect(
      screen.getByText('Norris took pole at Zandvoort.'),
    ).toBeInTheDocument()
    expect(screen.getByText('2 sources ›')).toBeInTheDocument()
  })

  it('calls generate() when Regenerate is clicked', async () => {
    const state = hookState({
      summary: {
        ...baseSummary,
        status: 'completed',
        topics: [
          {
            id: 't1',
            position: 0,
            tag: {
              id: 'tag-1',
              title: 'Motorsport',
              category: { id: 'c1', name: 'Sport' },
            },
            text: 'Norris took pole.',
            sources_count: 1,
          },
        ],
      },
    })
    useSummaryCardMock.mockReturnValue(state)

    render(<SummaryCard />)
    await userEvent.click(screen.getByRole('button', { name: 'Regenerate' }))

    expect(state.generate).toHaveBeenCalledOnce()
  })

  it('shows the topics without a collapse toggle', () => {
    useSummaryCardMock.mockReturnValue(
      hookState({
        summary: {
          ...baseSummary,
          status: 'completed',
          topics: [
            {
              id: 't1',
              position: 0,
              tag: {
                id: 'tag-1',
                title: 'Motorsport',
                category: { id: 'c1', name: 'Sport' },
              },
              text: 'Norris took pole.',
              sources_count: 1,
            },
          ],
        },
      }),
    )

    render(<SummaryCard />)

    // The card has the Summary tab to itself now, so the only control is
    // Regenerate -- the header is no longer a collapse trigger button.
    expect(screen.getAllByRole('button')).toHaveLength(1)
    expect(
      screen.getByRole('button', { name: 'Regenerate' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Norris took pole.')).toBeVisible()
  })

  it('shows a stale note joining multiple reasons with "and"', () => {
    useSummaryCardMock.mockReturnValue(
      hookState({
        summary: {
          ...baseSummary,
          status: 'completed',
          is_stale: true,
          stale_reasons: ['new_content', 'age'],
          topics: [
            {
              id: 't1',
              position: 0,
              tag: {
                id: 'tag-1',
                title: 'Motorsport',
                category: { id: 'c1', name: 'Sport' },
              },
              text: 'Norris took pole.',
              sources_count: 1,
            },
          ],
        },
      }),
    )

    render(<SummaryCard />)

    expect(
      screen.getByText(
        /new stories since this was generated and generated a while ago/,
      ),
    ).toBeInTheDocument()
  })

  it('disables the trigger control while a generate call is in flight', () => {
    useSummaryCardMock.mockReturnValue(hookState({ isTriggering: true }))

    render(<SummaryCard />)

    expect(
      screen.getByRole('button', { name: 'Generate summary' }),
    ).toBeDisabled()
  })

  it('shows the remaining generations next to Generate summary', () => {
    useSummaryCardMock.mockReturnValue(hookState())

    render(<SummaryCard />)

    expect(screen.getByText('7 of 10 left this month')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Generate summary' }),
    ).toBeEnabled()
  })

  it('disables Generate summary once the monthly limit is reached', () => {
    useSummaryCardMock.mockReturnValue(hookState({ quota: limitReached }))

    render(<SummaryCard />)

    expect(
      screen.getByRole('button', { name: 'Generate summary' }),
    ).toBeDisabled()
    expect(
      screen.getByText('Monthly limit reached · resets Dec 1'),
    ).toBeInTheDocument()
  })

  it('disables Retry once the monthly limit is reached', () => {
    useSummaryCardMock.mockReturnValue(
      hookState({
        quota: limitReached,
        summary: {
          ...baseSummary,
          status: 'failed',
          error: 'boom',
          topics: [],
        },
      }),
    )

    render(<SummaryCard />)

    expect(screen.getByRole('button', { name: 'Retry' })).toBeDisabled()
    expect(
      screen.getByText('Monthly limit reached · resets Dec 1'),
    ).toBeInTheDocument()
  })

  it('disables Regenerate once the monthly limit is reached', () => {
    useSummaryCardMock.mockReturnValue(
      hookState({
        quota: limitReached,
        summary: { ...baseSummary, status: 'completed', topics: [topic] },
      }),
    )

    render(<SummaryCard />)

    expect(screen.getByRole('button', { name: 'Regenerate' })).toBeDisabled()
    expect(
      screen.getByText('Monthly limit reached · resets Dec 1'),
    ).toBeInTheDocument()
  })

  it('shows the remaining generations next to Regenerate', () => {
    useSummaryCardMock.mockReturnValue(
      hookState({
        summary: { ...baseSummary, status: 'completed', topics: [topic] },
      }),
    )

    render(<SummaryCard />)

    expect(screen.getByText('7 of 10 left this month')).toBeInTheDocument()
  })
})
