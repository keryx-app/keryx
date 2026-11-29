import type { ReactNode } from 'react'
import type * as ReactRouter from '@tanstack/react-router'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { makeTopStoryItem } from '../../testFixtures'
import { Timeline } from '.'
import type { TimelineEntry } from '.'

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
    item: makeTopStoryItem({ candidate_id: 'b', rank: 2, headline: 'Second' }),
    status: 'seen',
  },
]

describe('Timeline', () => {
  it('lists the stories in the order given, with no header', () => {
    render(
      <Timeline entries={entries} isOpen={() => false} onToggle={vi.fn()} />,
    )

    expect(screen.queryByRole('heading')).not.toBeInTheDocument()
    const items = screen.getAllByRole('listitem')
    expect(items[0]).toHaveTextContent('First')
    expect(items[1]).toHaveTextContent('Second')
    expect(items.map((item) => item.dataset.status)).toEqual(['new', 'seen'])
  })

  it('opens the stories it is told to and reports toggles by id', async () => {
    const onToggle = vi.fn()
    render(
      <Timeline
        entries={entries}
        isOpen={(id) => id === 'a'}
        onToggle={onToggle}
      />,
    )

    expect(screen.getByRole('button', { name: /First/ })).toHaveAttribute(
      'aria-expanded',
      'true',
    )
    await userEvent.click(screen.getByRole('button', { name: /Second/ }))
    expect(onToggle).toHaveBeenCalledWith('b')
  })
})
