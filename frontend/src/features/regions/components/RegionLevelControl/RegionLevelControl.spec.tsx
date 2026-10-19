import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { RegionPreference } from '@/api/openapi'

import { RegionLevelControl } from './RegionLevelControl'

const france = (preference: RegionPreference = 'normal') => ({
  name: 'France',
  preference,
})

describe('RegionLevelControl', () => {
  it('renders Fewer, Normal and Priority in a group named after the region', () => {
    render(<RegionLevelControl region={france()} onChange={vi.fn()} />)

    const group = screen.getByRole('group', { name: 'France level' })
    expect(
      within(group)
        .getAllByRole('button')
        .map((button) => button.textContent),
    ).toEqual(['Fewer', 'Normal', 'Priority'])
  })

  it("marks the region's level as set", () => {
    render(<RegionLevelControl region={france('fewer')} onChange={vi.fn()} />)

    const fewer = screen.getByRole('button', { name: 'France: Fewer' })
    expect(fewer).toHaveAttribute('aria-pressed', 'true')
    expect(fewer).toHaveAttribute('data-state', 'set')
    expect(
      screen.getByRole('button', { name: 'France: Normal' }),
    ).toHaveAttribute('aria-pressed', 'false')
  })

  it('marks Normal as the default when no level is set', () => {
    render(<RegionLevelControl region={france()} onChange={vi.fn()} />)

    const normal = screen.getByRole('button', { name: 'France: Normal' })
    expect(normal).toHaveAttribute('aria-pressed', 'true')
    expect(normal).toHaveAttribute('data-state', 'default')
  })

  it('calls onChange with the clicked level', async () => {
    const onChange = vi.fn()
    render(<RegionLevelControl region={france()} onChange={onChange} />)

    await userEvent.click(screen.getByRole('button', { name: 'France: Fewer' }))
    expect(onChange).toHaveBeenCalledWith('fewer')
  })
})
