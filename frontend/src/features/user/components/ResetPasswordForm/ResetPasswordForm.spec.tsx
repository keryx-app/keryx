import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { authApi } from '../../api/authApi'
import { ResetPasswordForm } from './ResetPasswordForm'

const { navigateMock, useSearchMock } = vi.hoisted(() => ({
  navigateMock: vi.fn(),
  useSearchMock: vi.fn(() => ({ token: 'a-valid-token' })),
}))

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    useNavigate: () => navigateMock,
    getRouteApi: () => ({ useSearch: useSearchMock }),
  }
})

vi.mock('../../api/authApi', () => ({
  authApi: { resetPassword: vi.fn() },
}))

const resetPasswordMock = vi.mocked(authApi.resetPassword)

const fillAndSubmit = async (password: string) => {
  await userEvent.type(screen.getByLabelText('New password'), password)
  await userEvent.click(screen.getByRole('button', { name: 'Reset password' }))
}

describe('ResetPasswordForm', () => {
  beforeEach(() => {
    resetPasswordMock.mockReset()
    navigateMock.mockReset()
    useSearchMock.mockReturnValue({ token: 'a-valid-token' })
  })

  it('renders a new password field', () => {
    render(<ResetPasswordForm />)

    expect(screen.getByLabelText('New password')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Reset password' }),
    ).toBeInTheDocument()
  })

  it('resets the password using the token from the URL', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    resetPasswordMock.mockResolvedValueOnce({ data: {} })
    render(<ResetPasswordForm />)

    await fillAndSubmit('new-super-secret')

    expect(resetPasswordMock).toHaveBeenCalledWith({
      token: 'a-valid-token',
      password: 'new-super-secret',
    })
  })

  it('redirects to the login page once the password is reset', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    resetPasswordMock.mockResolvedValueOnce({ data: {} })
    render(<ResetPasswordForm />)

    await fillAndSubmit('new-super-secret')

    await vi.waitFor(() =>
      expect(navigateMock).toHaveBeenCalledWith({ to: '/auth/login' }),
    )
  })

  it('disables the submit button while the request is in flight', async () => {
    type ResetPasswordResult = Awaited<ReturnType<typeof authApi.resetPassword>>
    let resolveResetPassword!: (value: ResetPasswordResult) => void
    resetPasswordMock.mockReturnValueOnce(
      new Promise<ResetPasswordResult>((resolve) => {
        resolveResetPassword = resolve
      }),
    )
    render(<ResetPasswordForm />)

    await fillAndSubmit('new-super-secret')

    expect(screen.getByRole('button', { name: 'Resetting…' })).toBeDisabled()

    // @ts-expect-error only the fields the hook reads are relevant here
    resolveResetPassword({ data: {} })
    await vi.waitFor(() => expect(navigateMock).toHaveBeenCalled())
  })

  it('shows the backend detail message when the token is invalid or expired', async () => {
    resetPasswordMock.mockRejectedValueOnce({
      isAxiosError: true,
      response: { data: { detail: 'RESET_PASSWORD_BAD_TOKEN' } },
    })
    render(<ResetPasswordForm />)

    await fillAndSubmit('new-super-secret')

    expect(
      await screen.findByText('RESET_PASSWORD_BAD_TOKEN'),
    ).toBeInTheDocument()
    expect(navigateMock).not.toHaveBeenCalled()
  })

  it('shows a generic error message for unrecognized failures', async () => {
    resetPasswordMock.mockRejectedValueOnce(new Error('network down'))
    render(<ResetPasswordForm />)

    await fillAndSubmit('new-super-secret')

    expect(
      await screen.findByText('Something went wrong. Please try again.'),
    ).toBeInTheDocument()
  })

  it('shows a validation error for a password shorter than 8 characters', async () => {
    render(<ResetPasswordForm />)

    await userEvent.type(screen.getByLabelText('New password'), 'short')
    await userEvent.tab()

    expect(
      await screen.findByText('Password must be at least 8 characters'),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Reset password' }),
    ).toBeDisabled()
    expect(resetPasswordMock).not.toHaveBeenCalled()
  })
})
