import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { RegionOut, RegionPreference } from '@/api/openapi'
import { groupRegionsForTree } from '@/features/regions/components/RegionPreferences'
import type {
  InheritedLevel,
  RegionPreferenceTag,
  RegionReach,
} from '@/features/regions/components/RegionPreferences'

import { RegionGroupCard } from './RegionGroupCard'

const tag = (
  id: string,
  name: string,
  kind: RegionOut['kind'],
  parent_id: string | null,
  opts: {
    explicit?: RegionPreference
    inherited?: InheritedLevel | null
    reach?: RegionReach | null
  } = {},
): RegionPreferenceTag => ({
  id,
  name,
  kind,
  parent_id,
  preference: opts.explicit ?? 'normal',
  explicit: opts.explicit !== undefined,
  inherited: opts.inherited ?? null,
  effective: opts.explicit ?? opts.inherited?.level ?? 'normal',
  reach: opts.reach ?? null,
})

const fromEurope: InheritedLevel = {
  level: 'priority',
  fromId: 'r-europe',
  fromName: 'Europe',
}

const [europeGroup] = groupRegionsForTree([
  tag('r-europe', 'Europe', 'broad_region', null, {
    explicit: 'priority',
    reach: { applied: 2, total: 2 },
  }),
  tag('r-eu', 'EU', 'bloc', 'r-europe', { inherited: fromEurope }),
  tag('r-nordics', 'Nordics', 'bloc', 'r-europe', { inherited: fromEurope }),
  tag('r-france', 'France', 'country', 'r-eu', { inherited: fromEurope }),
  tag('r-norway', 'Norway', 'country', 'r-europe', { inherited: fromEurope }),
])

const renderCard = (
  props: Partial<Parameters<typeof RegionGroupCard>[0]> = {},
) =>
  render(
    <RegionGroupCard
      group={europeGroup}
      defaultOpen
      onLevelChange={vi.fn()}
      onClear={vi.fn()}
      {...props}
    />,
  )

describe('RegionGroupCard', () => {
  it("renders the broad region's own row as the card header", () => {
    renderCard()

    expect(
      screen.getByRole('heading', { name: 'Europe', level: 3 }),
    ).toBeInTheDocument()
    expect(screen.getByText('2 countries')).toBeInTheDocument()
    expect(
      screen.getByText('Set here · applies to 2 of 2 countries'),
    ).toBeInTheDocument()
  })

  it('lists blocs with their members, then the countries not in a bloc', () => {
    renderCard()

    expect(screen.getByRole('group', { name: 'EU level' })).toBeInTheDocument()
    expect(
      screen.getByRole('group', { name: 'France level' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Not in a bloc')).toBeInTheDocument()
    expect(
      screen.getByRole('group', { name: 'Norway level' }),
    ).toBeInTheDocument()
  })

  it('explains that a bloc with no countries only affects stories about the group', () => {
    renderCard()

    expect(
      screen.getByText(
        'No country belongs to Nordics. This setting only affects stories about Nordics as a group.',
      ),
    ).toBeInTheDocument()
  })

  it('starts collapsed when not open by default, and expands on toggle', async () => {
    renderCard({ defaultOpen: false })

    const toggle = screen.getByRole('button', { name: 'Toggle Europe' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    expect(
      screen.queryByRole('group', { name: 'France level' }),
    ).not.toBeInTheDocument()

    await userEvent.click(toggle)

    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    expect(
      screen.getByRole('group', { name: 'France level' }),
    ).toBeInTheDocument()
  })

  it('passes level changes and clears up with the region id', async () => {
    const onLevelChange = vi.fn()
    const onClear = vi.fn()
    renderCard({ onLevelChange, onClear })

    await userEvent.click(screen.getByRole('button', { name: 'Norway: Fewer' }))
    await userEvent.click(screen.getByRole('button', { name: 'Clear Europe' }))

    expect(onLevelChange).toHaveBeenCalledWith('r-norway', 'fewer')
    expect(onClear).toHaveBeenCalledWith('r-europe')
  })
})
