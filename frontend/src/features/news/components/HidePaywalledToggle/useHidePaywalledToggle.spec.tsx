import { renderHook } from '@testing-library/react'
import { useNavigate, useSearch } from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useHidePaywalledToggle } from './useHidePaywalledToggle'

vi.mock('@tanstack/react-router', () => ({
  useSearch: vi.fn(),
  useNavigate: vi.fn(),
}))

const useSearchMock = vi.mocked(useSearch)
const useNavigateMock = vi.mocked(useNavigate)

describe('useHidePaywalledToggle', () => {
  const navigateMock = vi.fn()

  beforeEach(() => {
    navigateMock.mockReset()
    useNavigateMock.mockReturnValue(navigateMock)
  })

  it('defaults hidePaywalled to false when the URL has no hidePaywalled param', () => {
    useSearchMock.mockReturnValue({ hidePaywalled: undefined })

    const { result } = renderHook(() => useHidePaywalledToggle())

    expect(result.current.hidePaywalled).toBe(false)
  })

  it('reflects hidePaywalled true from the URL', () => {
    useSearchMock.mockReturnValue({ hidePaywalled: true })

    const { result } = renderHook(() => useHidePaywalledToggle())

    expect(result.current.hidePaywalled).toBe(true)
  })

  it('navigates with hidePaywalled set to true when toggled on', () => {
    useSearchMock.mockReturnValue({ hidePaywalled: undefined })

    const { result } = renderHook(() => useHidePaywalledToggle())
    result.current.toggle(true)

    expect(navigateMock).toHaveBeenCalledWith({ search: expect.any(Function) })
    const [[{ search: searchUpdater }]] = navigateMock.mock.calls
    expect(searchUpdater({ hidePaywalled: undefined })).toEqual({
      hidePaywalled: true,
    })
  })

  it('navigates with hidePaywalled cleared (not false) when toggled off, to keep the URL clean', () => {
    useSearchMock.mockReturnValue({ hidePaywalled: true })

    const { result } = renderHook(() => useHidePaywalledToggle())
    result.current.toggle(false)

    const [[{ search: searchUpdater }]] = navigateMock.mock.calls
    expect(searchUpdater({ hidePaywalled: true })).toEqual({
      hidePaywalled: undefined,
    })
  })
})
