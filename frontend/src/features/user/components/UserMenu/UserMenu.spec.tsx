import type { ReactNode } from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import userEvent from '@testing-library/user-event'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { DropdownMenuItem } from '@/components/ui/dropdown-menu'
import { refreshCurrentUser, useCurrentUser } from '@/hooks/useCurrentUser'
import { AUTH_HINT_STORAGE_KEY } from '@/utils/authHint'

import { authApi } from '../../api/authApi'
import { UserMenu } from '.'

const { navigateMock } = vi.hoisted(() => ({
  navigateMock: vi.fn(),
}))

vi.mock('@/hooks/useCurrentUser', () => ({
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
    Link: ({
      to,
      children,
      ...props
    }: { to: string; children?: ReactNode } & Record<string, unknown>) => (
      <a href={to} {...props}>
        {children}
      </a>
    ),
  }
})

const currentUserMock = vi.mocked(useCurrentUser)
const logoutMock = vi.mocked(authApi.logout)
const refreshCurrentUserMock = vi.mocked(refreshCurrentUser)

const renderWithClient = (ui: ReactNode) =>
  render(
    <QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>,
  )

const openMenu = async (triggerName: string) => {
  const trigger = screen.getByRole('button', { name: triggerName })
  await userEvent.click(trigger)
  // Base UI's Menu.Trigger opens on a requestAnimationFrame-deferred click
  // handler, so the popup isn't mounted yet immediately after `click()`
  // resolves -- wait for it before querying its contents.
  await waitFor(() => expect(trigger).toHaveAttribute('aria-expanded', 'true'))
}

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

    renderWithClient(<UserMenu />)

    expect(screen.getByRole('button', { name: 'Sign In' })).toHaveAttribute(
      'href',
      '/auth/login',
    )
    expect(screen.getByRole('button', { name: 'Register' })).toHaveAttribute(
      'href',
      '/auth/signup',
    )
    expect(screen.getAllByRole('button')).toHaveLength(2)
  })

  it('renders the account menu trigger and logout item when logged in', async () => {
    currentUserMock.mockReturnValue({
      user: {
        id: '1',
        email: 'jane@example.com',
        has_completed_onboarding: true,
      },
      isLoading: false,
      isAuthenticated: true,
    })

    renderWithClient(<UserMenu />)
    await openMenu('Account')

    expect(screen.getByRole('menuitem', { name: 'My Feed' })).toHaveAttribute(
      'href',
      '/news',
    )
    expect(screen.getByRole('menuitem', { name: 'Logout' })).toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Sign In' }),
    ).not.toBeInTheDocument()
  })

  it('renders a Preferences item in the menu', async () => {
    currentUserMock.mockReturnValue({
      user: {
        id: '1',
        email: 'jane@example.com',
        has_completed_onboarding: true,
      },
      isLoading: false,
      isAuthenticated: true,
    })

    renderWithClient(<UserMenu />)
    await openMenu('Account')

    expect(
      screen.getByRole('menuitem', { name: 'Preferences' }),
    ).toHaveAttribute('href', '/settings/preferences')
  })

  it('renders the menuItems slot inside the account menu', async () => {
    currentUserMock.mockReturnValue({
      user: {
        id: '1',
        email: 'jane@example.com',
        has_completed_onboarding: true,
      },
      isLoading: false,
      isAuthenticated: true,
    })

    renderWithClient(
      <UserMenu menuItems={<DropdownMenuItem>Extra item</DropdownMenuItem>} />,
    )
    await openMenu('Account')

    expect(
      screen.getByRole('menuitem', { name: 'Extra item' }),
    ).toBeInTheDocument()
  })

  it('renders sign in and register links while loading, if there is no auth hint yet', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: true,
      isAuthenticated: false,
    })

    renderWithClient(<UserMenu />)

    expect(screen.getByRole('button', { name: 'Sign In' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Register' })).toBeInTheDocument()
  })

  it('renders the logged-in buttons while loading, when the auth hint says the user was signed in', async () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: true,
      isAuthenticated: true,
    })

    renderWithClient(<UserMenu />)
    await openMenu('Account')

    expect(
      screen.getByRole('menuitem', { name: 'My Feed' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('menuitem', { name: 'Logout' })).toBeInTheDocument()
  })

  it('logs out and redirects to / when the logout item is clicked', async () => {
    currentUserMock.mockReturnValue({
      user: {
        id: '1',
        email: 'jane@example.com',
        has_completed_onboarding: true,
      },
      isLoading: false,
      isAuthenticated: true,
    })
    logoutMock.mockResolvedValueOnce(
      // @ts-expect-error only the resolution matters here
      { data: {} },
    )

    renderWithClient(<UserMenu />)
    await openMenu('Account')
    await userEvent.click(screen.getByRole('menuitem', { name: 'Logout' }))

    expect(logoutMock).toHaveBeenCalled()
    expect(refreshCurrentUserMock).toHaveBeenCalled()
    expect(navigateMock).toHaveBeenCalledWith({ to: '/' })
  })

  it('clears the cached query data on logout', async () => {
    currentUserMock.mockReturnValue({
      user: {
        id: '1',
        email: 'jane@example.com',
        has_completed_onboarding: true,
      },
      isLoading: false,
      isAuthenticated: true,
    })
    logoutMock.mockResolvedValueOnce(
      // @ts-expect-error only the resolution matters here
      { data: {} },
    )
    const queryClient = new QueryClient()
    queryClient.setQueryData(['top-stories'], { items: [] })

    render(
      <QueryClientProvider client={queryClient}>
        <UserMenu />
      </QueryClientProvider>,
    )
    await openMenu('Account')
    await userEvent.click(screen.getByRole('menuitem', { name: 'Logout' }))

    await waitFor(() =>
      expect(queryClient.getQueryData(['top-stories'])).toBeUndefined(),
    )
  })

  it('clears the auth hint before refreshing the current user on logout', async () => {
    localStorage.setItem(AUTH_HINT_STORAGE_KEY, 'true')
    currentUserMock.mockReturnValue({
      user: {
        id: '1',
        email: 'jane@example.com',
        has_completed_onboarding: true,
      },
      isLoading: false,
      isAuthenticated: true,
    })
    logoutMock.mockResolvedValueOnce(
      // @ts-expect-error only the resolution matters here
      { data: {} },
    )

    renderWithClient(<UserMenu />)
    await openMenu('Account')
    await userEvent.click(screen.getByRole('menuitem', { name: 'Logout' }))

    expect(localStorage.getItem(AUTH_HINT_STORAGE_KEY)).toBeNull()
  })
})
