import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import { describe, expect, it, vi } from 'vitest'

import { BriefingEmpty } from '.'

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    Link: ({ to, children }: { to: string; children?: ReactNode }) => (
      <a href={`${to}?tab=recent`}>{children}</a>
    ),
  }
})

describe('BriefingEmpty', () => {
  it('says nothing is new since the window start', () => {
    render(<BriefingEmpty since="Tuesday 18:20" />)
    expect(
      screen.getByText('Nothing new since Tuesday 18:20'),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: 'Open All news' }),
    ).toBeInTheDocument()
  })

  it('falls back when there is no briefing at all', () => {
    render(<BriefingEmpty since={null} />)
    expect(screen.getByText('Nothing new yet')).toBeInTheDocument()
  })
})
