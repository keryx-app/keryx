import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { makeBriefingItem } from '../../testFixtures'
import { BriefingPage } from '.'
import { useBriefingPage } from './useBriefingPage'

vi.mock('./useBriefingPage', () => ({ useBriefingPage: vi.fn() }))
vi.mock('../BriefingItem', () => ({
  BriefingItem: ({ number, isOpen }: { number: number; isOpen: boolean }) => (
    <p>{`Item ${number}${isOpen ? ' open' : ''}`}</p>
  ),
}))
vi.mock('../BriefingHeader', () => ({
  BriefingHeader: () => <p>Header</p>,
}))
vi.mock('../CaughtUp', () => ({ CaughtUp: () => <p>Caught up</p> }))
vi.mock('../BriefingEmpty', () => ({
  BriefingEmpty: ({ since }: { since: string | null }) => (
    <p>{`Empty since ${since}`}</p>
  ),
}))

const useBriefingPageMock = vi.mocked(useBriefingPage)

const state = (overrides = {}) => ({
  status: 'ready' as const,
  since: 'Tuesday 18:20',
  sinceWeekday: 'Tuesday',
  tiers: [
    {
      id: 'lead' as const,
      label: 'Lead',
      description: 'The biggest stories',
      items: [{ item: makeBriefingItem(), number: 1 }],
    },
  ],
  storyCount: 1,
  newCount: 1,
  remainingCount: 4,
  isOpen: () => true,
  toggleItem: vi.fn(),
  toggleAll: vi.fn(),
  canExpand: true,
  allExpanded: true,
  ...overrides,
})

describe('BriefingPage', () => {
  beforeEach(() => {
    useBriefingPageMock.mockReset()
  })

  it('renders header, tiers with items, and the end', () => {
    useBriefingPageMock.mockReturnValue(state())
    render(<BriefingPage />)

    expect(screen.getByText('Header')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Lead' })).toBeInTheDocument()
    expect(screen.getByText('Item 1 open')).toBeInTheDocument()
    expect(screen.getByText('Caught up')).toBeInTheDocument()
  })

  it('shows a loading state', () => {
    useBriefingPageMock.mockReturnValue(state({ status: 'loading' }))
    render(<BriefingPage />)
    expect(screen.getByLabelText('Loading your briefing')).toBeInTheDocument()
  })

  it('shows an error message', () => {
    useBriefingPageMock.mockReturnValue(state({ status: 'error' }))
    render(<BriefingPage />)
    expect(
      screen.getByText('We couldn’t load your briefing. Try again later.'),
    ).toBeInTheDocument()
  })

  it('shows the empty briefing', () => {
    useBriefingPageMock.mockReturnValue(state({ status: 'empty' }))
    render(<BriefingPage />)
    expect(screen.getByText('Empty since Tuesday 18:20')).toBeInTheDocument()
  })
})
