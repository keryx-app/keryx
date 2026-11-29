import type { ReactNode } from 'react'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type * as ReactRouter from '@tanstack/react-router'

import type { StoryPageOut } from '@/api/openapi'

import { useArticleBookmark } from '../../api/mutations/useArticleBookmark'
import { useStory } from '../../api/queries/useStory'
import { makeStory, makeUpdate } from '../../testFixtures'
import { StoryPage } from '.'

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    Link: ({
      to,
      children,
      className,
    }: {
      to: string
      children?: ReactNode
      className?: string
    }) => (
      <a href={to} className={className}>
        {children}
      </a>
    ),
  }
})
vi.mock('../../api/queries/useStory', () => ({ useStory: vi.fn() }))
vi.mock('../../api/useStoryEvents', () => ({ useStoryEvents: vi.fn() }))
vi.mock('../../api/mutations/useArticleBookmark', () => ({
  useArticleBookmark: vi.fn(),
}))

const useStoryMock = vi.mocked(useStory)
const toggleBookmark = vi.fn()
const refetch = vi.fn()

const respond = (
  overrides: Partial<ReturnType<typeof useStory>> & {
    story?: StoryPageOut | null
  },
) =>
  useStoryMock.mockReturnValue({
    story: null,
    isLoading: false,
    isError: false,
    isNotFound: false,
    refetch,
    ...overrides,
  })

describe('StoryPage', () => {
  beforeEach(() => {
    vi.mocked(useArticleBookmark).mockReturnValue({ toggleBookmark })
    toggleBookmark.mockClear()
  })

  it('shows the story header and its updates newest first', () => {
    respond({ story: makeStory() })
    render(<StoryPage storyId="story-1" timeZone="UTC" />)

    expect(
      screen.getByRole('heading', { level: 1, name: 'Lisbon transit strike' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Politics')).toBeInTheDocument()
    expect(screen.getByText('Portugal')).toBeInTheDocument()
    expect(
      screen.getByText(/^2 updates · 3 sources · Last update /),
    ).toBeInTheDocument()
    const updates = within(
      screen.getByRole('list', { name: 'Updates, newest first' }),
    ).getAllByRole('heading', { level: 2 })
    expect(updates.map((heading) => heading.textContent)).toEqual([
      'Unions accept 9% deal and end the Lisbon transit strike',
      'Lisbon metro and bus workers announce a strike',
    ])
    expect(screen.getByText('Latest')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to News' })).toHaveAttribute(
      'href',
      '/news',
    )
  })

  it('has no Latest chip for a single-update story', () => {
    respond({
      story: makeStory({ update_count: 1, updates: [makeUpdate()] }),
    })
    render(<StoryPage storyId="story-1" />)

    expect(screen.queryByText('Latest')).not.toBeInTheDocument()
    expect(screen.getByText(/^1 update · /)).toBeInTheDocument()
  })

  it('passes bookmark toggles on to the mutation', async () => {
    respond({ story: makeStory() })
    render(<StoryPage storyId="story-1" />)

    await userEvent.click(
      screen.getByRole('button', {
        name: 'Bookmark: Lisbon transit strike ends after 9% pay deal',
      }),
    )

    expect(toggleBookmark).toHaveBeenCalledWith('article-1', true)
  })

  it('shows a loading state', () => {
    respond({ isLoading: true })
    render(<StoryPage storyId="story-1" />)

    expect(screen.getByText('Loading story')).toBeInTheDocument()
  })

  it('shows a not-found state', () => {
    respond({ isNotFound: true })
    render(<StoryPage storyId="gone" />)

    expect(
      screen.getByRole('heading', { name: "This story isn't available" }),
    ).toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Try again' }),
    ).not.toBeInTheDocument()
  })

  it('offers a retry when loading fails', async () => {
    respond({ isError: true })
    render(<StoryPage storyId="story-1" />)

    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))

    expect(refetch).toHaveBeenCalled()
  })

  it('scrolls to the update the link pointed at once the story loads', () => {
    const scrollIntoView = vi.fn()
    Element.prototype.scrollIntoView = scrollIntoView
    window.location.hash = '#update-update-0'
    respond({ story: makeStory() })

    render(<StoryPage storyId="story-1" />)

    expect(scrollIntoView).toHaveBeenCalledWith({ block: 'start' })
    window.location.hash = ''
  })
})
