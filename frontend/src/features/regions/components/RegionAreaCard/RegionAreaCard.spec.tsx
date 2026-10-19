import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { RegionOut, RegionPreference } from '@/api/openapi'
import { groupCountriesByArea } from '@/features/regions/utils/regionGroups'

import { RegionAreaCard } from './RegionAreaCard'

const region = (
  id: string,
  name: string,
  kind: RegionOut['kind'],
  parent_id: string | null = null,
  preference: RegionPreference = 'normal',
): RegionOut => ({ id, name, kind, parent_id, preference })

const [europe] = groupCountriesByArea([
  region('r-europe', 'Europe', 'area'),
  region('r-france', 'France', 'country', 'r-europe', 'priority'),
  region('r-germany', 'Germany', 'country', 'r-europe'),
])

const renderCard = (onLevelChange = vi.fn()) =>
  render(<RegionAreaCard group={europe} onLevelChange={onLevelChange} />)

describe('RegionAreaCard', () => {
  it('shows the area name and how many of its countries are set', () => {
    renderCard()

    expect(
      screen.getByRole('heading', { name: 'Europe', level: 4 }),
    ).toBeInTheDocument()
    expect(screen.getByText('2 countries · 1 set')).toBeInTheDocument()
  })

  it('has no level control for the area itself', () => {
    renderCard()
    expect(
      screen.queryByRole('group', { name: 'Europe level' }),
    ).not.toBeInTheDocument()
  })

  it('starts collapsed and lists its countries once opened', async () => {
    renderCard()
    expect(
      screen.queryByRole('group', { name: 'France level' }),
    ).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Toggle Europe' }))

    expect(
      screen.getByRole('group', { name: 'France level' }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('group', { name: 'Germany level' }),
    ).toBeInTheDocument()
  })

  it('passes level changes through with the country id', async () => {
    const onLevelChange = vi.fn()
    renderCard(onLevelChange)
    await userEvent.click(screen.getByRole('button', { name: 'Toggle Europe' }))

    await userEvent.click(
      screen.getByRole('button', { name: 'Germany: Fewer' }),
    )
    expect(onLevelChange).toHaveBeenCalledWith('r-germany', 'fewer')
  })

  it('omits the set count when nothing in the area is set, and says "country" for one', () => {
    const [asia] = groupCountriesByArea([
      region('r-asia', 'Asia Pacific', 'area'),
      region('r-japan', 'Japan', 'country', 'r-asia'),
    ])
    render(<RegionAreaCard group={asia} onLevelChange={vi.fn()} />)

    expect(screen.getByText('1 country')).toBeInTheDocument()
  })
})
