import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { authApi } from '../../api/authApi'
import { ForgotPasswordForm } from './ForgotPasswordForm'

vi.mock('../../api/authApi', () => ({
  authApi: { forgotPassword: vi.fn() },
}))

const forgotPasswordMock = vi.mocked(authApi.forgotPassword)

const fillAndSubmit = async (email: string) => {
  await userEvent.type(screen.getByLabelText('Email'), email)
  await userEvent.click(screen.getByRole('button', { name: 'Send reset link' }))
}

describe('ForgotPasswordForm', () => {
  beforeEach(() => {
    forgotPasswordMock.mockReset()
  })

  it('renders an email field', () => {
    render(<ForgotPasswordForm />)

    expect(screen.getByLabelText('Email')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Send reset link' }),
    ).toBeInTheDocument()
  })

  it('requests a reset link with the entered email', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    forgotPasswordMock.mockResolvedValueOnce({ data: {} })
    render(<ForgotPasswordForm />)

    await fillAndSubmit('jane@example.com')

    expect(forgotPasswordMock).toHaveBeenCalledWith({
      email: 'jane@example.com',
    })
  })

  it('shows a success message once the request succeeds', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    forgotPasswordMock.mockResolvedValueOnce({ data: {} })
    render(<ForgotPasswordForm />)

    await fillAndSubmit('jane@example.com')

    expect(
      await screen.findByText(
        'If an account exists for that email, a password reset link has been sent.',
      ),
    ).toBeInTheDocument()
  })

  it('disables the submit button while the request is in flight', async () => {
    type ForgotPasswordResult = Awaited<
      ReturnType<typeof authApi.forgotPassword>
    >
    let resolveForgotPassword!: (value: ForgotPasswordResult) => void
    forgotPasswordMock.mockReturnValueOnce(
      new Promise<ForgotPasswordResult>((resolve) => {
        resolveForgotPassword = resolve
      }),
    )
    render(<ForgotPasswordForm />)

    await fillAndSubmit('jane@example.com')

    expect(screen.getByRole('button', { name: 'Sending…' })).toBeDisabled()

    // @ts-expect-error only the fields the hook reads are relevant here
    resolveForgotPassword({ data: {} })
    await screen.findByText(
      'If an account exists for that email, a password reset link has been sent.',
    )
  })

  it('shows a generic error message when the request fails unexpectedly', async () => {
    forgotPasswordMock.mockRejectedValueOnce(new Error('network down'))
    render(<ForgotPasswordForm />)

    await fillAndSubmit('jane@example.com')

    expect(
      await screen.findByText('Something went wrong. Please try again.'),
    ).toBeInTheDocument()
  })

  it('shows a validation error and blocks submission for an invalid email', async () => {
    render(<ForgotPasswordForm />)

    await userEvent.type(screen.getByLabelText('Email'), 'not-an-email')
    await userEvent.tab()

    expect(
      await screen.findByText('Enter a valid email address'),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Send reset link' }),
    ).toBeDisabled()
    expect(forgotPasswordMock).not.toHaveBeenCalled()
  })
})
