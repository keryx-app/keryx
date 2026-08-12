import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { authApi } from '../../api/authApi'
import { AUTH_HINT_STORAGE_KEY } from '../../hooks/authHint'
import { refreshCurrentUser, useCurrentUser } from '../../hooks/useCurrentUser'
import { UserMenu } from '.'

const { navigateMock } = vi.hoisted(() => ({
  navigateMock: vi.fn(),
}))

vi.mock('../../hooks/useCurrentUser', () => ({
  useCurrentUser: vi.fn(),
  refreshCurrentUser: vi.fn(),
}))

vi.mock('../../api/authApi', () => ({
  authApi: { logout: vi.fn() },
}))

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    useNavigate: () => navigateMock,
    Link: ({ to, children }: { to: string; children?: ReactNode }) => (
      <a href={to}>{children}</a>
    ),
  }
})

const currentUserMock = vi.mocked(useCurrentUser)
const logoutMock = vi.mocked(authApi.logout)
const refreshCurrentUserMock = vi.mocked(refreshCurrentUser)

describe('UserMenu', () => {
  beforeEach(() => {
    currentUserMock.mockReset()
    logoutMock.mockReset()
    navigateMock.mockReset()
    refreshCurrentUserMock.mockReset()
    localStorage.clear()
  })

  it('renders sign in and register links when logged out', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: false,
      isAuthenticated: false,
    })

    render(<UserMenu />)

    expect(screen.getByRole('link', { name: 'Sign In' })).toHaveAttribute(
      'href',
      '/auth/login',
    )
    expect(screen.getByRole('link', { name: 'Register' })).toHaveAttribute(
      'href',
      '/auth/signup',
    )
    expect(screen.queryByText('Logout')).not.toBeInTheDocument()
  })

  it('renders the avatar and logout button when logged in', () => {
    currentUserMock.mockReturnValue({
      user: { id: '1', email: 'jane@example.com' },
      isLoading: false,
      isAuthenticated: true,
    })

    render(<UserMenu />)

    expect(screen.getByText('J')).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: 'Open your feed' }),
    ).toHaveAttribute('href', '/news')
    expect(screen.getByRole('button', { name: 'Logout' })).toBeInTheDocument()
    expect(
      screen.queryByRole('link', { name: 'Sign In' }),
    ).not.toBeInTheDocument()
  })

  it('renders sign in and register links while loading, if there is no auth hint yet', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: true,
      isAuthenticated: false,
    })

    render(<UserMenu />)

    expect(screen.getByRole('link', { name: 'Sign In' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Register' })).toBeInTheDocument()
  })

  it('renders the logged-in buttons while loading, when the auth hint says the user was signed in', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: true,
      isAuthenticated: true,
    })

    render(<UserMenu />)

    expect(
      screen.getByRole('link', { name: 'Open your feed' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Logout' })).toBeInTheDocument()
  })

  it('logs out and redirects to / when the logout button is clicked', async () => {
    currentUserMock.mockReturnValue({
      user: { id: '1', email: 'jane@example.com' },
      isLoading: false,
      isAuthenticated: true,
    })
    logoutMock.mockResolvedValueOnce(
      // @ts-expect-error only the resolution matters here
      { data: {} },
    )

    render(<UserMenu />)
    await userEvent.click(screen.getByRole('button', { name: 'Logout' }))

    expect(logoutMock).toHaveBeenCalled()
    expect(refreshCurrentUserMock).toHaveBeenCalled()
    expect(navigateMock).toHaveBeenCalledWith({ to: '/' })
  })

  it('clears the auth hint before refreshing the current user on logout', async () => {
    localStorage.setItem(AUTH_HINT_STORAGE_KEY, 'true')
    currentUserMock.mockReturnValue({
      user: { id: '1', email: 'jane@example.com' },
      isLoading: false,
      isAuthenticated: true,
    })
    logoutMock.mockResolvedValueOnce(
      // @ts-expect-error only the resolution matters here
      { data: {} },
    )

    render(<UserMenu />)
    await userEvent.click(screen.getByRole('button', { name: 'Logout' }))

    expect(localStorage.getItem(AUTH_HINT_STORAGE_KEY)).toBeNull()
  })
})
