import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { RegionOut } from '@/api/openapi'

import { AllianceList } from './AllianceList'

const alliances: RegionOut[] = [
  {
    id: 'r-eu',
    name: 'EU',
    kind: 'alliance',
    parent_id: null,
    preference: 'priority',
  },
  {
    id: 'r-nato',
    name: 'NATO',
    kind: 'alliance',
    parent_id: null,
    preference: 'normal',
  },
]

describe('AllianceList', () => {
  it('renders a level control per alliance under an Alliances heading', () => {
    render(<AllianceList alliances={alliances} onLevelChange={vi.fn()} />)

    expect(
      screen.getByRole('heading', { name: 'Alliances', level: 3 }),
    ).toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'EU level' })).toBeInTheDocument()
    expect(
      screen.getByRole('group', { name: 'NATO level' }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'EU: Priority' }),
    ).toHaveAttribute('aria-pressed', 'true')
  })

  it('passes level changes through with the alliance id', async () => {
    const onLevelChange = vi.fn()
    render(<AllianceList alliances={alliances} onLevelChange={onLevelChange} />)

    await userEvent.click(screen.getByRole('button', { name: 'NATO: Fewer' }))
    expect(onLevelChange).toHaveBeenCalledWith('r-nato', 'fewer')
  })
})
