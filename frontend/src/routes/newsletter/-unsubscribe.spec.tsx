import type { ComponentType } from 'react'
import { render } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { UnsubscribeResult } from '@/features/newsletter/components/UnsubscribeResult'

import { Route } from './unsubscribe'

vi.mock('@/features/newsletter/components/UnsubscribeResult', () => ({
  UnsubscribeResult: vi.fn(() => null),
}))

type ValidateSearch = (search: Record<string, unknown>) => { token: string }
const validateSearch = Route.options.validateSearch as ValidateSearch

describe('/newsletter/unsubscribe route', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('reads the token from the query string', () => {
    expect(validateSearch({ token: 'abc' })).toEqual({ token: 'abc' })
  })

  it('falls back to an empty token when it is missing or not a string', () => {
    expect(validateSearch({})).toEqual({ token: '' })
    expect(validateSearch({ token: 42 })).toEqual({ token: '' })
  })

  it('renders the result with the token and no login gate', () => {
    vi.spyOn(Route, 'useSearch').mockReturnValue({ token: 'abc' })
    const Component = Route.options.component as ComponentType
    render(<Component />)

    expect(vi.mocked(UnsubscribeResult)).toHaveBeenCalledWith(
      { token: 'abc' },
      undefined,
    )
  })
})
