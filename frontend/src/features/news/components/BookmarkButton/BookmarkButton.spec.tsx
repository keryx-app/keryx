import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { NewsEntryOut } from '@/api/openapi'

import { useBookmarkButton } from './useBookmarkButton'
import { BookmarkButton } from '.'

vi.mock('./useBookmarkButton', () => ({
  useBookmarkButton: vi.fn(),
}))

const useBookmarkButtonMock = vi.mocked(useBookmarkButton)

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
    useBookmarkButtonMock.mockReset()
  })

  it('renders an "Add bookmark" button when not bookmarked', () => {
    useBookmarkButtonMock.mockReturnValue(hookState())

    render(<BookmarkButton entry={entry} />)

    const button = screen.getByRole('button', { name: 'Add bookmark' })
    expect(button).toBeInTheDocument()
    expect(button).toHaveAttribute('aria-pressed', 'false')
  })

  it('renders a "Remove bookmark" button, gold and filled, when bookmarked', () => {
    useBookmarkButtonMock.mockReturnValue(hookState({ isBookmarked: true }))

    render(<BookmarkButton entry={entry} />)

    const button = screen.getByRole('button', { name: 'Remove bookmark' })
    expect(button).toHaveAttribute('aria-pressed', 'true')
    expect(button).toHaveClass('text-gold')
  })

  it('calls toggleBookmark() when clicked', async () => {
    const state = hookState()
    useBookmarkButtonMock.mockReturnValue(state)

    render(<BookmarkButton entry={entry} />)
    await userEvent.click(screen.getByRole('button'))

    expect(state.toggleBookmark).toHaveBeenCalledOnce()
  })

  it('passes its props through to the hook', () => {
    useBookmarkButtonMock.mockReturnValue(hookState())

    render(<BookmarkButton entry={entry} />)

    expect(useBookmarkButtonMock).toHaveBeenCalledWith({ entry })
  })
})
