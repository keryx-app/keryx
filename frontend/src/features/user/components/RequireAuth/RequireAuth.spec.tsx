import { render, screen } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useCurrentUser } from '../../hooks/useCurrentUser'
import { RequireAuth } from './RequireAuth'

vi.mock('../../hooks/useCurrentUser', () => ({
  useCurrentUser: vi.fn(),
}))

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    useLocation: () => ({ href: '/protected?tab=billing' }),
    Navigate: ({ to, search }: { to: string; search?: { next?: string } }) => (
      <div data-testid="navigate" data-to={to} data-next={search?.next ?? ''} />
    ),
  }
})

const currentUserMock = vi.mocked(useCurrentUser)

describe('RequireAuth', () => {
  beforeEach(() => {
    currentUserMock.mockReset()
  })

  it('renders nothing while the auth check is in flight', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: true,
      isAuthenticated: false,
    })

    const { container } = render(
      <RequireAuth>
        <p>Protected content</p>
      </RequireAuth>,
    )

    expect(container).toBeEmptyDOMElement()
  })

  it('renders the children when the user is authenticated', () => {
    currentUserMock.mockReturnValue({
      user: {
        id: '1',
        email: 'jane@example.com',
        has_completed_onboarding: true,
        is_verified: true,
      },
      isLoading: false,
      isAuthenticated: true,
    })

    render(
      <RequireAuth>
        <p>Protected content</p>
      </RequireAuth>,
    )

    expect(screen.getByText('Protected content')).toBeInTheDocument()
  })

  it('redirects to /auth/login with the current location as next when unauthenticated', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: false,
      isAuthenticated: false,
    })

    render(
      <RequireAuth>
        <p>Protected content</p>
      </RequireAuth>,
    )

    expect(screen.queryByText('Protected content')).not.toBeInTheDocument()
    const redirect = screen.getByTestId('navigate')
    expect(redirect.dataset.to).toBe('/auth/login')
    expect(redirect.dataset.next).toBe('/protected?tab=billing')
  })

  it('redirects an authenticated user who has not verified their email', () => {
    currentUserMock.mockReturnValue({
      user: {
        id: '1',
        email: 'jane@example.com',
        has_completed_onboarding: true,
        is_verified: false,
      },
      isLoading: false,
      isAuthenticated: true,
    })

    render(
      <RequireAuth>
        <p>Protected content</p>
      </RequireAuth>,
    )

    expect(screen.queryByText('Protected content')).not.toBeInTheDocument()
    expect(screen.getByTestId('navigate').dataset.to).toBe('/auth/verify-email')
  })

  it('does not apply the verification gate when skipVerificationGate is set', () => {
    currentUserMock.mockReturnValue({
      user: {
        id: '1',
        email: 'jane@example.com',
        has_completed_onboarding: true,
        is_verified: false,
      },
      isLoading: false,
      isAuthenticated: true,
    })

    render(
      <RequireAuth skipVerificationGate>
        <p>Protected content</p>
      </RequireAuth>,
    )

    expect(screen.getByText('Protected content')).toBeInTheDocument()
  })

  it('redirects an authenticated user who has not completed onboarding', () => {
    currentUserMock.mockReturnValue({
      user: {
        id: '1',
        email: 'jane@example.com',
        has_completed_onboarding: false,
        is_verified: true,
      },
      isLoading: false,
      isAuthenticated: true,
    })

    render(
      <RequireAuth>
        <p>Protected content</p>
      </RequireAuth>,
    )

    expect(screen.queryByText('Protected content')).not.toBeInTheDocument()
    expect(screen.getByTestId('navigate').dataset.to).toBe('/onboarding/topics')
  })

  it('does not apply the onboarding gate when skipOnboardingGate is set', () => {
    currentUserMock.mockReturnValue({
      user: {
        id: '1',
        email: 'jane@example.com',
        has_completed_onboarding: false,
        is_verified: true,
      },
      isLoading: false,
      isAuthenticated: true,
    })

    render(
      <RequireAuth skipOnboardingGate>
        <p>Protected content</p>
      </RequireAuth>,
    )

    expect(screen.getByText('Protected content')).toBeInTheDocument()
  })

  it('prefers the verification gate over the onboarding gate when both apply', () => {
    currentUserMock.mockReturnValue({
      user: {
        id: '1',
        email: 'jane@example.com',
        has_completed_onboarding: false,
        is_verified: false,
      },
      isLoading: false,
      isAuthenticated: true,
    })

    render(
      <RequireAuth>
        <p>Protected content</p>
      </RequireAuth>,
    )

    expect(screen.getByTestId('navigate').dataset.to).toBe('/auth/verify-email')
  })
})
