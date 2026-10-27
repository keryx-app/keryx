import { beforeEach, describe, expect, it } from 'vitest'

import { AUTH_HINT_STORAGE_KEY, getAuthHint, setAuthHint } from './authHint'

describe('authHint', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('defaults to false when nothing has been stored yet', () => {
    expect(getAuthHint()).toBe(false)
  })

  it('returns true after being set to true', () => {
    setAuthHint(true)

    expect(getAuthHint()).toBe(true)
  })

  it('returns false after being set to false', () => {
    setAuthHint(true)
    setAuthHint(false)

    expect(getAuthHint()).toBe(false)
  })

  it('removes the stored key instead of persisting the string "false"', () => {
    setAuthHint(true)
    setAuthHint(false)

    expect(localStorage.getItem(AUTH_HINT_STORAGE_KEY)).toBeNull()
  })
})
