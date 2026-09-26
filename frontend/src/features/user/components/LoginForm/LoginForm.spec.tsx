import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { authApi } from '../../api/authApi'
import { AUTH_HINT_STORAGE_KEY } from '../../hooks/authHint'
import { LoginForm } from './LoginForm'

const { navigateMock, useSearchMock } = vi.hoisted(() => ({
  navigateMock: vi.fn(),
  useSearchMock: vi.fn(() => ({ next: undefined as string | undefined })),
}))

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    useNavigate: () => navigateMock,
    getRouteApi: () => ({ useSearch: useSearchMock }),
    Link: ({ to, children }: { to: string; children?: ReactNode }) => (
      <a href={to}>{children}</a>
    ),
  }
})

vi.mock('../../api/authApi', () => ({
  authApi: { login: vi.fn() },
}))

const loginMock = vi.mocked(authApi.login)

const fillAndSubmit = async (email: string, password: string) => {
  await userEvent.type(screen.getByLabelText('Email'), email)
  await userEvent.type(screen.getByLabelText('Password'), password)
  await userEvent.click(screen.getByRole('button', { name: 'Log in' }))
}

describe('LoginForm', () => {
  beforeEach(() => {
    loginMock.mockReset()
    navigateMock.mockReset()
    useSearchMock.mockReturnValue({ next: undefined })
    localStorage.clear()
  })

  it('renders email and password fields', () => {
    render(<LoginForm />)

    expect(screen.getByLabelText('Email')).toBeInTheDocument()
    expect(screen.getByLabelText('Password')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Log in' })).toBeInTheDocument()
  })

  it('logs in with the entered email and password', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    loginMock.mockResolvedValueOnce({ data: {} })
    render(<LoginForm />)

    await fillAndSubmit('jane@example.com', 'super-secret')

    expect(loginMock).toHaveBeenCalledWith('jane@example.com', 'super-secret')
  })

  it('redirects to / after login when there is no next param', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    loginMock.mockResolvedValueOnce({ data: {} })
    render(<LoginForm />)

    await fillAndSubmit('jane@example.com', 'super-secret')

    expect(navigateMock).toHaveBeenCalledWith({ to: '/' })
  })

  it('redirects to the next param after login when present', async () => {
    useSearchMock.mockReturnValue({ next: '/dashboard' })
    // @ts-expect-error only the fields the hook reads are relevant here
    loginMock.mockResolvedValueOnce({ data: {} })
    render(<LoginForm />)

    await fillAndSubmit('jane@example.com', 'super-secret')

    expect(navigateMock).toHaveBeenCalledWith({ to: '/dashboard' })
  })

  it('disables the submit button while the request is in flight', async () => {
    type LoginResult = Awaited<ReturnType<typeof authApi.login>>
    let resolveLogin!: (value: LoginResult) => void
    loginMock.mockReturnValueOnce(
      new Promise<LoginResult>((resolve) => {
        resolveLogin = resolve
      }),
    )
    render(<LoginForm />)

    await fillAndSubmit('jane@example.com', 'super-secret')

    expect(screen.getByRole('button', { name: 'Logging in…' })).toBeDisabled()

    // @ts-expect-error only the fields the hook reads are relevant here
    resolveLogin({ data: {} })
    await vi.waitFor(() => expect(navigateMock).toHaveBeenCalled())
  })

  it('shows the backend detail message when login fails', async () => {
    loginMock.mockRejectedValueOnce({
      isAxiosError: true,
      response: { data: { detail: 'LOGIN_BAD_CREDENTIALS' } },
    })
    render(<LoginForm />)

    await fillAndSubmit('jane@example.com', 'super-secret')

    expect(await screen.findByText('LOGIN_BAD_CREDENTIALS')).toBeInTheDocument()
    expect(navigateMock).not.toHaveBeenCalled()
  })

  it('shows a generic error message for unrecognized failures', async () => {
    loginMock.mockRejectedValueOnce(new Error('network down'))
    render(<LoginForm />)

    await fillAndSubmit('jane@example.com', 'super-secret')

    expect(
      await screen.findByText('Something went wrong. Please try again.'),
    ).toBeInTheDocument()
  })

  it('shows a validation error and blocks submission for an invalid email', async () => {
    render(<LoginForm />)

    await userEvent.type(screen.getByLabelText('Email'), 'not-an-email')
    await userEvent.tab()

    expect(
      await screen.findByText('Enter a valid email address'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Log in' })).toBeDisabled()
    expect(loginMock).not.toHaveBeenCalled()
  })

  it('shows a validation error when the password is empty', async () => {
    render(<LoginForm />)

    await userEvent.type(screen.getByLabelText('Password'), 'x')
    await userEvent.type(screen.getByLabelText('Password'), '{backspace}')

    expect(await screen.findByText('Password is required')).toBeInTheDocument()
  })

  it('marks the auth hint as authenticated before navigating away', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    loginMock.mockResolvedValueOnce({ data: {} })
    render(<LoginForm />)

    await fillAndSubmit('jane@example.com', 'super-secret')

    expect(localStorage.getItem(AUTH_HINT_STORAGE_KEY)).toBe('true')
  })

  it('renders a link to the forgot password page', () => {
    render(<LoginForm />)

    expect(
      screen.getByRole('link', { name: 'Forgot password?' }),
    ).toHaveAttribute('href', '/auth/forgot-password')
  })
})
