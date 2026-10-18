import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { RegionPreference } from '@/api/openapi'
import type {
  InheritedLevel,
  RegionPreferenceTag,
} from '@/features/regions/components/RegionPreferences'

import { RegionLevelControl } from './RegionLevelControl'

const tag = (
  opts: { explicit?: RegionPreference; inherited?: InheritedLevel | null } = {},
): RegionPreferenceTag => ({
  id: 'r-france',
  name: 'France',
  kind: 'country',
  parent_id: 'r-eu',
  preference: opts.explicit ?? 'normal',
  explicit: opts.explicit !== undefined,
  inherited: opts.inherited ?? null,
  effective: opts.explicit ?? opts.inherited?.level ?? 'normal',
  reach: null,
})

const fromEurope = (level: RegionPreference): InheritedLevel => ({
  level,
  fromId: 'r-europe',
  fromName: 'Europe',
})

describe('RegionLevelControl', () => {
  it('renders Fewer, Normal and Priority in a group named after the region', () => {
    render(<RegionLevelControl region={tag()} onChange={vi.fn()} />)

    const group = screen.getByRole('group', { name: 'France level' })
    expect(
      within(group)
        .getAllByRole('button')
        .map((button) => button.textContent),
    ).toEqual(['Fewer', 'Normal', 'Priority'])
  })

  it("marks the region's own level as set", () => {
    render(
      <RegionLevelControl
        region={tag({ explicit: 'fewer' })}
        onChange={vi.fn()}
      />,
    )

    const fewer = screen.getByRole('button', { name: 'France: Fewer' })
    expect(fewer).toHaveAttribute('aria-pressed', 'true')
    expect(fewer).toHaveAttribute('data-state', 'set')
    expect(
      screen.getByRole('button', { name: 'France: Priority' }),
    ).toHaveAttribute('aria-pressed', 'false')
  })

  it('marks an inherited level as inherited, not set', () => {
    render(
      <RegionLevelControl
        region={tag({ inherited: fromEurope('priority') })}
        onChange={vi.fn()}
      />,
    )

    const priority = screen.getByRole('button', { name: 'France: Priority' })
    expect(priority).toHaveAttribute('aria-pressed', 'true')
    expect(priority).toHaveAttribute('data-state', 'inherited')
  })

  it('marks Normal as the default when nothing is set anywhere', () => {
    render(<RegionLevelControl region={tag()} onChange={vi.fn()} />)

    expect(
      screen.getByRole('button', { name: 'France: Normal' }),
    ).toHaveAttribute('data-state', 'default')
  })

  it('calls onChange with the clicked level', async () => {
    const onChange = vi.fn()
    render(<RegionLevelControl region={tag()} onChange={onChange} />)

    await userEvent.click(screen.getByRole('button', { name: 'France: Fewer' }))
    expect(onChange).toHaveBeenCalledWith('fewer')
  })
})
