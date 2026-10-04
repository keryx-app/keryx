import { render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { BookmarkButton } from '../BookmarkButton'
import { NewsVoteButtons } from '../NewsVoteButtons'
import { NewsFeedEntry } from '.'

vi.mock('../NewsVoteButtons', () => ({
  NewsVoteButtons: vi.fn(() => null),
}))

vi.mock('../BookmarkButton', () => ({
  BookmarkButton: vi.fn(() => null),
}))

const NewsVoteButtonsMock = vi.mocked(NewsVoteButtons)
const BookmarkButtonMock = vi.mocked(BookmarkButton)

const NOW = new Date('2026-08-03T12:00:00Z')

describe('NewsFeedEntry', () => {
  beforeEach(() => {
    NewsVoteButtonsMock.mockClear()
    BookmarkButtonMock.mockClear()
    vi.useFakeTimers()
    vi.setSystemTime(NOW)
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('renders the title as a link to the article', () => {
    render(
      <NewsFeedEntry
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

  it('renders vote buttons seeded with the entry current vote', () => {
    render(
      <NewsFeedEntry
        entry={{
          id: '1',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: NOW.toISOString(),
          external_id: null,
          news_feed: { id: 's1', name: 'Reuters' },
          is_paywalled: false,
          tag: null,
          vote: 'upvote',
        }}
      />,
    )

    expect(NewsVoteButtonsMock.mock.calls[0][0]).toEqual({
      newsEntryId: '1',
      vote: 'upvote',
    })
  })

  it('passes null to vote buttons when the entry has no vote', () => {
    render(
      <NewsFeedEntry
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

    expect(NewsVoteButtonsMock.mock.calls[0][0]).toEqual({
      newsEntryId: '1',
      vote: null,
    })
  })

  it('renders the bookmark button seeded with the entry current bookmarked state', () => {
    render(
      <NewsFeedEntry
        entry={{
          id: '1',
          title: 'Breaking news',
          url: 'https://example.com/1',
          date: NOW.toISOString(),
          external_id: null,
          news_feed: { id: 's1', name: 'Reuters' },
          is_paywalled: false,
          tag: null,
          bookmarked: true,
        }}
      />,
    )

    expect(BookmarkButtonMock.mock.calls[0][0]).toEqual({
      newsEntryId: '1',
      bookmarked: true,
    })
  })

  it('passes false to the bookmark button when the entry has no bookmarked field', () => {
    render(
      <NewsFeedEntry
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

    expect(BookmarkButtonMock.mock.calls[0][0]).toEqual({
      newsEntryId: '1',
      bookmarked: false,
    })
  })

  it('shows a paywall icon next to the source when the entry is paywalled', () => {
    render(
      <NewsFeedEntry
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
})
