import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { NewsEntryOut } from '@/api/openapi'
import { useBookmark } from '@/hooks/useBookmark'

import { BookmarkButton } from '.'

vi.mock('@/hooks/useBookmark', () => ({
  useBookmark: vi.fn(),
}))

const useBookmarkMock = vi.mocked(useBookmark)

const hookState = (overrides = {}) => ({
  isBookmarked: false,
  toggleBookmark: vi.fn(),
  ...overrides,
})

const entry: NewsEntryOut = {
  id: 'e1',
  title: 'Story',
  url: 'https://example.com/e1',
  date: '2026-08-01T00:00:00Z',
  external_id: null,
  news_feed: { id: 's1', name: 'Reuters' },
  is_paywalled: false,
  tag: null,
  bookmarked: true,
}

describe('BookmarkButton', () => {
  beforeEach(() => {
    useBookmarkMock.mockReset()
  })

  it('renders an "Add bookmark" button when not bookmarked', () => {
    useBookmarkMock.mockReturnValue(hookState())

    render(<BookmarkButton entry={entry} />)

    const button = screen.getByRole('button', { name: 'Add bookmark' })
    expect(button).toBeInTheDocument()
    expect(button).toHaveAttribute('aria-pressed', 'false')
  })

  it('renders a "Remove bookmark" button, gold and filled, when bookmarked', () => {
    useBookmarkMock.mockReturnValue(hookState({ isBookmarked: true }))

    render(<BookmarkButton entry={entry} />)

    const button = screen.getByRole('button', { name: 'Remove bookmark' })
    expect(button).toHaveAttribute('aria-pressed', 'true')
    expect(button).toHaveClass('text-gold')
  })

  it('calls toggleBookmark() when clicked', async () => {
    const state = hookState()
    useBookmarkMock.mockReturnValue(state)

    render(<BookmarkButton entry={entry} />)
    await userEvent.click(screen.getByRole('button'))

    expect(state.toggleBookmark).toHaveBeenCalledOnce()
  })

  it('passes its props through to the hook', () => {
    useBookmarkMock.mockReturnValue(hookState())

    render(<BookmarkButton entry={entry} />)

    expect(useBookmarkMock).toHaveBeenCalledWith({
      entryId: entry.id,
      bookmarked: true,
      entry,
    })
  })
})
