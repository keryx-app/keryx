import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useNewsVoteButtons } from './useNewsVoteButtons'
import { NewsVoteButtons } from '.'

vi.mock('./useNewsVoteButtons', () => ({
  useNewsVoteButtons: vi.fn(),
}))

const useNewsVoteButtonsMock = vi.mocked(useNewsVoteButtons)

const hookState = (overrides = {}) => ({
  isUpvoted: false,
  isDownvoted: false,
  upvote: vi.fn(),
  downvote: vi.fn(),
  ...overrides,
})

describe('NewsVoteButtons', () => {
  beforeEach(() => {
    useNewsVoteButtonsMock.mockReset()
  })

  it('renders an upvote and a downvote button', () => {
    useNewsVoteButtonsMock.mockReturnValue(hookState())

    render(<NewsVoteButtons newsEntryId="e1" vote={null} />)

    expect(screen.getByRole('button', { name: 'Upvote' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Downvote' })).toBeInTheDocument()
  })

  it('marks the upvote button pressed when upvoted', () => {
    useNewsVoteButtonsMock.mockReturnValue(hookState({ isUpvoted: true }))

    render(<NewsVoteButtons newsEntryId="e1" vote="upvote" />)

    expect(screen.getByRole('button', { name: 'Upvote' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    expect(screen.getByRole('button', { name: 'Downvote' })).toHaveAttribute(
      'aria-pressed',
      'false',
    )
  })

  it('calls upvote() when the up arrow is clicked', async () => {
    const state = hookState()
    useNewsVoteButtonsMock.mockReturnValue(state)

    render(<NewsVoteButtons newsEntryId="e1" vote={null} />)
    await userEvent.click(screen.getByRole('button', { name: 'Upvote' }))

    expect(state.upvote).toHaveBeenCalledOnce()
  })

  it('calls downvote() when the down arrow is clicked', async () => {
    const state = hookState()
    useNewsVoteButtonsMock.mockReturnValue(state)

    render(<NewsVoteButtons newsEntryId="e1" vote={null} />)
    await userEvent.click(screen.getByRole('button', { name: 'Downvote' }))

    expect(state.downvote).toHaveBeenCalledOnce()
  })

  it('passes its props through to the hook', () => {
    useNewsVoteButtonsMock.mockReturnValue(hookState())

    render(<NewsVoteButtons newsEntryId="e1" vote="downvote" />)

    expect(useNewsVoteButtonsMock).toHaveBeenCalledWith({
      newsEntryId: 'e1',
      vote: 'downvote',
    })
  })
})
