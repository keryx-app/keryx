import { renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { usersApi } from '../api/usersApi'
import { refreshCurrentUser, useCurrentUser } from './useCurrentUser'

vi.mock('../api/usersApi', () => ({
  usersApi: { usersCurrentUserAuthUsersMeGet: vi.fn() },
}))

const currentUserMock = vi.mocked(usersApi.usersCurrentUserAuthUsersMeGet)

describe('useCurrentUser', () => {
  beforeEach(() => {
    currentUserMock.mockReset()
  })

  it('starts in a loading state', () => {
    currentUserMock.mockReturnValue(new Promise(() => {}))

    const { result } = renderHook(() => useCurrentUser())

    expect(result.current.isLoading).toBe(true)
    expect(result.current.isAuthenticated).toBe(false)
  })

  it('exposes the user once the request resolves', async () => {
    const user = { id: '1', email: 'jane@example.com' }
    // @ts-expect-error only the fields the hook reads are relevant here
    currentUserMock.mockResolvedValueOnce({ data: user })

    const { result } = renderHook(() => useCurrentUser())

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.user).toEqual(user)
    expect(result.current.isAuthenticated).toBe(true)
  })

  it('treats a failed request as unauthenticated', async () => {
    currentUserMock.mockRejectedValueOnce(new Error('unauthorized'))

    const { result } = renderHook(() => useCurrentUser())

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.user).toBeNull()
    expect(result.current.isAuthenticated).toBe(false)
  })

  it('refetches every mounted instance when refreshCurrentUser is called', async () => {
    // @ts-expect-error only the fields the hook reads are relevant here
    currentUserMock.mockResolvedValueOnce({ data: null })
    const { result } = renderHook(() => useCurrentUser())
    await waitFor(() => expect(result.current.isLoading).toBe(false))

    const user = { id: '1', email: 'jane@example.com' }
    // @ts-expect-error only the fields the hook reads are relevant here
    currentUserMock.mockResolvedValueOnce({ data: user })
    refreshCurrentUser()

    await waitFor(() => expect(result.current.isAuthenticated).toBe(true))
    expect(result.current.user).toEqual(user)
    expect(currentUserMock).toHaveBeenCalledTimes(2)
  })
})
