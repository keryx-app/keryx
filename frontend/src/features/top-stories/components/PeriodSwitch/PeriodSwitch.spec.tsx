import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'

import type { Period } from '@/api/openapi'

import { PeriodSwitch } from './PeriodSwitch'

/** Owns the value, as the route does with `?period`. */
const Controlled = ({ onChange }: { onChange: (p: Period) => void }) => {
  const [value, setValue] = useState<Period>('day')
  return (
    <PeriodSwitch
      value={value}
      onChange={(next) => {
        setValue(next)
        onChange(next)
      }}
    />
  )
}

describe('PeriodSwitch', () => {
  it('renders the three periods in a radio group', () => {
    render(<PeriodSwitch value="day" onChange={vi.fn()} />)

    const group = screen.getByRole('radiogroup', { name: 'Period' })
    expect(
      within(group)
        .getAllByRole('radio')
        .map((radio) => radio.textContent),
    ).toEqual(['Past day', 'Past week', 'Past month'])
  })

  it('checks the selected period', () => {
    render(<PeriodSwitch value="week" onChange={vi.fn()} />)

    expect(screen.getByRole('radio', { name: 'Past week' })).toBeChecked()
    expect(screen.getByRole('radio', { name: 'Past day' })).not.toBeChecked()
  })

  it('calls onChange with the clicked period', async () => {
    const onChange = vi.fn()
    render(<PeriodSwitch value="day" onChange={onChange} />)

    await userEvent.click(screen.getByRole('radio', { name: 'Past month' }))

    expect(onChange).toHaveBeenCalledWith('month')
  })

  it('moves the selection with the arrow keys', async () => {
    const onChange = vi.fn()
    render(<Controlled onChange={onChange} />)

    await userEvent.tab()
    expect(screen.getByRole('radio', { name: 'Past day' })).toHaveFocus()

    await userEvent.keyboard('{ArrowRight}')
    expect(onChange).toHaveBeenLastCalledWith('week')
    expect(screen.getByRole('radio', { name: 'Past week' })).toBeChecked()

    await userEvent.keyboard('{ArrowLeft}')
    expect(onChange).toHaveBeenLastCalledWith('day')
  })
})
