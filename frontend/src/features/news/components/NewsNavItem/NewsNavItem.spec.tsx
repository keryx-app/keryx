import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import {
  NavigationMenu,
  NavigationMenuList,
} from '@/components/ui/navigation-menu'
import { useCurrentUser } from '@/features/user/hooks/useCurrentUser'

import { NewsNavItem } from '.'

vi.mock('@/features/user/hooks/useCurrentUser', () => ({
  useCurrentUser: vi.fn(),
}))

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    Link: ({ to, children }: { to: string; children?: ReactNode }) => (
      <a href={to}>{children}</a>
    ),
  }
})

const currentUserMock = vi.mocked(useCurrentUser)

describe('NewsNavItem', () => {
  beforeEach(() => {
    currentUserMock.mockReset()
  })

  it('renders a link to /news when signed in', () => {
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
      <NavigationMenu>
        <NavigationMenuList>
          <NewsNavItem />
        </NavigationMenuList>
      </NavigationMenu>,
    )

    expect(screen.getByRole('link', { name: 'News' })).toHaveAttribute(
      'href',
      '/news',
    )
  })

  it('renders nothing when signed out', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: false,
      isAuthenticated: false,
    })

    const { container } = render(<NewsNavItem />)

    expect(container).toBeEmptyDOMElement()
  })

  it('renders nothing while the auth check is in flight', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: true,
      isAuthenticated: false,
    })

    const { container } = render(<NewsNavItem />)

    expect(container).toBeEmptyDOMElement()
  })
})
