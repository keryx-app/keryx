import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { BriefingTier } from '.'

describe('BriefingTier', () => {
  it('is a region named after the tier, with its description', () => {
    render(
      <BriefingTier
        id="world"
        label="Around the world"
        description="Big stories outside your topics"
      >
        <p>Item</p>
      </BriefingTier>,
    )

    const region = screen.getByRole('region', { name: 'Around the world' })
    expect(region).toHaveAttribute('id', 'briefing-world')
    expect(
      screen.getByText('Big stories outside your topics'),
    ).toBeInTheDocument()
    expect(screen.getByText('Item')).toBeInTheDocument()
  })
})
