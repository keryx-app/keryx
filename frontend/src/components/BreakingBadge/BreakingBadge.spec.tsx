import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { BREAKING_FRAME, BreakingBadge } from '.'

describe('BreakingBadge', () => {
  it('reads as "Breaking" in an outlined red pill', () => {
    render(<BreakingBadge />)

    const badge = screen.getByText('Breaking')
    expect(badge).toHaveClass('border-red-600', 'text-red-600')
    expect(badge).not.toHaveClass('bg-red-600')
  })

  it('takes extra classes', () => {
    render(<BreakingBadge className="ml-2" />)

    expect(screen.getByText('Breaking')).toHaveClass('ml-2')
  })

  it('marks breaking items with a faint red wash in both themes', () => {
    expect(BREAKING_FRAME).toContain('bg-red-500/[0.06]')
    expect(BREAKING_FRAME).toContain('dark:bg-red-400/[0.09]')
  })
})
