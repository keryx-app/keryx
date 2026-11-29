import type { ReactNode } from 'react'
import type * as ReactRouter from '@tanstack/react-router'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { SavedStoryOut } from '@/api/openapi'
import { useStoryBookmark } from '@/hooks/useStoryBookmark'

import { SavedStoryItem } from '.'

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    Link: ({
      to,
      params,
      children,
    }: {
      to: string
      params?: Record<string, string>
      children?: ReactNode
    }) => (
      <a href={to.replace('$storyId', params?.storyId ?? '')}>{children}</a>
    ),
  }
})
vi.mock('@/hooks/useStoryBookmark', () => ({ useStoryBookmark: vi.fn() }))

const toggleBookmark = vi.fn()

const saved = (overrides: Partial<SavedStoryOut> = {}): SavedStoryOut => ({
  id: 'story-1',
  title: 'Ceasefire talks',
  latest_headline: 'Talks stall over prisoner swap',
  update_count: 3,
  latest_entry_at: new Date(Date.now() - 2 * 3600_000).toISOString(),
  saved_at: '2026-11-28T09:00:00Z',
  has_new_update: false,
  ...overrides,
})

describe('SavedStoryItem', () => {
  beforeEach(() => {
    toggleBookmark.mockClear()
    vi.mocked(useStoryBookmark).mockReturnValue({
      isBookmarked: true,
      toggleBookmark,
    })
  })

  it('links the title to the story and shows its latest update', () => {
    render(<SavedStoryItem story={saved()} />)

    expect(
      screen.getByRole('link', { name: 'Ceasefire talks' }),
    ).toHaveAttribute('href', '/stories/story-1')
    expect(
      screen.getByText('Talks stall over prisoner swap'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('3 updates · Last update 2 hours ago'),
    ).toBeInTheDocument()
  })

  it('leaves out the headline when it is the title', () => {
    render(
      <SavedStoryItem
        story={saved({
          title: 'Summit called',
          latest_headline: 'Summit called',
          update_count: 1,
        })}
      />,
    )

    expect(screen.getAllByText('Summit called')).toHaveLength(1)
    expect(screen.getByText(/^1 update · /)).toBeInTheDocument()
  })

  it('marks a story with a new update as Updated', () => {
    const { rerender } = render(<SavedStoryItem story={saved()} />)
    expect(screen.queryByText('Updated')).not.toBeInTheDocument()

    rerender(<SavedStoryItem story={saved({ has_new_update: true })} />)

    expect(screen.getByText('Updated')).toBeInTheDocument()
  })

  it('unsaves the story from its bookmark', async () => {
    render(<SavedStoryItem story={saved()} />)

    const button = screen.getByRole('button', {
      name: 'Remove story bookmark: Ceasefire talks',
    })
    expect(button).toHaveAttribute('aria-pressed', 'true')
    await userEvent.click(button)

    expect(toggleBookmark).toHaveBeenCalledOnce()
    expect(useStoryBookmark).toHaveBeenCalledWith({
      storyId: 'story-1',
      bookmarked: true,
    })
  })
})
