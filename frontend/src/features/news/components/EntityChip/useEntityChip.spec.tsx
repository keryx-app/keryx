import { renderHook } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { NewsEntryEntityOut } from '@/api/openapi'

import { useEntityChip } from './useEntityChip'

const { setMutate, removeMutate } = vi.hoisted(() => ({
  setMutate: vi.fn(),
  removeMutate: vi.fn(),
}))

vi.mock('@/api/entityPreferences', () => ({
  useSetEntityRuleMutation: () => ({ mutate: setMutate }),
  useRemoveEntityRuleMutation: () => ({ mutate: removeMutate }),
}))

const ada = (rule: NewsEntryEntityOut['rule']): NewsEntryEntityOut => ({
  id: 'e-ada',
  name: 'Ada Lovelace',
  rule,
})

describe('useEntityChip', () => {
  beforeEach(() => {
    setMutate.mockReset()
    removeMutate.mockReset()
  })

  it('returns the entity’s current rule', () => {
    const { result } = renderHook(() => useEntityChip({ entity: ada('less') }))

    expect(result.current.rule).toBe('less')
  })

  it('saves a newly chosen rule', () => {
    const { result } = renderHook(() => useEntityChip({ entity: ada(null) }))

    result.current.choose('follow')

    expect(setMutate).toHaveBeenCalledWith({
      entityId: 'e-ada',
      rule: 'follow',
    })
  })

  it('does nothing when the chosen rule is already set', () => {
    const { result } = renderHook(() => useEntityChip({ entity: ada('mute') }))

    result.current.choose('mute')

    expect(setMutate).not.toHaveBeenCalled()
  })

  it('removes the rule', () => {
    const { result } = renderHook(() =>
      useEntityChip({ entity: ada('follow') }),
    )

    result.current.removeRule()

    expect(removeMutate).toHaveBeenCalledWith('e-ada')
  })
})
