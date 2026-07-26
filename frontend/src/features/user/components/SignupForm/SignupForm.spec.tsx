import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { authApi } from '../../api/authApi'
import { SignupForm } from './SignupForm'

vi.mock('../../api/authApi', () => ({
  authApi: { registerRegisterAuthRegisterPost: vi.fn() },
}))

const registerMock = vi.mocked(authApi.registerRegisterAuthRegisterPost)

const fillAndSubmit = async (email: string, password: string) => {
  await userEvent.type(screen.getByLabelText('Email'), email)
  await userEvent.type(screen.getByLabelText('Password'), password)
  await userEvent.click(screen.getByRole('button', { name: 'Sign up' }))
}

describe('SignupForm', () => {
  beforeEach(() => {
    registerMock.mockReset()
  })

  it('renders email and password fields', () => {
    render(<SignupForm />)

    expect(screen.getByLabelText('Email')).toBeInTheDocument()
    expect(screen.getByLabelText('Password')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Sign up' })).toBeInTheDocument()
  })

  it('registers with the entered email and password', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    registerMock.mockResolvedValueOnce({ data: {} })
    render(<SignupForm />)

    await fillAndSubmit('jane@example.com', 'super-secret')

    expect(registerMock).toHaveBeenCalledWith({
      email: 'jane@example.com',
      password: 'super-secret',
    })
  })

  it('disables the submit button while the request is in flight', async () => {
    type RegisterResult = Awaited<
      ReturnType<typeof authApi.registerRegisterAuthRegisterPost>
    >
    let resolveRegister!: (value: RegisterResult) => void
    registerMock.mockReturnValueOnce(
      new Promise<RegisterResult>((resolve) => {
        resolveRegister = resolve
      }),
    )
    render(<SignupForm />)

    await fillAndSubmit('jane@example.com', 'super-secret')

    expect(
      screen.getByRole('button', { name: 'Creating account…' }),
    ).toBeDisabled()

    // @ts-expect-error only the fields the hook reads are relevant here
    resolveRegister({ data: {} })
    await screen.findByText('Account created. You can now log in.')
  })

  it('shows a success message once registration succeeds', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    registerMock.mockResolvedValueOnce({ data: {} })
    render(<SignupForm />)

    await fillAndSubmit('jane@example.com', 'super-secret')

    expect(
      await screen.findByText('Account created. You can now log in.'),
    ).toBeInTheDocument()
  })

  it('shows the backend detail message when registration fails', async () => {
    registerMock.mockRejectedValueOnce({
      isAxiosError: true,
      response: { data: { detail: 'REGISTER_USER_ALREADY_EXISTS' } },
    })
    render(<SignupForm />)

    await fillAndSubmit('jane@example.com', 'super-secret')

    expect(
      await screen.findByText('REGISTER_USER_ALREADY_EXISTS'),
    ).toBeInTheDocument()
  })

  it('shows a generic error message for unrecognized failures', async () => {
    registerMock.mockRejectedValueOnce(new Error('network down'))
    render(<SignupForm />)

    await fillAndSubmit('jane@example.com', 'super-secret')

    expect(
      await screen.findByText('Something went wrong. Please try again.'),
    ).toBeInTheDocument()
  })

  it('shows a validation error and blocks submission for an invalid email', async () => {
    render(<SignupForm />)

    await userEvent.type(screen.getByLabelText('Email'), 'not-an-email')
    await userEvent.tab()

    expect(
      await screen.findByText('Enter a valid email address'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Sign up' })).toBeDisabled()
    expect(registerMock).not.toHaveBeenCalled()
  })

  it('shows a validation error for a password shorter than 8 characters', async () => {
    render(<SignupForm />)

    await userEvent.type(screen.getByLabelText('Password'), 'short')
    await userEvent.tab()

    expect(
      await screen.findByText('Password must be at least 8 characters'),
    ).toBeInTheDocument()
  })
})
