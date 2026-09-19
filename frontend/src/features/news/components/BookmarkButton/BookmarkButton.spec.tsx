import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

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

describe('BookmarkButton', () => {
  beforeEach(() => {
    useBookmarkButtonMock.mockReset()
  })

  it('renders an "Add bookmark" button when not bookmarked', () => {
    useBookmarkButtonMock.mockReturnValue(hookState())

    render(<BookmarkButton newsEntryId="e1" bookmarked={false} />)

    const button = screen.getByRole('button', { name: 'Add bookmark' })
    expect(button).toBeInTheDocument()
    expect(button).toHaveAttribute('aria-pressed', 'false')
  })

  it('renders a "Remove bookmark" button, gold and filled, when bookmarked', () => {
    useBookmarkButtonMock.mockReturnValue(hookState({ isBookmarked: true }))

    render(<BookmarkButton newsEntryId="e1" bookmarked={true} />)

    const button = screen.getByRole('button', { name: 'Remove bookmark' })
    expect(button).toHaveAttribute('aria-pressed', 'true')
    expect(button).toHaveClass('text-gold')
  })

  it('calls toggleBookmark() when clicked', async () => {
    const state = hookState()
    useBookmarkButtonMock.mockReturnValue(state)

    render(<BookmarkButton newsEntryId="e1" bookmarked={false} />)
    await userEvent.click(screen.getByRole('button'))

    expect(state.toggleBookmark).toHaveBeenCalledOnce()
  })

  it('passes its props through to the hook', () => {
    useBookmarkButtonMock.mockReturnValue(hookState())

    render(<BookmarkButton newsEntryId="e1" bookmarked={true} />)

    expect(useBookmarkButtonMock).toHaveBeenCalledWith({
      newsEntryId: 'e1',
      bookmarked: true,
    })
  })
})
