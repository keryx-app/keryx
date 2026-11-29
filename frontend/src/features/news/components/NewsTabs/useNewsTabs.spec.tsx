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

type Search = { tag?: string; tab?: string; saved?: string }

describe('useNewsTabs', () => {
  const navigateMock = vi.fn()

  beforeEach(() => {
    navigateMock.mockReset()
    useNavigateMock.mockReturnValue(navigateMock)
  })

  const render = (tab: string | undefined, hasTopStories: boolean) => {
    useSearchMock.mockReturnValue({ tab })
    return renderHook(() => useNewsTabs({ hasTopStories })).result
  }

  it('defaults to All news without a Top stories panel', () => {
    expect(render(undefined, false).current.activeTab).toBe('recent')
  })

  it('defaults to Top stories with a Top stories panel', () => {
    expect(render(undefined, true).current.activeTab).toBe('top')
  })

  it('opens the tab named in the URL', () => {
    expect(render('bookmarked', true).current.activeTab).toBe('bookmarked')
    expect(render('recent', true).current.activeTab).toBe('recent')
  })

  it('falls back to the default for an unknown tab', () => {
    expect(render('nonsense', false).current.activeTab).toBe('recent')
  })

  it('falls back to the default tab for the removed Briefing tab', () => {
    expect(render('briefing', true).current.activeTab).toBe('top')
  })

  it('ignores ?tab=top when there is no Top stories panel', () => {
    expect(render('top', false).current.activeTab).toBe('recent')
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

    result.current.selectTab('top')

    const [{ search }] = navigateMock.mock.calls[0]
    expect((search as (prev: Search) => Search)({ tab: 'bookmarked' })).toEqual(
      { tab: undefined },
    )
  })

  describe('Bookmarked sub-tab', () => {
    const renderSaved = (saved: string | undefined) => {
      useSearchMock.mockReturnValue({ saved })
      return renderHook(() => useNewsTabs({ hasTopStories: true })).result
    }

    it('defaults to News, and reads Stories from the URL', () => {
      expect(renderSaved(undefined).current.savedTab).toBe('news')
      expect(renderSaved('stories').current.savedTab).toBe('stories')
      expect(renderSaved('nonsense').current.savedTab).toBe('news')
    })

    it('writes Stories to the URL and leaves News out', () => {
      const result = renderSaved(undefined)

      result.current.selectSavedTab('stories')
      result.current.selectSavedTab('news')

      const [[stories], [news]] = navigateMock.mock.calls
      expect(
        (stories.search as (prev: Search) => Search)({ tag: 'ai' }),
      ).toEqual({ tag: 'ai', saved: 'stories' })
      expect(
        (news.search as (prev: Search) => Search)({ saved: 'stories' }),
      ).toEqual({ saved: undefined })
    })
  })
})
