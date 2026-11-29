import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { SavedStoryOut } from '@/api/openapi'

import { SavedStoryItem } from '../SavedStoryItem'
import { SavedStoriesList } from '.'
import { useSavedStoriesList } from './useSavedStoriesList'

vi.mock('./useSavedStoriesList', () => ({ useSavedStoriesList: vi.fn() }))
vi.mock('../SavedStoryItem', () => ({
  SavedStoryItem: vi.fn(({ story }: { story: SavedStoryOut }) => (
    <div>{story.title}</div>
  )),
}))

const state = (overrides = {}) => ({
  stories: [] as SavedStoryOut[],
  isLoading: false,
  isRefetching: false,
  isFetchingNextPage: false,
  isError: false,
  hasNextPage: false,
  sentinelRef: { current: null },
  ...overrides,
})

const story = (id: string) => ({ id, title: `Story ${id}` }) as SavedStoryOut

describe('SavedStoriesList', () => {
  beforeEach(() => {
    vi.mocked(SavedStoryItem).mockClear()
  })

  it('lists the saved stories in the order given', () => {
    vi.mocked(useSavedStoriesList).mockReturnValue(
      state({ stories: [story('b'), story('a')] }),
    )

    render(<SavedStoriesList />)

    expect(screen.getAllByRole('listitem').map((li) => li.textContent)).toEqual(
      ['Story b', 'Story a'],
    )
  })

  it('says when nothing is saved yet', () => {
    vi.mocked(useSavedStoriesList).mockReturnValue(state())

    render(<SavedStoriesList />)

    expect(screen.getByText('No saved stories yet.')).toBeInTheDocument()
  })

  it('shows loading, error and refreshing states', () => {
    vi.mocked(useSavedStoriesList).mockReturnValue(state({ isLoading: true }))
    const { rerender } = render(<SavedStoriesList />)
    expect(screen.getByText('Loading saved stories…')).toBeInTheDocument()

    vi.mocked(useSavedStoriesList).mockReturnValue(state({ isError: true }))
    rerender(<SavedStoriesList />)
    expect(
      screen.getByText('Failed to load saved stories.'),
    ).toBeInTheDocument()

    vi.mocked(useSavedStoriesList).mockReturnValue(
      state({ isRefetching: true, stories: [story('a')] }),
    )
    rerender(<SavedStoriesList />)
    expect(screen.getByText('Refreshing saved stories…')).toBeInTheDocument()
  })
})
