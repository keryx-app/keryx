import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import { describe, expect, it, vi } from 'vitest'

import { CaughtUp } from '.'

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    Link: ({ to, children }: { to: string; children?: ReactNode }) => (
      <a href={`${to}?tab=recent`}>{children}</a>
    ),
  }
})

describe('CaughtUp', () => {
  it('ends the briefing and points to All news', () => {
    render(<CaughtUp since="Tuesday" remainingCount={31} />)

    expect(
      screen.getByRole('heading', { name: 'You’re caught up' }),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        'That’s everything important since Tuesday. 31 other stories are in All news.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open All news' })).toHaveAttribute(
      'href',
      '/news?tab=recent',
    )
  })

  it('drops the other-stories sentence when there are none', () => {
    render(<CaughtUp since="Tuesday" remainingCount={0} />)
    expect(
      screen.getByText('That’s everything important since Tuesday.'),
    ).toBeInTheDocument()
  })

  it('uses the singular for one other story', () => {
    render(<CaughtUp since="Tuesday" remainingCount={1} />)
    expect(
      screen.getByText(
        'That’s everything important since Tuesday. 1 other story is in All news.',
      ),
    ).toBeInTheDocument()
  })
})
