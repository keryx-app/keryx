import { fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { NewsEntryEntityOut, NewsEntryOut } from '@/api/openapi'
import { sendEntryOpen } from '@/api/readerEvents'

import { BookmarkButton } from '../BookmarkButton'
import { NewsFeedEntry } from '.'

vi.mock('../BookmarkButton', () => ({
  BookmarkButton: vi.fn(() => null),
}))

vi.mock('../EntityChip', () => ({
  EntityChip: ({ entity }: { entity: NewsEntryEntityOut }) => (
    <button type="button">{entity.name}</button>
  ),
}))

vi.mock('@/api/readerEvents', () => ({
  sendEntryOpen: vi.fn(() => Promise.resolve()),
}))

const BookmarkButtonMock = vi.mocked(BookmarkButton)
const sendEntryOpenMock = vi.mocked(sendEntryOpen)

const auxClick = (el: HTMLElement, button: number) =>
  fireEvent(el, new MouseEvent('auxclick', { bubbles: true, button }))

const NOW = new Date('2026-08-03T12:00:00Z')

describe('NewsFeedEntry', () => {
  beforeEach(() => {
    BookmarkButtonMock.mockClear()
    sendEntryOpenMock.mockClear()
    vi.useFakeTimers()
    vi.setSystemTime(NOW)
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('renders the title as a link to the article', () => {
    render(
      <NewsFeedEntry
        source="feed"
        entry={{
          id: '1',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: new Date(NOW.getTime() - 22 * 60 * 1000).toISOString(),
          external_id: null,
          news_feed: { id: 's1', name: 'Reuters' },
          is_paywalled: false,
          tag: null,
        }}
      />,
    )

    expect(screen.getByRole('link', { name: 'Breaking news' })).toHaveAttribute(
      'href',
      'https://example.com/1',
    )
  })

  it('renders the source and relative time', () => {
    render(
      <NewsFeedEntry
        source="feed"
        entry={{
          id: '1',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: new Date(NOW.getTime() - 22 * 60 * 1000).toISOString(),
          external_id: null,
          news_feed: { id: 's1', name: 'Reuters' },
          is_paywalled: false,
          tag: null,
        }}
      />,
    )

    expect(screen.getByText('Reuters').closest('p')).toHaveTextContent(
      'Reuters | 22 minutes ago',
    )
  })

  it('renders the tag as a badge between the source and the relative time when the entry has one', () => {
    render(
      <NewsFeedEntry
        source="feed"
        entry={{
          id: '1',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: new Date(NOW.getTime() - 22 * 60 * 1000).toISOString(),
          external_id: null,
          news_feed: { id: 's1', name: 'Reuters' },
          is_paywalled: false,
          tag: {
            id: 't1',
            title: 'Football',
            category: { id: 'c1', name: 'Sports' },
          },
        }}
      />,
    )

    expect(screen.getByText('Football')).toBeInTheDocument()
    expect(screen.getByText('Reuters').closest('p')).toHaveTextContent(
      'Reuters | Football | 22 minutes ago',
    )
  })

  it('renders no vote buttons', () => {
    render(
      <NewsFeedEntry
        source="feed"
        entry={{
          id: '1',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: NOW.toISOString(),
          external_id: null,
          news_feed: { id: 's1', name: 'Reuters' },
          is_paywalled: false,
          tag: null,
        }}
      />,
    )

    expect(
      screen.queryByRole('button', { name: /upvote|downvote/i }),
    ).not.toBeInTheDocument()
  })

  it('passes the whole entry to the bookmark button', () => {
    const entry = {
      id: '1',
      title: 'Breaking news',
      url: 'https://example.com/1',
      date: NOW.toISOString(),
      external_id: null,
      news_feed: { id: 's1', name: 'Reuters' },
      is_paywalled: false,
      tag: null,
      bookmarked: true,
    }

    render(<NewsFeedEntry entry={entry} source="feed" />)

    expect(BookmarkButtonMock.mock.calls[0][0]).toEqual({ entry })
  })

  it('shows a paywall icon next to the source when the entry is paywalled', () => {
    render(
      <NewsFeedEntry
        source="feed"
        entry={{
          id: '1',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: new Date(NOW.getTime() - 22 * 60 * 1000).toISOString(),
          external_id: null,
          news_feed: { id: 's1', name: 'Reuters' },
          is_paywalled: true,
          tag: null,
        }}
      />,
    )

    expect(screen.getByRole('img', { name: 'Paywalled' })).toBeInTheDocument()
  })

  it('does not show a paywall icon when the entry is not paywalled', () => {
    render(
      <NewsFeedEntry
        source="feed"
        entry={{
          id: '1',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: new Date(NOW.getTime() - 22 * 60 * 1000).toISOString(),
          external_id: null,
          news_feed: { id: 's1', name: 'Reuters' },
          is_paywalled: false,
          tag: null,
        }}
      />,
    )

    expect(
      screen.queryByRole('img', { name: 'Paywalled' }),
    ).not.toBeInTheDocument()
  })

  it.each(['feed', 'bookmarks'] as const)(
    'sends an open with the entry id and %s source when the title is clicked',
    (source) => {
      render(
        <NewsFeedEntry
          source={source}
          entry={{
            id: 'entry-7',
            title: 'Breaking news',
            url: 'https://example.com/7',
            date: new Date(NOW.getTime() - 22 * 60 * 1000).toISOString(),
            external_id: null,
            news_feed: { id: 's1', name: 'Reuters' },
            is_paywalled: false,
            tag: null,
          }}
        />,
      )

      fireEvent.click(screen.getByRole('link', { name: 'Breaking news' }))

      expect(sendEntryOpenMock).toHaveBeenCalledTimes(1)
      expect(sendEntryOpenMock).toHaveBeenCalledWith('entry-7', source)
    },
  )

  it('sends an open when the title is middle-clicked', () => {
    render(
      <NewsFeedEntry
        source="feed"
        entry={{
          id: 'entry-7',
          title: 'Breaking news',
          url: 'https://example.com/7',
          date: new Date(NOW.getTime() - 22 * 60 * 1000).toISOString(),
          external_id: null,
          news_feed: { id: 's1', name: 'Reuters' },
          is_paywalled: false,
          tag: null,
        }}
      />,
    )

    auxClick(screen.getByRole('link', { name: 'Breaking news' }), 1)

    expect(sendEntryOpenMock).toHaveBeenCalledWith('entry-7', 'feed')
  })

  const entryWithEntities = (
    entities: NewsEntryEntityOut[] | undefined,
  ): NewsEntryOut => ({
    id: '1',
    title: 'Breaking news',
    url: 'https://example.com/1',
    date: NOW.toISOString(),
    external_id: null,
    news_feed: { id: 's1', name: 'Reuters' },
    is_paywalled: false,
    tag: null,
    entities,
  })

  it('renders a chip for each entity', () => {
    render(
      <NewsFeedEntry
        source="feed"
        entry={entryWithEntities([
          { id: 'e-ada', name: 'Ada Lovelace', rule: null },
          { id: 'e-grace', name: 'Grace Hopper', rule: 'follow' },
        ])}
      />,
    )

    const group = screen.getByRole('group', { name: 'Entities' })
    expect(group).toHaveClass('flex-wrap')
    expect(
      within(group)
        .getAllByRole('button')
        .map((chip) => chip.textContent),
    ).toEqual(['Ada Lovelace', 'Grace Hopper'])
  })

  it.each([
    ['empty', []],
    ['missing', undefined],
  ])('renders no entity row when entities are %s', (_label, entities) => {
    render(<NewsFeedEntry source="feed" entry={entryWithEntities(entities)} />)

    expect(screen.queryByRole('group', { name: 'Entities' })).toBeNull()
  })

  const quake = {
    id: '9',
    title: 'Earthquake hits Turkey',
    url: 'https://example.com/9',
    date: new Date(NOW.getTime() - 60 * 60 * 1000).toISOString(),
    external_id: null,
    news_feed: { id: 's1', name: 'Reuters' },
    is_paywalled: false,
    tag: null,
  }

  it('shows the Breaking badge before the title when breaking', () => {
    render(<NewsFeedEntry source="feed" entry={quake} isBreaking />)

    expect(screen.getByText('Breaking')).toBeInTheDocument()
  })

  it('shows no Breaking badge by default', () => {
    render(<NewsFeedEntry source="feed" entry={quake} />)

    expect(screen.queryByText('Breaking')).not.toBeInTheDocument()
  })
})
