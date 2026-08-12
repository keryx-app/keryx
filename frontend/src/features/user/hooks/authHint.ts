export const AUTH_HINT_STORAGE_KEY = 'keryx.isAuthenticated'

/**
 * Persists only a yes/no hint of the last confirmed auth state (no user
 * data). Lets useCurrentUser seed its initial isAuthenticated value so the
 * navbar can render the right buttons on first paint, before the real
 * request to the backend resolves. Always re-verified by that request.
 */
export const getAuthHint = (): boolean => {
  return localStorage.getItem(AUTH_HINT_STORAGE_KEY) === 'true'
}

export const setAuthHint = (isAuthenticated: boolean) => {
  if (isAuthenticated) {
    localStorage.setItem(AUTH_HINT_STORAGE_KEY, 'true')
  } else {
    localStorage.removeItem(AUTH_HINT_STORAGE_KEY)
  }
}
