import { render, screen } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useCurrentUser } from '../../hooks/useCurrentUser'
import { RequireSuperuser } from './RequireSuperuser'

vi.mock('../../hooks/useCurrentUser', () => ({
  useCurrentUser: vi.fn(),
}))

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    useLocation: () => ({ href: '/admin?tab=sources' }),
    Navigate: ({ to, search }: { to: string; search?: { next: string } }) => (
      <div data-testid="navigate" data-to={to} data-next={search?.next} />
    ),
  }
})

const currentUserMock = vi.mocked(useCurrentUser)

describe('RequireSuperuser', () => {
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
      <RequireSuperuser>
        <p>Admin content</p>
      </RequireSuperuser>,
    )

    expect(container).toBeEmptyDOMElement()
  })

  it('renders the children when the user is a superuser', () => {
    currentUserMock.mockReturnValue({
      user: {
        id: '1',
        email: 'jane@example.com',
        is_superuser: true,
        has_completed_onboarding: true,
      },
      isLoading: false,
      isAuthenticated: true,
    })

    render(
      <RequireSuperuser>
        <p>Admin content</p>
      </RequireSuperuser>,
    )

    expect(screen.getByText('Admin content')).toBeInTheDocument()
  })

  it('redirects to /auth/login with the current location as next when unauthenticated', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: false,
      isAuthenticated: false,
    })

    render(
      <RequireSuperuser>
        <p>Admin content</p>
      </RequireSuperuser>,
    )

    expect(screen.queryByText('Admin content')).not.toBeInTheDocument()
    const redirect = screen.getByTestId('navigate')
    expect(redirect.dataset.to).toBe('/auth/login')
    expect(redirect.dataset.next).toBe('/admin?tab=sources')
  })

  it('redirects a signed-in non-superuser to /news', () => {
    currentUserMock.mockReturnValue({
      user: {
        id: '1',
        email: 'jane@example.com',
        is_superuser: false,
        has_completed_onboarding: true,
      },
      isLoading: false,
      isAuthenticated: true,
    })

    render(
      <RequireSuperuser>
        <p>Admin content</p>
      </RequireSuperuser>,
    )

    expect(screen.queryByText('Admin content')).not.toBeInTheDocument()
    const redirect = screen.getByTestId('navigate')
    expect(redirect.dataset.to).toBe('/news')
  })
})
