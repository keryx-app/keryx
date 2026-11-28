import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { PersonalizedSwitch } from '.'

describe('PersonalizedSwitch', () => {
  it('shows whether Top stories is personalized', () => {
    render(<PersonalizedSwitch checked onCheckedChange={vi.fn()} />)

    expect(screen.getByRole('switch', { name: 'Personalized' })).toBeChecked()
  })

  it('reports the new value when toggled', async () => {
    const onCheckedChange = vi.fn()
    render(
      <PersonalizedSwitch checked={false} onCheckedChange={onCheckedChange} />,
    )

    await userEvent.click(screen.getByRole('switch', { name: 'Personalized' }))

    expect(onCheckedChange).toHaveBeenCalledWith(true)
  })
})
