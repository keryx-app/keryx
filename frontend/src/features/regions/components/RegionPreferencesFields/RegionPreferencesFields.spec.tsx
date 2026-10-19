import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { RegionOut, RegionPreference } from '@/api/openapi'
import {
  groupCountriesByArea,
  listAlliances,
} from '@/features/regions/utils/regionGroups'

import { RegionPreferencesFields } from '.'

const region = (
  id: string,
  name: string,
  kind: RegionOut['kind'],
  parent_id: string | null = null,
  preference: RegionPreference = 'normal',
): RegionOut => ({ id, name, kind, parent_id, preference })

const catalog = [
  region('r-europe', 'Europe', 'area'),
  region('r-eu', 'EU', 'alliance', null, 'priority'),
  region('r-france', 'France', 'country', 'r-europe'),
]

const renderFields = (
  overrides: Partial<Parameters<typeof RegionPreferencesFields>[0]> = {},
) =>
  render(
    <RegionPreferencesFields
      alliances={listAlliances(catalog)}
      areas={groupCountriesByArea(catalog)}
      isLoading={false}
      onLevelChange={vi.fn()}
      {...overrides}
    />,
  )

describe('RegionPreferencesFields', () => {
  it('renders alliances, then countries grouped by area', () => {
    renderFields()

    const headings = screen
      .getAllByRole('heading', { level: 3 })
      .map((h) => h.textContent)
    expect(headings).toEqual(['Alliances', 'Countries'])
    expect(
      screen.getByRole('heading', { name: 'Europe', level: 4 }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'EU: Priority' }),
    ).toHaveAttribute('aria-pressed', 'true')
  })

  it('shows only a loading message while loading', () => {
    renderFields({ isLoading: true })

    expect(screen.getByText('Loading regions…')).toBeInTheDocument()
    expect(
      screen.queryByRole('heading', { name: 'Alliances' }),
    ).not.toBeInTheDocument()
  })

  it('passes alliance and country level changes through', async () => {
    const onLevelChange = vi.fn()
    renderFields({ onLevelChange })

    await userEvent.click(screen.getByRole('button', { name: 'EU: Fewer' }))
    await userEvent.click(screen.getByRole('button', { name: 'Toggle Europe' }))
    await userEvent.click(screen.getByRole('button', { name: 'France: Fewer' }))

    expect(onLevelChange).toHaveBeenCalledWith('r-eu', 'fewer')
    expect(onLevelChange).toHaveBeenCalledWith('r-france', 'fewer')
  })
})
