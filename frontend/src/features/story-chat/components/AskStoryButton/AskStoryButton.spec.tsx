import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { AskStoryButton } from './AskStoryButton'

describe('AskStoryButton', () => {
  it('calls onClick and says whether the chat is open', async () => {
    const onClick = vi.fn()
    const { rerender } = render(
      <AskStoryButton onClick={onClick} expanded={false} />,
    )
    const button = screen.getByRole('button', { name: 'Ask about this story' })
    expect(button).toHaveAttribute('aria-expanded', 'false')

    await userEvent.click(button)
    rerender(<AskStoryButton onClick={onClick} expanded />)

    expect(onClick).toHaveBeenCalledOnce()
    expect(button).toHaveAttribute('aria-expanded', 'true')
  })
})
