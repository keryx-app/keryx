import { render, screen } from '@testing-library/react'
import type * as ReactRouter from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { authApi } from '../../api/authApi'
import { VerifyStatus } from './VerifyStatus'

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
  authApi: { verifyUser: vi.fn() },
}))

const verifyUserMock = vi.mocked(authApi.verifyUser)

describe('VerifyStatus', () => {
  beforeEach(() => {
    verifyUserMock.mockReset()
    navigateMock.mockReset()
    useSearchMock.mockReturnValue({ token: 'a-valid-token' })
  })

  it('shows a verifying message while the request is in flight', () => {
    verifyUserMock.mockReturnValueOnce(new Promise(() => {}))
    render(<VerifyStatus />)

    expect(screen.getByText('Verifying your email…')).toBeInTheDocument()
  })

  it('verifies using the token from the URL', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    verifyUserMock.mockResolvedValueOnce({ data: {} })
    render(<VerifyStatus />)

    await vi.waitFor(() =>
      expect(verifyUserMock).toHaveBeenCalledWith({ token: 'a-valid-token' }),
    )
  })

  it('shows a success message and redirects home once verified', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    verifyUserMock.mockResolvedValueOnce({ data: {} })
    render(<VerifyStatus />)

    expect(
      await screen.findByText('Your email has been verified. Redirecting…'),
    ).toBeInTheDocument()
    expect(navigateMock).toHaveBeenCalledWith({ to: '/' })
  })

  it('shows the backend detail message when the token is invalid or expired', async () => {
    verifyUserMock.mockRejectedValueOnce({
      isAxiosError: true,
      response: { data: { detail: 'VERIFY_USER_BAD_TOKEN' } },
    })
    render(<VerifyStatus />)

    expect(await screen.findByText('VERIFY_USER_BAD_TOKEN')).toBeInTheDocument()
    expect(navigateMock).not.toHaveBeenCalled()
  })

  it('shows a generic error message for unrecognized failures', async () => {
    verifyUserMock.mockRejectedValueOnce(new Error('network down'))
    render(<VerifyStatus />)

    expect(
      await screen.findByText('Something went wrong. Please try again.'),
    ).toBeInTheDocument()
  })
})
