import { renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { usersApi } from '../api/usersApi'
import { AUTH_HINT_STORAGE_KEY, setAuthHint } from './authHint'
import { refreshCurrentUser, useCurrentUser } from './useCurrentUser'

vi.mock('../api/usersApi', () => ({
  usersApi: { getCurrentUser: vi.fn() },
}))

const currentUserMock = vi.mocked(usersApi.getCurrentUser)

describe('useCurrentUser', () => {
  beforeEach(() => {
    localStorage.clear()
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

  it('flips isAuthenticated as soon as refreshCurrentUser runs after the hint changes, without waiting for the request to resolve', async () => {
    currentUserMock.mockReturnValue(new Promise(() => {}))
    const { result } = renderHook(() => useCurrentUser())
    expect(result.current.isAuthenticated).toBe(false)

    // Mimics useLoginForm: write the hint, then trigger every mounted
    // instance to re-run its effect, without the getCurrentUser() request
    // ever resolving in this test.
    setAuthHint(true)
    currentUserMock.mockReturnValue(new Promise(() => {}))
    refreshCurrentUser()

    await waitFor(() => expect(result.current.isAuthenticated).toBe(true))
    expect(result.current.isLoading).toBe(true)
    expect(result.current.user).toBeNull()
  })

  it('starts authenticated when a previous session left an auth hint', () => {
    localStorage.setItem(AUTH_HINT_STORAGE_KEY, 'true')
    currentUserMock.mockReturnValue(new Promise(() => {}))

    const { result } = renderHook(() => useCurrentUser())

    expect(result.current.isLoading).toBe(true)
    expect(result.current.isAuthenticated).toBe(true)
    expect(result.current.user).toBeNull()
  })

  it('persists the auth hint once the request resolves with a user', async () => {
    const user = { id: '1', email: 'jane@example.com' }
    // @ts-expect-error only the fields the hook reads are relevant here
    currentUserMock.mockResolvedValueOnce({ data: user })

    renderHook(() => useCurrentUser())

    await waitFor(() =>
      expect(localStorage.getItem(AUTH_HINT_STORAGE_KEY)).toBe('true'),
    )
  })

  it('clears the auth hint when the request fails', async () => {
    localStorage.setItem(AUTH_HINT_STORAGE_KEY, 'true')
    currentUserMock.mockRejectedValueOnce(new Error('unauthorized'))

    renderHook(() => useCurrentUser())

    await waitFor(() =>
      expect(localStorage.getItem(AUTH_HINT_STORAGE_KEY)).toBeNull(),
    )
  })

  it('clears the auth hint and sets isAuthenticated to false when the request resolves with null data', async () => {
    localStorage.setItem(AUTH_HINT_STORAGE_KEY, 'true')
    // @ts-expect-error only the fields the hook reads are relevant here
    currentUserMock.mockResolvedValueOnce({ data: null })

    const { result } = renderHook(() => useCurrentUser())

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.isAuthenticated).toBe(false)
    expect(result.current.user).toBeNull()
    expect(localStorage.getItem(AUTH_HINT_STORAGE_KEY)).toBeNull()
  })
})
