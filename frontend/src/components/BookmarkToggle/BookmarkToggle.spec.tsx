import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { BookmarkToggle } from '.'

describe('BookmarkToggle', () => {
  it('renders an unpressed button with the given name', () => {
    render(
      <BookmarkToggle pressed={false} onToggle={vi.fn()} label="Save story" />,
    )

    const button = screen.getByRole('button', { name: 'Save story' })
    expect(button).toHaveAttribute('aria-pressed', 'false')
    expect(button).not.toHaveClass('text-gold')
  })

  it('is gold and pressed when the thing is saved', () => {
    render(<BookmarkToggle pressed onToggle={vi.fn()} label="Unsave story" />)

    const button = screen.getByRole('button', { name: 'Unsave story' })
    expect(button).toHaveAttribute('aria-pressed', 'true')
    expect(button).toHaveClass('text-gold')
  })

  it('calls onToggle when clicked', async () => {
    const onToggle = vi.fn()
    render(<BookmarkToggle pressed={false} onToggle={onToggle} label="Save" />)

    await userEvent.click(screen.getByRole('button', { name: 'Save' }))

    expect(onToggle).toHaveBeenCalledOnce()
  })
})
