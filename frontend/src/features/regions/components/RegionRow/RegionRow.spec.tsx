import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { RegionOut, RegionPreference } from '@/api/openapi'
import type {
  InheritedLevel,
  RegionPreferenceTag,
  RegionReach,
} from '@/features/regions/components/RegionPreferences'

import { RegionRow } from './RegionRow'

const tag = (
  id: string,
  name: string,
  kind: RegionOut['kind'],
  opts: {
    explicit?: RegionPreference
    inherited?: InheritedLevel | null
    reach?: RegionReach | null
  } = {},
): RegionPreferenceTag => ({
  id,
  name,
  kind,
  parent_id: null,
  preference: opts.explicit ?? 'normal',
  explicit: opts.explicit !== undefined,
  inherited: opts.inherited ?? null,
  effective: opts.explicit ?? opts.inherited?.level ?? 'normal',
  reach: opts.reach ?? null,
})

const fromEurope = (level: RegionPreference): InheritedLevel => ({
  level,
  fromId: 'r-europe',
  fromName: 'Europe',
})

const renderRow = (
  region: RegionPreferenceTag,
  props: Partial<Parameters<typeof RegionRow>[0]> = {},
) =>
  render(
    <RegionRow
      region={region}
      onLevelChange={vi.fn()}
      onClear={vi.fn()}
      {...props}
    />,
  )

describe('RegionRow', () => {
  it('shows where an inherited level comes from and what it does', () => {
    renderRow(
      tag('r-france', 'France', 'country', {
        inherited: fromEurope('priority'),
      }),
    )

    expect(screen.getByText('Inherited from Europe')).toBeInTheDocument()
    expect(screen.getByText('More stories')).toBeInTheDocument()
  })

  it('describes a Fewer level in plain language', () => {
    renderRow(tag('r-japan', 'Japan', 'country', { explicit: 'fewer' }))
    expect(screen.getByText('Fewer stories')).toBeInTheDocument()
  })

  it('flags an override of an ancestor', () => {
    renderRow(
      tag('r-germany', 'Germany', 'country', {
        explicit: 'normal',
        inherited: fromEurope('priority'),
      }),
    )

    expect(screen.getByText('Overrides Europe')).toBeInTheDocument()
    expect(screen.getByText('Default')).toBeInTheDocument()
  })

  it('appends how far a set broad region reaches', () => {
    renderRow(
      tag('r-europe', 'Europe', 'broad_region', {
        explicit: 'priority',
        reach: { applied: 2, total: 3 },
      }),
    )

    expect(
      screen.getByText('Set here · applies to 2 of 3 countries'),
    ).toBeInTheDocument()
  })

  it('tags blocs', () => {
    renderRow(tag('r-eu', 'EU', 'bloc'))
    expect(screen.getByText('Bloc')).toBeInTheDocument()
  })

  it('renders the name as a heading when asked to, with its meta text', () => {
    renderRow(tag('r-europe', 'Europe', 'broad_region'), {
      nameAs: 'h3',
      meta: '9 countries',
    })

    expect(
      screen.getByRole('heading', { name: 'Europe', level: 3 }),
    ).toBeInTheDocument()
    expect(screen.getByText('9 countries')).toBeInTheDocument()
  })

  it('shows Clear only for a region with its own setting, and calls onClear', async () => {
    const onClear = vi.fn()
    const { rerender } = renderRow(tag('r-japan', 'Japan', 'country'), {
      onClear,
    })
    expect(
      screen.queryByRole('button', { name: 'Clear Japan' }),
    ).not.toBeInTheDocument()

    rerender(
      <RegionRow
        region={tag('r-japan', 'Japan', 'country', { explicit: 'fewer' })}
        onLevelChange={vi.fn()}
        onClear={onClear}
      />,
    )
    await userEvent.click(screen.getByRole('button', { name: 'Clear Japan' }))
    expect(onClear).toHaveBeenCalledWith('r-japan')
  })

  it('calls onLevelChange with the region id and the clicked level', async () => {
    const onLevelChange = vi.fn()
    renderRow(tag('r-japan', 'Japan', 'country'), { onLevelChange })

    await userEvent.click(
      screen.getByRole('button', { name: 'Japan: Priority' }),
    )
    expect(onLevelChange).toHaveBeenCalledWith('r-japan', 'priority')
  })
})
