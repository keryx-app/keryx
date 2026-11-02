import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { SummaryQuota } from '.'

const quota = {
  can_generate: true,
  used: 3,
  limit: 10,
  resets_at: '2026-12-01T00:00:00Z',
}

describe('SummaryQuota', () => {
  it('shows how many generations are left this month', () => {
    render(<SummaryQuota quota={quota} />)

    expect(screen.getByText('7 of 10 left this month')).toBeInTheDocument()
  })

  it('shows the reset date once the limit is reached', () => {
    render(<SummaryQuota quota={{ ...quota, can_generate: false, used: 10 }} />)

    expect(
      screen.getByText('Monthly limit reached · resets Dec 1'),
    ).toBeInTheDocument()
  })

  it('never shows a negative remaining count', () => {
    render(<SummaryQuota quota={{ ...quota, used: 12 }} />)

    expect(screen.getByText('0 of 10 left this month')).toBeInTheDocument()
  })
})
