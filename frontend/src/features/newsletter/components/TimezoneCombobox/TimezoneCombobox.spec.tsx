import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeAll, describe, expect, it, vi } from 'vitest'

import { TimezoneCombobox } from '.'

beforeAll(() => {
  // jsdom lacks these; cmdk and Base UI call them.
  globalThis.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  Element.prototype.scrollIntoView = vi.fn()
})

const renderCombobox = (value = 'Europe/Athens', onChange = vi.fn()) => {
  render(
    <>
      <span id="tz-label">Timezone</span>
      <TimezoneCombobox value={value} onChange={onChange} labelId="tz-label" />
    </>,
  )
  return onChange
}

describe('TimezoneCombobox', () => {
  it('shows the current timezone on its trigger', () => {
    renderCombobox()

    expect(
      screen.getByRole('combobox', { name: /timezone/i }),
    ).toHaveTextContent('Europe/Athens')
  })

  it('searches and picks a timezone', async () => {
    const onChange = renderCombobox()

    await userEvent.click(screen.getByRole('combobox', { name: /timezone/i }))
    await userEvent.type(
      screen.getByPlaceholderText('Search timezones…'),
      'tokyo',
    )
    await userEvent.click(screen.getByRole('option', { name: 'Asia/Tokyo' }))

    expect(onChange).toHaveBeenCalledWith('Asia/Tokyo')
  })

  it('says when nothing matches', async () => {
    renderCombobox()

    await userEvent.click(screen.getByRole('combobox', { name: /timezone/i }))
    await userEvent.type(
      screen.getByPlaceholderText('Search timezones…'),
      'nowhere-at-all',
    )

    expect(screen.getByText('No timezone found.')).toBeInTheDocument()
  })
})
