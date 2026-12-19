import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { STARTERS, StoryChatStarters } from './StoryChatStarters'

describe('StoryChatStarters', () => {
  it('offers the three starters and asks the one picked', async () => {
    const onPick = vi.fn()
    render(<StoryChatStarters onPick={onPick} />)

    expect(screen.getAllByRole('button').map((b) => b.textContent)).toEqual([
      ...STARTERS,
    ])
    await userEvent.click(
      screen.getByRole('button', { name: 'Who are the key players?' }),
    )

    expect(onPick).toHaveBeenCalledWith('Who are the key players?')
  })
})
