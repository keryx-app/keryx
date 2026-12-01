import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { NewsFeedEntry } from '../NewsFeedEntry'
import { NewsGroup } from '.'

vi.mock('../NewsFeedEntry', () => ({
  NewsFeedEntry: vi.fn(() => null),
}))

const NewsFeedEntryMock = vi.mocked(NewsFeedEntry)

const buildGroup = (entryCount: number) => ({
  id: 'g1',
  title: 'AI and the future of work',
  tag: { id: 't1', title: 'AI', category: { id: 'c1', name: 'Technology' } },
  entries: Array.from({ length: entryCount }, (_, i) => ({
    id: `${i + 1}`,
    title: `Entry ${i + 1}`,
    url: `https://example.com/${i + 1}`,
    date: '2026-08-03T11:00:00Z',
    external_id: null,
    news_feed: { id: `s${i + 1}`, name: `Source ${i + 1}` },
    is_paywalled: false,
    tag: null,
  })),
})

describe('NewsGroup', () => {
  beforeEach(() => {
    NewsFeedEntryMock.mockClear()
  })

  it('renders the group title and a pluralized source count', () => {
    render(<NewsGroup group={buildGroup(2)} source="feed" />)

    expect(
      screen.getByRole('button', { name: /AI and the future of work/ }),
    ).toBeInTheDocument()
    expect(screen.getByText('2 sources')).toBeInTheDocument()
  })

  it('uses the singular "source" for a single-entry group', () => {
    render(<NewsGroup group={buildGroup(1)} source="feed" />)

    expect(screen.getByText('1 source')).toBeInTheDocument()
  })

  it('renders expanded by default, with a NewsFeedEntry for every member', () => {
    const group = buildGroup(2)
    render(<NewsGroup group={group} source="feed" />)

    expect(
      screen.getByRole('button', { name: /AI and the future of work/ }),
    ).toHaveAttribute('aria-expanded', 'true')
    expect(NewsFeedEntryMock.mock.calls.map(([props]) => props)).toEqual([
      { entry: group.entries[0], source: 'feed' },
      { entry: group.entries[1], source: 'feed' },
    ])
  })

  it('collapses the entries when the trigger is clicked, and re-expands on a second click', async () => {
    const user = userEvent.setup()
    render(<NewsGroup group={buildGroup(2)} source="feed" />)
    const trigger = screen.getByRole('button', {
      name: /AI and the future of work/,
    })

    await user.click(trigger)
    expect(trigger).toHaveAttribute('aria-expanded', 'false')

    await user.click(trigger)
    expect(trigger).toHaveAttribute('aria-expanded', 'true')
  })

  it('shows the Breaking badge in the title row of a breaking group', () => {
    render(
      <NewsGroup
        group={{ ...buildGroup(2), is_breaking: true }}
        source="feed"
      />,
    )

    expect(screen.getByText('Breaking')).toBeInTheDocument()
  })

  it('shows no Breaking badge on an ordinary group', () => {
    render(<NewsGroup group={buildGroup(2)} source="feed" />)

    expect(screen.queryByText('Breaking')).not.toBeInTheDocument()
  })
})
