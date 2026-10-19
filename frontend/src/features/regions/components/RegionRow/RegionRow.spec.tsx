import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { RegionOut, RegionPreference } from '@/api/openapi'

import { RegionRow } from './RegionRow'

const region = (
  name: string,
  preference: RegionPreference = 'normal',
  kind: RegionOut['kind'] = 'country',
): RegionOut => ({
  id: `r-${name.toLowerCase()}`,
  name,
  kind,
  parent_id: null,
  preference,
})

describe('RegionRow', () => {
  it.each([
    ['priority', 'More stories'],
    ['normal', 'Default'],
    ['fewer', 'Fewer stories'],
  ] as const)('describes %s as "%s"', (preference, effect) => {
    render(
      <RegionRow
        region={region('France', preference)}
        onLevelChange={vi.fn()}
      />,
    )
    expect(screen.getByText(effect)).toBeInTheDocument()
  })

  it('emphasises the name once a level is set', () => {
    render(
      <RegionRow region={region('France', 'fewer')} onLevelChange={vi.fn()} />,
    )
    expect(screen.getByText('France')).toHaveClass('font-semibold')
  })

  it('keeps the name plain at Normal', () => {
    render(<RegionRow region={region('France')} onLevelChange={vi.fn()} />)
    expect(screen.getByText('France')).not.toHaveClass('font-semibold')
  })

  it("calls onLevelChange with the region's id and the clicked level", async () => {
    const onLevelChange = vi.fn()
    render(
      <RegionRow
        region={region('EU', 'normal', 'alliance')}
        onLevelChange={onLevelChange}
      />,
    )

    await userEvent.click(screen.getByRole('button', { name: 'EU: Priority' }))
    expect(onLevelChange).toHaveBeenCalledWith('r-eu', 'priority')
  })
})
