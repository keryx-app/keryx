import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { BREAKING_FRAME, BreakingBadge } from '.'

describe('BreakingBadge', () => {
  it('reads as "Breaking", with the siren hidden from screen readers', () => {
    render(<BreakingBadge />)

    const badge = screen.getByText('Breaking')
    expect(badge).toBeInTheDocument()
    expect(screen.getByText('🚨')).toHaveAttribute('aria-hidden', 'true')
  })

  it('takes extra classes', () => {
    render(<BreakingBadge className="ml-2" />)

    expect(screen.getByText('Breaking')).toHaveClass('ml-2')
  })

  it('frames breaking items in red in both themes', () => {
    expect(BREAKING_FRAME).toContain('border-red-500')
    expect(BREAKING_FRAME).toContain('dark:border-red-400')
  })
})
