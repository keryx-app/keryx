import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { SeenSummary } from './SeenSummary'

const SEEN_AT = '2026-11-20T12:00:00Z'

const NEW = {
  first_seen_at: '2026-11-21T08:00:00Z',
  last_updated_at: '2026-11-21T09:00:00Z',
  period_updates: [
    {
      id: 'u-2026-11-21T09:00:00Z',
      headline: 'Update',
      summary: null,
      date: '2026-11-21T09:00:00Z',
      publisher_count: 1,
    },
  ],
}
const UPDATED = {
  first_seen_at: '2026-11-19T08:00:00Z',
  last_updated_at: '2026-11-22T09:00:00Z',
  period_updates: [
    {
      id: 'u-2026-11-22T09:00:00Z',
      headline: 'Update',
      summary: null,
      date: '2026-11-22T09:00:00Z',
      publisher_count: 1,
    },
  ],
}
const SEEN = {
  first_seen_at: '2026-11-17T08:00:00Z',
  last_updated_at: '2026-11-18T09:00:00Z',
  period_updates: [
    {
      id: 'u-2026-11-18T09:00:00Z',
      headline: 'Update',
      summary: null,
      date: '2026-11-18T09:00:00Z',
      publisher_count: 1,
    },
  ],
}

const renderSummary = (
  items: (typeof NEW)[],
  previousSeenAt: string | null = SEEN_AT,
) =>
  render(
    <SeenSummary
      items={items}
      previousSeenAt={previousSeenAt}
      timeZone="UTC"
    />,
  )

describe('SeenSummary', () => {
  it('shows new and updated counts since the previous visit', () => {
    renderSummary([NEW, NEW, UPDATED, SEEN])

    expect(screen.getByRole('status')).toHaveTextContent(
      '2 new · 1 updated since Fri 20 Nov',
    )
  })

  it('leaves out a zero updated count', () => {
    renderSummary([NEW, SEEN])

    expect(screen.getByRole('status')).toHaveTextContent(
      '1 new since Fri 20 Nov',
    )
  })

  it('leaves out a zero new count', () => {
    renderSummary([UPDATED])

    expect(screen.getByRole('status')).toHaveTextContent(
      '1 updated since Fri 20 Nov',
    )
  })

  it('says nothing is new when both counts are zero', () => {
    renderSummary([SEEN])

    expect(screen.getByRole('status')).toHaveTextContent(
      'Nothing new since Fri 20 Nov',
    )
  })

  it('is hidden for a first-time reader', () => {
    renderSummary([NEW, UPDATED], null)

    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })
})
