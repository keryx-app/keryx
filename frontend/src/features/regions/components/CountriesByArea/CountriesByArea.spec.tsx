import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { RegionOut } from '@/api/openapi'
import { groupCountriesByArea } from '@/features/regions/utils/regionGroups'

import { CountriesByArea } from './CountriesByArea'

const region = (
  id: string,
  name: string,
  kind: RegionOut['kind'],
  parent_id: string | null = null,
): RegionOut => ({ id, name, kind, parent_id, preference: 'normal' })

const areas = groupCountriesByArea([
  region('r-europe', 'Europe', 'area'),
  region('r-asia', 'Asia Pacific', 'area'),
  region('r-france', 'France', 'country', 'r-europe'),
  region('r-japan', 'Japan', 'country', 'r-asia'),
])

describe('CountriesByArea', () => {
  it('renders one collapsed card per area under a Countries heading', () => {
    render(<CountriesByArea areas={areas} onLevelChange={vi.fn()} />)

    expect(
      screen.getByRole('heading', { name: 'Countries', level: 3 }),
    ).toBeInTheDocument()
    expect(
      screen
        .getAllByRole('heading', { level: 4 })
        .map((heading) => heading.textContent),
    ).toEqual(['Asia Pacific', 'Europe'])
    for (const name of ['Asia Pacific', 'Europe']) {
      expect(
        screen.getByRole('button', { name: `Toggle ${name}` }),
      ).toHaveAttribute('aria-expanded', 'false')
    }
  })
})
