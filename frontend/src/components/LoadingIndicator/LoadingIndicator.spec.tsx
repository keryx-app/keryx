import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { LoadingIndicator } from '.'

describe('LoadingIndicator', () => {
  it('renders the label next to a spinner', () => {
    render(<LoadingIndicator label="Loading news…" />)

    expect(screen.getByText('Loading news…')).toBeInTheDocument()
    expect(screen.getByRole('status', { name: 'Loading' })).toBeInTheDocument()
  })

  it('centers its content horizontally and vertically', () => {
    render(<LoadingIndicator label="Loading news…" />)

    const container = screen.getByText('Loading news…').parentElement
    expect(container).toHaveClass('items-center', 'justify-center')
  })
})
