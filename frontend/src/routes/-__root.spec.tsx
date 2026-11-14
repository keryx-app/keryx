import type { ReactNode } from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useCurrentUser } from '@/hooks/useCurrentUser'

import { Route } from './__root'

vi.mock('@/hooks/useCurrentUser', () => ({
  useCurrentUser: vi.fn(),
  refreshCurrentUser: vi.fn(),
}))

// The devtools need a live router and aren't what's under test.
vi.mock('@tanstack/react-devtools', () => ({ TanStackDevtools: () => null }))
vi.mock('@tanstack/react-router-devtools', () => ({
  TanStackRouterDevtoolsPanel: () => null,
}))

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    Outlet: () => null,
    useNavigate: () => vi.fn(),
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

const renderRoot = () => {
  const Root = Route.options.component!
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <Root />
    </QueryClientProvider>,
  )
}

const openAccountMenu = async () => {
  const trigger = screen.getByRole('button', { name: 'Account' })
  await userEvent.click(trigger)
  // Base UI opens the menu on a requestAnimationFrame-deferred handler.
  await waitFor(() => expect(trigger).toHaveAttribute('aria-expanded', 'true'))
}

const signedInAs = (isSuperuser: boolean) =>
  currentUserMock.mockReturnValue({
    user: {
      id: '1',
      email: 'jane@example.com',
      is_superuser: isSuperuser,
      has_completed_onboarding: true,
    },
    isLoading: false,
    isAuthenticated: true,
  })

describe('root route', () => {
  beforeEach(() => {
    currentUserMock.mockReset()
  })

  it('shows the Admin Panel item in the account menu for a superuser', async () => {
    signedInAs(true)

    renderRoot()
    await openAccountMenu()

    expect(
      screen.getByRole('menuitem', { name: 'Admin Panel' }),
    ).toHaveAttribute('href', '/admin/tags')
  })

  it('hides the Admin Panel item for a non-superuser', async () => {
    signedInAs(false)

    renderRoot()
    await openAccountMenu()

    expect(
      screen.queryByRole('menuitem', { name: 'Admin Panel' }),
    ).not.toBeInTheDocument()
  })
})
