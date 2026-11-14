import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { BriefingHeader } from '.'

const props = {
  since: 'Tuesday 18:20',
  storyCount: 7,
  newCount: 3,
  jumpLinks: [
    { id: 'lead' as const, label: 'Lead', count: 2 },
    { id: 'topics' as const, label: 'Your topics', count: 5 },
  ],
  canExpand: true,
  allExpanded: false,
  onToggleAll: vi.fn(),
}

describe('BriefingHeader', () => {
  it('shows the title and the since line', () => {
    render(<BriefingHeader {...props} />)

    expect(
      screen.getByRole('heading', { name: 'Here’s what you missed' }),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Since Tuesday 18:20 · 7 stories · 3 new'),
    ).toBeInTheDocument()
  })

  it('uses the singular for one story', () => {
    render(<BriefingHeader {...props} storyCount={1} newCount={0} />)
    expect(
      screen.getByText('Since Tuesday 18:20 · 1 story · 0 new'),
    ).toBeInTheDocument()
  })

  it('links to each tier with its count', () => {
    render(<BriefingHeader {...props} />)

    expect(screen.getByRole('link', { name: 'Lead 2' })).toHaveAttribute(
      'href',
      '#briefing-lead',
    )
    expect(screen.getByRole('link', { name: 'Your topics 5' })).toHaveAttribute(
      'href',
      '#briefing-topics',
    )
  })

  it('toggles Expand all / Collapse all', async () => {
    const onToggleAll = vi.fn()
    const { rerender } = render(
      <BriefingHeader {...props} onToggleAll={onToggleAll} />,
    )

    await userEvent.click(screen.getByRole('button', { name: 'Expand all' }))
    expect(onToggleAll).toHaveBeenCalled()

    rerender(<BriefingHeader {...props} allExpanded />)
    expect(
      screen.getByRole('button', { name: 'Collapse all' }),
    ).toBeInTheDocument()
  })

  it('hides Expand all when nothing can expand', () => {
    render(<BriefingHeader {...props} canExpand={false} />)
    expect(
      screen.queryByRole('button', { name: 'Expand all' }),
    ).not.toBeInTheDocument()
  })
})
