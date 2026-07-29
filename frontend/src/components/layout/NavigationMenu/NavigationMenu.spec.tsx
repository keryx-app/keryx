import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { authApi } from '@/features/user/api/authApi'
import {
  refreshCurrentUser,
  useCurrentUser,
} from '@/features/user/hooks/useCurrentUser'
import { NavigationMenu } from '.'

const { navigateMock } = vi.hoisted(() => ({
  navigateMock: vi.fn(),
}))

vi.mock('@/features/user/hooks/useCurrentUser', () => ({
  useCurrentUser: vi.fn(),
  refreshCurrentUser: vi.fn(),
}))

vi.mock('@/features/user/api/authApi', () => ({
  authApi: { authCookieLogoutAuthLogoutPost: vi.fn() },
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
const logoutMock = vi.mocked(authApi.authCookieLogoutAuthLogoutPost)
const refreshCurrentUserMock = vi.mocked(refreshCurrentUser)

describe('NavigationMenu', () => {
  beforeEach(() => {
    currentUserMock.mockReset()
    logoutMock.mockReset()
    navigateMock.mockReset()
    refreshCurrentUserMock.mockReset()
  })

  it('renders the Home link', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: false,
      isAuthenticated: false,
    })

    render(<NavigationMenu />)

    expect(screen.getByRole('link', { name: 'Home' })).toHaveAttribute(
      'href',
      '/',
    )
  })

  it('renders sign in and register links when logged out', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: false,
      isAuthenticated: false,
    })

    render(<NavigationMenu />)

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

    render(<NavigationMenu />)

    expect(screen.getByText('J')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Logout' })).toBeInTheDocument()
    expect(
      screen.queryByRole('link', { name: 'Sign In' }),
    ).not.toBeInTheDocument()
  })

  it('renders nothing on the right while the auth check is in flight', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: true,
      isAuthenticated: false,
    })

    render(<NavigationMenu />)

    expect(
      screen.queryByRole('button', { name: 'Logout' }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole('link', { name: 'Sign In' }),
    ).not.toBeInTheDocument()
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

    render(<NavigationMenu />)
    await userEvent.click(screen.getByRole('button', { name: 'Logout' }))

    expect(logoutMock).toHaveBeenCalled()
    expect(refreshCurrentUserMock).toHaveBeenCalled()
    expect(navigateMock).toHaveBeenCalledWith({ to: '/' })
  })
})
