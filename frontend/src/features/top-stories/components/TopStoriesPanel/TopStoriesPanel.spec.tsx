import type { ReactNode } from 'react'
import type * as ReactRouter from '@tanstack/react-router'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Period, TopStoriesOut } from '@/api/openapi'

import { useTopStories } from '../../api/queries/useTopStories'
import { makeTopStories, makeTopStoryItem } from '../../testFixtures'
import { TopStoriesPanel } from '.'

vi.mock('@/hooks/useStoryBookmark', () => ({
  useStoryBookmark: vi.fn(() => ({
    isBookmarked: false,
    toggleBookmark: vi.fn(),
  })),
}))

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    Link: ({ children }: { children?: ReactNode }) => (
      <a href="#">{children}</a>
    ),
  }
})

vi.mock('../../api/queries/useTopStories', () => ({
  useTopStories: vi.fn(),
}))
vi.mock('../../api/useTopStoriesEvents', () => ({
  useTopStoriesEvents: vi.fn(),
}))
vi.mock('@/api/readerEvents', () => ({
  sendEntryOpen: vi.fn(() => Promise.resolve()),
  sendStoryExpand: vi.fn(() => Promise.resolve()),
}))

const useTopStoriesMock = vi.mocked(useTopStories)
const refetch = vi.fn()

const SEEN_AT = '2026-11-20T12:00:00Z'

const STORIES = makeTopStories({
  items: [
    // Sun 22 Nov, new
    makeTopStoryItem({
      candidate_id: 'one',
      rank: 1,
      headline: 'Story one',
      first_seen_at: '2026-11-21T08:00:00Z',
      last_updated_at: '2026-11-22T09:00:00Z',
      period_updates: [
        {
          id: 'u-2026-11-22T09:00:00Z',
          headline: 'Update',
          summary: null,
          date: '2026-11-22T09:00:00Z',
          publisher_count: 1,
        },
      ],
    }),
    // Sat 21 Nov, updated
    makeTopStoryItem({
      candidate_id: 'two',
      rank: 2,
      headline: 'Story two',
      first_seen_at: '2026-11-19T08:00:00Z',
      last_updated_at: '2026-11-21T09:00:00Z',
      period_updates: [
        {
          id: 'u-2026-11-21T09:00:00Z',
          headline: 'Update',
          summary: null,
          date: '2026-11-21T09:00:00Z',
          publisher_count: 1,
        },
      ],
    }),
    // Sun 22 Nov, seen
    makeTopStoryItem({
      candidate_id: 'three',
      rank: 3,
      headline: 'Story three',
      first_seen_at: '2026-11-18T08:00:00Z',
      last_updated_at: '2026-11-19T09:00:00Z',
      period_updates: [
        {
          id: 'u-2026-11-19T09:00:00Z',
          headline: 'Update',
          summary: null,
          date: '2026-11-19T09:00:00Z',
          publisher_count: 1,
        },
      ],
    }),
  ],
})

const queryState = (overrides: Partial<ReturnType<typeof useTopStories>>) => ({
  topStories: null as TopStoriesOut | null,
  isLoading: false,
  isError: false,
  refetch,
  ...overrides,
})

const renderPanel = (
  period: Period = 'day',
  previousSeenAt: string | null = SEEN_AT,
  personalized = true,
) => {
  const onPeriodChange = vi.fn()
  const onPersonalizedChange = vi.fn()
  const view = render(
    <TopStoriesPanel
      period={period}
      onPeriodChange={onPeriodChange}
      personalized={personalized}
      onPersonalizedChange={onPersonalizedChange}
      previousSeenAt={previousSeenAt}
      timeZone="UTC"
    />,
  )
  return { onPeriodChange, onPersonalizedChange, ...view }
}

const storyButton = (name: string) =>
  screen.getByRole('button', { name: new RegExp(name) })

describe('TopStoriesPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useTopStoriesMock.mockReturnValue(queryState({ topStories: STORIES }))
  })

  it('lists Past 24h by rank, with no day groups', () => {
    // #1 is from the day before #2, so day groups would put #2 first.
    useTopStoriesMock.mockReturnValue(
      queryState({
        topStories: makeTopStories({
          items: [
            makeTopStoryItem({
              candidate_id: 'two',
              rank: 2,
              headline: 'Story two',
              last_updated_at: '2026-11-22T09:00:00Z',
            }),
            makeTopStoryItem({
              candidate_id: 'one',
              rank: 1,
              headline: 'Story one',
              last_updated_at: '2026-11-21T20:00:00Z',
            }),
          ],
        }),
      }),
    )
    renderPanel('day')

    expect(screen.queryByRole('region')).not.toBeInTheDocument()
    expect(
      screen
        .getAllByRole('article')
        .map((story) => within(story).getAllByRole('button')[0].textContent),
    ).toEqual([
      expect.stringContaining('Story one'),
      expect.stringContaining('Story two'),
    ])
  })

  it('groups longer periods by day, newest day first', () => {
    renderPanel('week')

    const days = screen.getAllByRole('region')
    expect(
      days.map((day) => within(day).getByRole('heading').textContent),
    ).toEqual(['Sun 22 Nov1 story', 'Sat 21 Nov1 story', 'Thu 19 Nov1 story'])
  })

  it('opens rank #1 on load and nothing else', () => {
    renderPanel()

    expect(storyButton('Story one')).toHaveAttribute('aria-expanded', 'true')
    expect(storyButton('Story two')).toHaveAttribute('aria-expanded', 'false')
  })

  it('toggles each story on its own', async () => {
    renderPanel()

    await userEvent.click(storyButton('Story two'))
    expect(storyButton('Story one')).toHaveAttribute('aria-expanded', 'true')
    expect(storyButton('Story two')).toHaveAttribute('aria-expanded', 'true')

    await userEvent.click(storyButton('Story one'))
    expect(storyButton('Story one')).toHaveAttribute('aria-expanded', 'false')
  })

  it('resets to rank #1 open when the period changes', async () => {
    const { rerender } = renderPanel('day')
    await userEvent.click(storyButton('Story one'))
    await userEvent.click(storyButton('Story two'))

    rerender(
      <TopStoriesPanel
        period="week"
        onPeriodChange={vi.fn()}
        personalized
        onPersonalizedChange={vi.fn()}
        previousSeenAt={SEEN_AT}
        timeZone="UTC"
      />,
    )

    expect(storyButton('Story one')).toHaveAttribute('aria-expanded', 'true')
    expect(storyButton('Story two')).toHaveAttribute('aria-expanded', 'false')
  })

  it('resets to rank #1 open when Personalized changes', async () => {
    const { rerender } = renderPanel('day')
    await userEvent.click(storyButton('Story one'))
    await userEvent.click(storyButton('Story two'))

    rerender(
      <TopStoriesPanel
        period="day"
        onPeriodChange={vi.fn()}
        personalized={false}
        onPersonalizedChange={vi.fn()}
        previousSeenAt={SEEN_AT}
        timeZone="UTC"
      />,
    )

    expect(storyButton('Story one')).toHaveAttribute('aria-expanded', 'true')
    expect(storyButton('Story two')).toHaveAttribute('aria-expanded', 'false')
  })

  it('asks for the personalized or unpersonalized list', () => {
    renderPanel('week', SEEN_AT, false)

    expect(useTopStoriesMock).toHaveBeenLastCalledWith('week', false)
  })

  it('marks new and updated stories and sums them in the pill', () => {
    renderPanel()

    expect(screen.getByText('New')).toBeInTheDocument()
    expect(screen.getByText('Updated')).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent(
      '1 new · 1 updated since Fri 20 Nov',
    )
  })

  it('shows no markers or pill to a first-time reader', () => {
    renderPanel('day', null)

    expect(screen.queryByText('New')).not.toBeInTheDocument()
    expect(screen.queryByText('Updated')).not.toBeInTheDocument()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('introduces Past 24h with the window start time', () => {
    renderPanel()

    expect(
      screen.getByText(
        'The 3 biggest stories for you since Sat 21 Nov, 14:05, ranked by your interests and how widely they were covered.',
      ),
    ).toBeInTheDocument()
  })

  it('introduces longer periods with the date only', () => {
    useTopStoriesMock.mockReturnValue(
      queryState({
        topStories: {
          ...STORIES,
          period: 'week',
          window_start: '2026-11-16T14:05:00Z',
        },
      }),
    )
    renderPanel('week')

    expect(
      screen.getByText(
        /^The 3 biggest stories for you since Mon 16 Nov, ranked/,
      ),
    ).toBeInTheDocument()
  })

  it('introduces the unpersonalized list without the reader', () => {
    renderPanel('day', SEEN_AT, false)

    expect(
      screen.getByText(
        'The 3 biggest stories since Sat 21 Nov, 14:05, ranked by how widely they were covered.',
      ),
    ).toBeInTheDocument()
  })

  it('passes the Personalized switch through to the route', async () => {
    const { onPersonalizedChange } = renderPanel()

    const toggle = screen.getByRole('switch', { name: 'Personalized' })
    expect(toggle).toBeChecked()
    await userEvent.click(toggle)

    expect(onPersonalizedChange).toHaveBeenCalledWith(false)
  })

  it('passes the period switch through to the route', async () => {
    const { onPeriodChange } = renderPanel()

    await userEvent.click(screen.getByRole('radio', { name: 'Past month' }))

    expect(onPeriodChange).toHaveBeenCalledWith('month')
  })

  it('shows skeletons while loading, keeping the period switch', () => {
    useTopStoriesMock.mockReturnValue(queryState({ isLoading: true }))
    renderPanel()

    expect(screen.getAllByRole('status', { name: 'Loading' })).toHaveLength(6)
    expect(
      screen.getByRole('radiogroup', { name: 'Period' }),
    ).toBeInTheDocument()
  })

  it('says when the period has no stories', () => {
    useTopStoriesMock.mockReturnValue(
      queryState({ topStories: makeTopStories({ items: [] }) }),
    )
    renderPanel()

    expect(screen.getByText('Nothing in this period yet.')).toBeInTheDocument()
    expect(screen.queryByText(/biggest stor/)).not.toBeInTheDocument()
  })

  it('offers a retry on error', async () => {
    useTopStoriesMock.mockReturnValue(queryState({ isError: true }))
    renderPanel()

    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('Couldn’t load the top stories.')
    await userEvent.click(within(alert).getByRole('button', { name: 'Retry' }))

    expect(refetch).toHaveBeenCalledOnce()
  })
})
