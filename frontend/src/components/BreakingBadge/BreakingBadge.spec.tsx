import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { BREAKING_FRAME, BreakingBadge } from '.'

describe('BreakingBadge', () => {
  it('reads as "Breaking" in red text by default', () => {
    render(<BreakingBadge />)

    const badge = screen.getByText('Breaking')
    expect(badge).toHaveClass('text-red-600')
    expect(badge).not.toHaveClass('border')
  })

  it('is an outlined red chip in the chip variant', () => {
    render(<BreakingBadge variant="chip" />)

    expect(screen.getByText('Breaking')).toHaveClass(
      'rounded-full',
      'border',
      'border-red-500',
    )
  })

  it('takes extra classes', () => {
    render(<BreakingBadge className="mr-1" />)

    expect(screen.getByText('Breaking')).toHaveClass('mr-1')
  })

  it('marks breaking items with a red rule on the left in both themes', () => {
    expect(BREAKING_FRAME).toContain('shadow-[inset_3px_0_0_#ef4444]')
    expect(BREAKING_FRAME).toContain('dark:shadow-[inset_3px_0_0_#f87171]')
  })
})
