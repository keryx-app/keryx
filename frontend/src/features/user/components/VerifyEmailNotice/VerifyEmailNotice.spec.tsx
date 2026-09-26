import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { authApi } from '../../api/authApi'
import { useCurrentUser } from '../../hooks/useCurrentUser'
import { VerifyEmailNotice } from './VerifyEmailNotice'

vi.mock('../../api/authApi', () => ({
  authApi: { requestVerifyToken: vi.fn() },
}))

vi.mock('../../hooks/useCurrentUser', () => ({
  useCurrentUser: vi.fn(),
}))

const requestVerifyTokenMock = vi.mocked(authApi.requestVerifyToken)
const currentUserMock = vi.mocked(useCurrentUser)

describe('VerifyEmailNotice', () => {
  beforeEach(() => {
    requestVerifyTokenMock.mockReset()
    currentUserMock.mockReturnValue({
      user: {
        id: '1',
        email: 'jane@example.com',
        has_completed_onboarding: true,
        is_verified: false,
      },
      isLoading: false,
      isAuthenticated: true,
    })
  })

  it('shows the signed-in user email and a resend button', () => {
    render(<VerifyEmailNotice />)

    expect(screen.getByText(/jane@example.com/)).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Resend verification email' }),
    ).toBeInTheDocument()
  })

  it('resends the verification email for the signed-in user', async () => {
    // @ts-expect-error only a resolved promise matters here
    requestVerifyTokenMock.mockResolvedValueOnce({ data: undefined })
    render(<VerifyEmailNotice />)

    await userEvent.click(
      screen.getByRole('button', { name: 'Resend verification email' }),
    )

    expect(requestVerifyTokenMock).toHaveBeenCalledWith({
      email: 'jane@example.com',
    })
    expect(
      await screen.findByText('Verification email sent.'),
    ).toBeInTheDocument()
  })

  it('disables the button while the request is in flight', async () => {
    type Result = Awaited<ReturnType<typeof authApi.requestVerifyToken>>
    let resolveRequest!: (value: Result) => void
    requestVerifyTokenMock.mockReturnValueOnce(
      new Promise<Result>((resolve) => {
        resolveRequest = resolve
      }),
    )
    render(<VerifyEmailNotice />)

    await userEvent.click(
      screen.getByRole('button', { name: 'Resend verification email' }),
    )

    expect(screen.getByRole('button', { name: 'Sending…' })).toBeDisabled()

    // @ts-expect-error only resolving matters here
    resolveRequest({ data: undefined })
    await screen.findByText('Verification email sent.')
  })

  it('shows a generic error message when the request fails', async () => {
    requestVerifyTokenMock.mockRejectedValueOnce(new Error('network down'))
    render(<VerifyEmailNotice />)

    await userEvent.click(
      screen.getByRole('button', { name: 'Resend verification email' }),
    )

    expect(
      await screen.findByText('Something went wrong. Please try again.'),
    ).toBeInTheDocument()
  })
})
