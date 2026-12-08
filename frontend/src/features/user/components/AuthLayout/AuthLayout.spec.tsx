import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { AuthLayout } from './AuthLayout'

const renderLayout = () =>
  render(
    <AuthLayout
      title="Log in"
      subtitle="Welcome back."
      footer={<a href="/auth/signup">Create an account</a>}
    >
      <form aria-label="Login form" />
    </AuthLayout>,
  )

describe('AuthLayout', () => {
  it('shows the title, subtitle, form and footer', () => {
    renderLayout()

    expect(
      screen.getByRole('heading', { level: 1, name: 'Log in' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Welcome back.')).toBeInTheDocument()
    expect(screen.getByRole('form', { name: 'Login form' })).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: 'Create an account' }),
    ).toHaveAttribute('href', '/auth/signup')
  })

  it('tells the reader what Keryx does', () => {
    renderLayout()

    const about = screen.getByRole('region', { name: 'About Keryx' })
    expect(about).toHaveTextContent(
      'The news that matters to you, all in one feed.',
    )
    const features = within(about).getAllByRole('listitem')
    expect(features).toHaveLength(3)
    expect(features[0]).toHaveTextContent(
      'Top stories, ranked by how many publishers cover them',
    )
    expect(features[1]).toHaveTextContent(
      'A short TLDR of where long-running stories stand',
    )
    expect(features[2]).toHaveTextContent(
      'Your feed, tuned to the topics and regions you follow',
    )
  })

  it('keeps the form before the brand panel for screen readers and phones', () => {
    renderLayout()

    const heading = screen.getByRole('heading', { level: 1 })
    const about = screen.getByRole('region', { name: 'About Keryx' })
    expect(
      heading.compareDocumentPosition(about) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
  })
})
