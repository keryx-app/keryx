import { render, screen } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useCurrentUser } from '../../hooks/useCurrentUser'
import { RedirectAuthenticated } from './RedirectAuthenticated'

vi.mock('../../hooks/useCurrentUser', () => ({
  useCurrentUser: vi.fn(),
}))

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    Navigate: ({ to, replace }: { to: string; replace?: boolean }) => (
      <div
        data-testid="navigate"
        data-to={to}
        data-replace={String(!!replace)}
      />
    ),
  }
})

const currentUserMock = vi.mocked(useCurrentUser)

describe('RedirectAuthenticated', () => {
  beforeEach(() => {
    currentUserMock.mockReset()
  })

  it('renders the children for an anonymous visitor', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: false,
      isAuthenticated: false,
    })

    render(
      <RedirectAuthenticated to="/news">
        <p>Landing page</p>
      </RedirectAuthenticated>,
    )

    expect(screen.getByText('Landing page')).toBeInTheDocument()
    expect(screen.queryByTestId('navigate')).not.toBeInTheDocument()
  })

  it('still renders the children while the auth check is in flight and the hint says anonymous', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: true,
      isAuthenticated: false,
    })

    render(
      <RedirectAuthenticated to="/news">
        <p>Landing page</p>
      </RedirectAuthenticated>,
    )

    expect(screen.getByText('Landing page')).toBeInTheDocument()
  })

  it('redirects a signed-in visitor to the target, replacing history', () => {
    currentUserMock.mockReturnValue({
      user: {
        id: '1',
        email: 'jane@example.com',
        has_completed_onboarding: true,
      },
      isLoading: false,
      isAuthenticated: true,
    })

    render(
      <RedirectAuthenticated to="/news">
        <p>Landing page</p>
      </RedirectAuthenticated>,
    )

    expect(screen.queryByText('Landing page')).not.toBeInTheDocument()
    const redirect = screen.getByTestId('navigate')
    expect(redirect.dataset.to).toBe('/news')
    expect(redirect.dataset.replace).toBe('true')
  })

  it('redirects as soon as the hint reports a returning signed-in user, before the request resolves', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: true,
      isAuthenticated: true,
    })

    render(
      <RedirectAuthenticated to="/news">
        <p>Landing page</p>
      </RedirectAuthenticated>,
    )

    expect(screen.getByTestId('navigate').dataset.to).toBe('/news')
  })
})
