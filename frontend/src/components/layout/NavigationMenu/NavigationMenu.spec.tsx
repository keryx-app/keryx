import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { NavigationMenu } from '.'

describe('NavigationMenu', () => {
  it('renders the nav items passed as children', () => {
    render(
      <NavigationMenu>
        <li>Nav item</li>
      </NavigationMenu>,
    )

    expect(screen.getByText('Nav item')).toBeInTheDocument()
  })

  it('renders the end slot content', () => {
    render(<NavigationMenu end={<button>Sign In</button>} />)

    expect(screen.getByRole('button', { name: 'Sign In' })).toBeInTheDocument()
  })

  it('renders the start slot content', () => {
    render(<NavigationMenu start={<span>Keryx</span>} />)

    expect(screen.getByText('Keryx')).toBeInTheDocument()
  })
})
