import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

import { EntitySearch } from '.'
import type { EntitySearchResult } from './useEntitySearch'
import { useEntitySearch } from './useEntitySearch'

vi.mock('./useEntitySearch', () => ({ useEntitySearch: vi.fn() }))

const useEntitySearchMock = vi.mocked(useEntitySearch)

beforeAll(() => {
  // jsdom lacks these; cmdk calls them.
  globalThis.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  Element.prototype.scrollIntoView = vi.fn()
})

const ada: EntitySearchResult = {
  id: 'e-ada',
  name: 'Ada Lovelace',
  article_count: 1,
  rule: null,
}
const adam: EntitySearchResult = {
  id: 'e-adam',
  name: 'Adam Smith',
  article_count: 12,
  rule: 'mute',
}

const LABEL = 'Follow a person, team or organisation'

const baseReturn: ReturnType<typeof useEntitySearch> = {
  query: 'ad',
  setQuery: vi.fn(),
  open: vi.fn(),
  close: vi.fn(),
  isOpen: true,
  results: [ada, adam],
  isSearching: false,
  isError: false,
  follow: vi.fn(),
  followFailedFor: null,
}

const renderSearch = (overrides: Partial<typeof baseReturn> = {}) => {
  const state = { ...baseReturn, ...overrides }
  useEntitySearchMock.mockReturnValue(state)
  render(<EntitySearch />)
  return state
}

describe('EntitySearch', () => {
  beforeEach(() => {
    useEntitySearchMock.mockReset()
    vi.clearAllMocks()
  })

  it('labels the field and uses the label as its placeholder', () => {
    renderSearch({ query: '', isOpen: false, results: [] })

    expect(screen.getByRole('combobox', { name: LABEL })).toHaveAttribute(
      'placeholder',
      LABEL,
    )
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
  })

  it('passes what the reader types to the hook', async () => {
    const { setQuery } = renderSearch({ query: '', isOpen: false })

    await userEvent.type(screen.getByRole('combobox', { name: LABEL }), 'a')

    expect(setQuery).toHaveBeenCalledWith('a')
  })

  it('shows each match with its article count and current rule', () => {
    renderSearch()

    const options = screen.getAllByRole('option')
    expect(options).toHaveLength(2)
    expect(options[0]).toHaveTextContent('Ada Lovelace')
    expect(options[0]).toHaveTextContent('1 article')
    expect(options[0]).not.toHaveTextContent('Muted')
    expect(options[1]).toHaveTextContent('Adam Smith')
    expect(options[1]).toHaveTextContent('12 articles')
    expect(options[1]).toHaveTextContent('Muted')
  })

  it('follows a match when it is clicked', async () => {
    const { follow } = renderSearch()

    await userEvent.click(screen.getByRole('option', { name: /Adam Smith/ }))

    expect(follow).toHaveBeenCalledWith(adam)
  })

  it('follows the highlighted match with the keyboard', async () => {
    const { follow } = renderSearch()
    const input = screen.getByRole('combobox', { name: LABEL })
    input.focus()

    await userEvent.keyboard('{ArrowDown}')
    expect(screen.getByRole('option', { name: /Adam Smith/ })).toHaveAttribute(
      'aria-selected',
      'true',
    )
    await userEvent.keyboard('{Enter}')

    expect(follow).toHaveBeenCalledWith(adam)
  })

  it('follows the first match on Enter without moving', async () => {
    const { follow } = renderSearch()
    screen.getByRole('combobox', { name: LABEL }).focus()

    await userEvent.keyboard('{Enter}')

    expect(follow).toHaveBeenCalledWith(ada)
  })

  it('closes on Escape', async () => {
    const { close } = renderSearch()
    screen.getByRole('combobox', { name: LABEL }).focus()

    await userEvent.keyboard('{Escape}')

    expect(close).toHaveBeenCalled()
  })

  it('says it is searching before the first results arrive', () => {
    renderSearch({ results: [], isSearching: true })
    expect(screen.getByText('Searching…')).toBeInTheDocument()
  })

  it('says when nothing matches', () => {
    renderSearch({ query: 'zz', results: [] })
    expect(screen.getByText('No matches for “zz”.')).toBeInTheDocument()
  })

  it('says when the search failed', () => {
    renderSearch({ results: [], isError: true })
    expect(screen.getByText("Couldn't search entities.")).toBeInTheDocument()
  })

  it('names the entity when following it failed', () => {
    renderSearch({ isOpen: false, followFailedFor: 'Ada Lovelace' })
    expect(screen.getByRole('alert')).toHaveTextContent(
      "Couldn't follow Ada Lovelace. Try again.",
    )
  })

  it('reopens the list on ArrowDown', async () => {
    const { open } = renderSearch({ isOpen: false })
    screen.getByRole('combobox', { name: LABEL }).focus()
    vi.mocked(open).mockClear()

    await userEvent.keyboard('{ArrowDown}')

    expect(open).toHaveBeenCalled()
  })

  it('announces the searching, empty and error messages as status', () => {
    renderSearch({ results: [], isError: true })
    expect(screen.getByRole('status')).toHaveTextContent(
      "Couldn't search entities.",
    )
  })

  it('shows 0 articles for an entity with no articles', () => {
    renderSearch({ results: [{ ...ada, article_count: 0 }] })
    expect(screen.getByRole('option')).toHaveTextContent('0 articles')
  })
})
