import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import {
  DropdownMenu,
  DropdownMenuContent,
} from '@/components/ui/dropdown-menu'
import { useCurrentUser } from '@/features/user/hooks/useCurrentUser'

import { AdminMenuItem } from '.'

vi.mock('@/features/user/hooks/useCurrentUser', () => ({
  useCurrentUser: vi.fn(),
}))

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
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

const renderInMenu = () =>
  render(
    <DropdownMenu defaultOpen>
      <DropdownMenuContent>
        <AdminMenuItem />
      </DropdownMenuContent>
    </DropdownMenu>,
  )

describe('AdminMenuItem', () => {
  beforeEach(() => {
    currentUserMock.mockReset()
  })

  it('renders a menu item linking to /admin/tags when signed in as a superuser', () => {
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

    renderInMenu()

    expect(
      screen.getByRole('menuitem', { name: 'Admin Panel' }),
    ).toHaveAttribute('href', '/admin/tags')
  })

  it('renders nothing when signed in as a non-superuser', () => {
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

    renderInMenu()

    expect(
      screen.queryByRole('menuitem', { name: 'Admin Panel' }),
    ).not.toBeInTheDocument()
  })

  it('renders nothing when signed out', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: false,
      isAuthenticated: false,
    })

    renderInMenu()

    expect(
      screen.queryByRole('menuitem', { name: 'Admin Panel' }),
    ).not.toBeInTheDocument()
  })
})
