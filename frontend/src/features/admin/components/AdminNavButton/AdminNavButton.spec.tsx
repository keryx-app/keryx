import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useCurrentUser } from '@/features/user/hooks/useCurrentUser'

import { AdminNavButton } from '.'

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

describe('AdminNavButton', () => {
  beforeEach(() => {
    currentUserMock.mockReset()
  })

  it('renders a link to /admin/tags when signed in as a superuser', () => {
    currentUserMock.mockReturnValue({
      user: { id: '1', email: 'jane@example.com', is_superuser: true },
      isLoading: false,
      isAuthenticated: true,
    })

    render(<AdminNavButton />)

    expect(
      screen.getByRole('link', { name: 'Admin interface' }),
    ).toHaveAttribute('href', '/admin/tags')
  })

  it('renders nothing when signed in as a non-superuser', () => {
    currentUserMock.mockReturnValue({
      user: { id: '1', email: 'jane@example.com', is_superuser: false },
      isLoading: false,
      isAuthenticated: true,
    })

    const { container } = render(<AdminNavButton />)

    expect(container).toBeEmptyDOMElement()
  })

  it('renders nothing when signed out', () => {
    currentUserMock.mockReturnValue({
      user: null,
      isLoading: false,
      isAuthenticated: false,
    })

    const { container } = render(<AdminNavButton />)

    expect(container).toBeEmptyDOMElement()
  })
})
