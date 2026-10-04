import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useHidePaywalledToggle } from './useHidePaywalledToggle'
import { HidePaywalledToggle } from '.'

vi.mock('./useHidePaywalledToggle', () => ({
  useHidePaywalledToggle: vi.fn(),
}))

const useHidePaywalledToggleMock = vi.mocked(useHidePaywalledToggle)

describe('HidePaywalledToggle', () => {
  const toggle = vi.fn()

  beforeEach(() => {
    toggle.mockReset()
    useHidePaywalledToggleMock.mockReturnValue({ hidePaywalled: false, toggle })
  })

  it('renders an unchecked switch labeled "Hide paywalled" by default', () => {
    render(<HidePaywalledToggle />)

    expect(
      screen.getByRole('switch', { name: 'Hide paywalled' }),
    ).not.toBeChecked()
  })

  it('renders a checked switch when hidePaywalled is true', () => {
    useHidePaywalledToggleMock.mockReturnValue({ hidePaywalled: true, toggle })

    render(<HidePaywalledToggle />)

    expect(screen.getByRole('switch', { name: 'Hide paywalled' })).toBeChecked()
  })

  it('calls toggle with the new checked state when clicked', async () => {
    const user = userEvent.setup()
    render(<HidePaywalledToggle />)

    await user.click(screen.getByRole('switch', { name: 'Hide paywalled' }))

    // Base UI's onCheckedChange also passes a second eventDetails argument,
    // so only the checked value itself is asserted here.
    expect(toggle.mock.calls[0]?.[0]).toBe(true)
  })
})
