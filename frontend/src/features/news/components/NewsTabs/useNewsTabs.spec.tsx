import { renderHook } from '@testing-library/react'
import { useNavigate, useSearch } from '@tanstack/react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useNewsTabs } from './useNewsTabs'

vi.mock('@tanstack/react-router', () => ({
  useSearch: vi.fn(),
  useNavigate: vi.fn(),
}))

const useSearchMock = vi.mocked(useSearch)
const useNavigateMock = vi.mocked(useNavigate)

type Search = { tag?: string; tab?: string }

describe('useNewsTabs', () => {
  const navigateMock = vi.fn()

  beforeEach(() => {
    navigateMock.mockReset()
    useNavigateMock.mockReturnValue(navigateMock)
  })

  const render = (
    tab: string | undefined,
    hasBriefing: boolean,
    hasTopStories = false,
  ) => {
    useSearchMock.mockReturnValue({ tab })
    return renderHook(() => useNewsTabs({ hasBriefing, hasTopStories })).result
  }

  it('defaults to Recent news without a briefing panel', () => {
    expect(render(undefined, false).current.activeTab).toBe('recent')
  })

  it('defaults to Briefing with a briefing panel', () => {
    expect(render(undefined, true).current.activeTab).toBe('briefing')
  })

  it('opens the tab named in the URL', () => {
    expect(render('bookmarked', true).current.activeTab).toBe('bookmarked')
  })

  it('falls back to the default for an unknown tab', () => {
    expect(render('nonsense', false).current.activeTab).toBe('recent')
  })

  it('falls back to the default tab for the removed summary tab', () => {
    expect(render('summary', true).current.activeTab).toBe('briefing')
  })

  it('ignores ?tab=briefing when there is no briefing panel', () => {
    expect(render('briefing', false).current.activeTab).toBe('recent')
  })

  it('opens the Top stories tab when its panel is given', () => {
    expect(render('top', true, true).current.activeTab).toBe('top')
  })

  it('ignores ?tab=top when there is no Top stories panel', () => {
    expect(render('top', true, false).current.activeTab).toBe('briefing')
  })

  it('writes a non-default tab to the URL, keeping other params', () => {
    const result = render(undefined, true)

    result.current.selectTab('recent')

    const [{ search, replace }] = navigateMock.mock.calls[0]
    expect(replace).toBe(true)
    expect((search as (prev: Search) => Search)({ tag: 'ai' })).toEqual({
      tag: 'ai',
      tab: 'recent',
    })
  })

  it('removes tab from the URL when the default is selected', () => {
    const result = render('bookmarked', true)

    result.current.selectTab('briefing')

    const [{ search }] = navigateMock.mock.calls[0]
    expect((search as (prev: Search) => Search)({ tab: 'bookmarked' })).toEqual(
      { tab: undefined },
    )
  })
})
