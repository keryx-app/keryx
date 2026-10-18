import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { RegionOut, RegionPreference } from '@/api/openapi'
import { groupRegionsForTree } from '@/features/regions/components/RegionPreferences'
import type { RegionPreferenceTag } from '@/features/regions/components/RegionPreferences'

import { RegionTree } from './RegionTree'

const tag = (
  id: string,
  name: string,
  kind: RegionOut['kind'],
  parent_id: string | null,
  explicit?: RegionPreference,
): RegionPreferenceTag => ({
  id,
  name,
  kind,
  parent_id,
  preference: explicit ?? 'normal',
  explicit: explicit !== undefined,
  inherited: null,
  effective: explicit ?? 'normal',
  reach: null,
})

const renderTree = (regions: RegionPreferenceTag[], isLoading = false) =>
  render(
    <RegionTree
      groups={groupRegionsForTree(regions)}
      isLoading={isLoading}
      onLevelChange={vi.fn()}
      onClear={vi.fn()}
    />,
  )

describe('RegionTree', () => {
  it('shows a loading message while regions load', () => {
    renderTree([], true)
    expect(screen.getByText('Loading regions…')).toBeInTheDocument()
  })

  it('explains set and inherited levels in a legend', () => {
    renderTree([tag('r-europe', 'Europe', 'broad_region', null)])

    expect(screen.getByText('Set here')).toBeInTheDocument()
    expect(
      screen.getByText('Inherited from a broader region'),
    ).toBeInTheDocument()
    expect(screen.queryByText('+1.0 / 0.0 / −0.5')).not.toBeInTheDocument()
  })

  it('opens the cards that contain a region with its own setting', () => {
    renderTree([
      tag('r-asia', 'Asia Pacific', 'broad_region', null),
      tag('r-japan', 'Japan', 'country', 'r-asia'),
      tag('r-europe', 'Europe', 'broad_region', null),
      tag('r-france', 'France', 'country', 'r-europe', 'fewer'),
    ])

    expect(
      screen.getByRole('button', { name: 'Toggle Europe' }),
    ).toHaveAttribute('aria-expanded', 'true')
    expect(
      screen.getByRole('button', { name: 'Toggle Asia Pacific' }),
    ).toHaveAttribute('aria-expanded', 'false')
  })

  it('opens only the first card when nothing is set anywhere', () => {
    renderTree([
      tag('r-europe', 'Europe', 'broad_region', null),
      tag('r-asia', 'Asia Pacific', 'broad_region', null),
    ])

    expect(
      screen.getByRole('button', { name: 'Toggle Asia Pacific' }),
    ).toHaveAttribute('aria-expanded', 'true')
    expect(
      screen.getByRole('button', { name: 'Toggle Europe' }),
    ).toHaveAttribute('aria-expanded', 'false')
  })
})
