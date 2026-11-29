import type { ReactNode } from 'react'
import type * as ReactRouter from '@tanstack/react-router'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { makeTopStoryItem } from '../../testFixtures'
import type { TimelineEntry } from '../Timeline'
import { TimelineDay } from '.'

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

vi.mock('@/api/readerEvents', () => ({
  sendEntryOpen: vi.fn(() => Promise.resolve()),
  sendStoryExpand: vi.fn(() => Promise.resolve()),
}))

const entries: TimelineEntry[] = [
  {
    item: makeTopStoryItem({ candidate_id: 'a', rank: 1, headline: 'First' }),
    status: 'new',
  },
  {
    item: makeTopStoryItem({ candidate_id: 'b', rank: 4, headline: 'Second' }),
    status: 'seen',
  },
]

describe('TimelineDay', () => {
  it('heads the day with its date and story count', () => {
    render(
      <TimelineDay
        date="2026-11-22T09:00:00Z"
        entries={entries}
        isOpen={() => false}
        onToggle={vi.fn()}
        timeZone="UTC"
      />,
    )

    const day = screen.getByRole('region', { name: /Sun 22 Nov/ })
    expect(within(day).getByRole('heading')).toHaveTextContent(
      'Sun 22 Nov2 stories',
    )
    expect(within(day).getAllByRole('article')).toHaveLength(2)
  })

  it('says "1 story" for a single story', () => {
    render(
      <TimelineDay
        date="2026-11-22T09:00:00Z"
        entries={entries.slice(0, 1)}
        isOpen={() => false}
        onToggle={vi.fn()}
        timeZone="UTC"
      />,
    )

    expect(screen.getByText('1 story')).toBeInTheDocument()
  })

  it('opens the stories it is told to and reports toggles by id', async () => {
    const onToggle = vi.fn()
    render(
      <TimelineDay
        date="2026-11-22T09:00:00Z"
        entries={entries}
        isOpen={(id) => id === 'a'}
        onToggle={onToggle}
        timeZone="UTC"
      />,
    )

    expect(screen.getByRole('button', { name: /First/ })).toHaveAttribute(
      'aria-expanded',
      'true',
    )
    await userEvent.click(screen.getByRole('button', { name: /Second/ }))
    expect(onToggle).toHaveBeenCalledWith('b')
  })

  it('passes each story its status', () => {
    render(
      <TimelineDay
        date="2026-11-22T09:00:00Z"
        entries={entries}
        isOpen={() => false}
        onToggle={vi.fn()}
        timeZone="UTC"
      />,
    )

    expect(screen.getAllByText('New')).toHaveLength(1)
  })
})
