import type { ReactNode } from 'react'
import type * as ReactRouter from '@tanstack/react-router'
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { TopStoryItemOut } from '@/api/openapi'
import { sendEntryOpen, sendStoryExpand } from '@/api/readerEvents'
import { useStoryBookmark } from '@/hooks/useStoryBookmark'

import { makeTopStoryItem } from '../../testFixtures'
import type { StoryStatus } from '../../utils/storyStatus'
import { TopStoryItem } from '.'

vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactRouter>()
  return {
    ...actual,
    Link: ({
      to,
      params,
      hash,
      children,
      ...rest
    }: {
      to: string
      params?: Record<string, string>
      hash?: string
      children?: ReactNode
      'aria-label'?: string
      className?: string
    }) => {
      const path = Object.entries(params ?? {}).reduce(
        (url, [key, value]) => url.replace('$' + key, value),
        to,
      )
      return (
        <a href={hash ? path + '#' + hash : path} {...rest}>
          {children}
        </a>
      )
    },
  }
})

vi.mock('@/api/readerEvents', () => ({
  sendEntryOpen: vi.fn(() => Promise.resolve()),
  sendStoryExpand: vi.fn(() => Promise.resolve()),
}))

vi.mock('@/hooks/useStoryBookmark', () => ({ useStoryBookmark: vi.fn() }))

const useStoryBookmarkMock = vi.mocked(useStoryBookmark)
const toggleSaved = vi.fn()
const savedState = (isBookmarked: boolean) =>
  useStoryBookmarkMock.mockReturnValue({
    isBookmarked,
    toggleBookmark: toggleSaved,
  })

const sendEntryOpenMock = vi.mocked(sendEntryOpen)
const sendStoryExpandMock = vi.mocked(sendStoryExpand)

const auxClick = (el: Element) =>
  fireEvent(el, new MouseEvent('auxclick', { bubbles: true, button: 1 }))

const renderItem = ({
  item = {},
  status = 'seen',
  isOpen = false,
}: {
  item?: Partial<TopStoryItemOut>
  status?: StoryStatus
  isOpen?: boolean
} = {}) => {
  const onToggle = vi.fn()
  render(
    <TopStoryItem
      item={makeTopStoryItem(item)}
      status={status}
      isOpen={isOpen}
      onToggle={onToggle}
    />,
  )
  return { onToggle }
}

const titleButton = (name = 'Verstappen takes the title in Las Vegas') =>
  screen.getByRole('button', { name: new RegExp(name) })

describe('TopStoryItem', () => {
  beforeEach(() => {
    sendEntryOpenMock.mockClear()
    sendStoryExpandMock.mockClear()
    toggleSaved.mockClear()
    useStoryBookmarkMock.mockClear()
    savedState(false)
  })

  it('offers to bookmark the story beside its title', async () => {
    const onToggle = vi.fn()
    render(
      <TopStoryItem
        item={makeTopStoryItem({ story_id: 'story-9', bookmarked: false })}
        status="seen"
        isOpen={false}
        onToggle={onToggle}
      />,
    )

    const save = screen.getByRole('button', { name: 'Bookmark story' })
    expect(save).toHaveAttribute('aria-pressed', 'false')
    await userEvent.click(save)

    expect(toggleSaved).toHaveBeenCalledOnce()
    // Saving doesn't expand or collapse the story.
    expect(onToggle).not.toHaveBeenCalled()
    expect(useStoryBookmarkMock).toHaveBeenCalledWith({
      storyId: 'story-9',
      bookmarked: false,
    })
  })

  it('offers to share the story beside its title', async () => {
    const { onToggle } = renderItem({ item: { story_id: 'story-9' } })

    await userEvent.click(screen.getByRole('button', { name: 'Share story' }))

    expect(await screen.findByRole('textbox', { name: 'Link' })).toHaveValue(
      `${window.location.origin}/s/story-9`,
    )
    // Sharing doesn't expand or collapse the story.
    expect(onToggle).not.toHaveBeenCalled()
  })

  it('shows a saved story as bookmarked', () => {
    savedState(true)
    renderItem({ item: { bookmarked: true } })

    expect(
      screen.getByRole('button', { name: 'Remove story bookmark' }),
    ).toHaveAttribute('aria-pressed', 'true')
  })

  it('keeps the title row as the first button, for expanding', () => {
    renderItem({})

    expect(screen.getAllByRole('button')[0]).toHaveAttribute('aria-expanded')
  })

  it('shows only the rank, headline and chips while collapsed', () => {
    renderItem({ status: 'new', item: { is_paywalled: true } })

    expect(screen.getByText('#1')).toBeInTheDocument()
    expect(titleButton()).toHaveAttribute('aria-expanded', 'false')
    expect(screen.getByText('Motorsport')).toBeInTheDocument()
    expect(screen.getByText('United States')).toBeInTheDocument()
    expect(screen.getByText('New')).toBeInTheDocument()
    expect(screen.getByText('Paywall')).toBeInTheDocument()
    expect(screen.queryByRole('link')).not.toBeInTheDocument()
    expect(screen.queryByText(/12 sources/)).not.toBeInTheDocument()
  })

  it('shows the publishers and source count when open', () => {
    renderItem({ isOpen: true })

    expect(screen.getByRole('link', { name: 'BBC' })).toHaveAttribute(
      'href',
      'https://example.com/entry-1',
    )
    expect(screen.getByRole('link', { name: 'Reuters' })).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: 'BBC' }).closest('p'),
    ).toHaveTextContent('BBC · Reuters · 12 sources')
  })

  it('falls back to the title without a headline', () => {
    renderItem({ item: { headline: null } })

    expect(titleButton('Verstappen wins in Las Vegas')).toBeInTheDocument()
  })

  it.each([1, 4])('uses the same title size at rank %i', (rank) => {
    renderItem({ item: { rank } })
    expect(screen.getByText(/Las Vegas$/)).toHaveClass('text-lg')
  })

  it('shows a solid gold New chip for a new story', () => {
    renderItem({ status: 'new' })

    const chip = screen.getByText('New')
    expect(chip).toHaveClass('border-gold')
    expect(chip).not.toHaveClass('border-dashed')
  })

  it('shows a dashed gold Updated chip for an updated story', () => {
    renderItem({ status: 'updated' })

    expect(screen.getByText('Updated')).toHaveClass(
      'border-dashed',
      'border-gold',
    )
  })

  it('shows no status chip for a seen story', () => {
    renderItem({ status: 'seen' })

    expect(screen.queryByText('New')).not.toBeInTheDocument()
    expect(screen.queryByText('Updated')).not.toBeInTheDocument()
  })

  it('shows a Paywall chip for a paywalled story', () => {
    renderItem({ item: { is_paywalled: true } })
    expect(screen.getByText('Paywall')).toBeInTheDocument()
  })

  it('hides the summary while collapsed', () => {
    renderItem()
    expect(
      screen.queryByText('The Dutch driver sealed his fifth championship.'),
    ).not.toBeInTheDocument()
  })

  it('shows the summary and why it matched when open', () => {
    renderItem({ isOpen: true })

    expect(titleButton()).toHaveAttribute('aria-expanded', 'true')
    expect(
      screen.getByText('The Dutch driver sealed his fifth championship.'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Motorsport (Priority) · 12 sources'),
    ).toBeInTheDocument()
  })

  it('shows only the sources label when nothing matched', () => {
    renderItem({
      isOpen: true,
      item: { matched: { tags: [], regions: [], entities: [] } },
    })

    expect(screen.getByText('12 sources')).toBeInTheDocument()
  })

  it('shows no summary when there is none', () => {
    renderItem({ isOpen: true, item: { summary: null } })

    expect(
      screen.queryByText('The Dutch driver sealed his fifth championship.'),
    ).not.toBeInTheDocument()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('toggles and records an expand when the reader opens it', async () => {
    const { onToggle } = renderItem()

    await userEvent.click(titleButton())

    expect(onToggle).toHaveBeenCalledOnce()
    expect(sendStoryExpandMock).toHaveBeenCalledWith('story-1', 'top_stories')
  })

  it('records no expand when the reader closes it', async () => {
    const { onToggle } = renderItem({ isOpen: true })

    await userEvent.click(titleButton())

    expect(onToggle).toHaveBeenCalledOnce()
    expect(sendStoryExpandMock).not.toHaveBeenCalled()
  })

  it('lists every article behind See all sources', async () => {
    renderItem({ isOpen: true })

    const seeAll = screen.getByRole('button', { name: /See all 12 sources/ })
    expect(seeAll).toHaveAttribute('aria-expanded', 'false')
    expect(
      screen.queryByRole('link', { name: 'Fifth title for Verstappen' }),
    ).not.toBeInTheDocument()

    await userEvent.click(seeAll)

    expect(seeAll).toHaveAttribute('aria-expanded', 'true')
    expect(
      screen.getByRole('link', { name: 'Verstappen champion again' }),
    ).toHaveAttribute('href', 'https://example.com/entry-1')
    expect(
      screen.getByRole('link', { name: 'Fifth title for Verstappen' }),
    ).toBeInTheDocument()
    expect(screen.getByText(/· Reuters · Paywall/)).toBeInTheDocument()
  })

  it('records an open from a publisher link', async () => {
    renderItem({ isOpen: true })

    await userEvent.click(screen.getByRole('link', { name: 'Reuters' }))

    expect(sendEntryOpenMock).toHaveBeenCalledWith('entry-2', 'top_stories')
  })

  it('records an open on a middle-click of an article link', async () => {
    renderItem({ isOpen: true })
    await userEvent.click(
      screen.getByRole('button', { name: /See all 12 sources/ }),
    )

    auxClick(screen.getByRole('link', { name: 'Fifth title for Verstappen' }))

    expect(sendEntryOpenMock).toHaveBeenCalledWith('entry-2', 'top_stories')
  })

  it('links to the story page when open', () => {
    renderItem({ isOpen: true })

    expect(screen.getByRole('link', { name: 'View story' })).toHaveAttribute(
      'href',
      '/stories/story-1',
    )
  })

  it('shows no update count for a single update', () => {
    renderItem()

    expect(screen.queryByText(/updates$/)).not.toBeInTheDocument()
  })

  it('bookmarks only the whole story, with no vote buttons', () => {
    renderItem({ isOpen: true })

    expect(
      screen
        .getAllByRole('button', { name: /bookmark/i })
        .map((b) => b.getAttribute('aria-label')),
    ).toEqual(['Bookmark story'])
    expect(
      screen.queryByRole('button', { name: /vote|upvote/i }),
    ).not.toBeInTheDocument()
  })
})

describe('TopStoryItem for a story with several updates', () => {
  const STORY: Partial<TopStoryItemOut> = {
    title: 'Lisbon transit strike',
    headline: 'Unions accept 9% deal',
    summary: 'Representative summary.',
    update_count: 4,
    period_updates: [
      {
        id: 'u-offer',
        headline: 'Government offers a 6% raise, unions reject it',
        summary: 'An older summary that the timeline leaves out.',
        date: '2026-11-26T10:00:00Z',
        publisher_count: 2,
      },
      {
        id: 'u-deal',
        headline: 'Unions accept 9% deal and end the strike',
        summary: 'Services restart on Monday.',
        date: '2026-11-28T08:00:00Z',
        publisher_count: 3,
      },
    ],
    earlier_updates: [
      {
        id: 'u-shutdown',
        headline: "Strike shuts down Lisbon's metro",
        date: '2026-11-24T06:00:00Z',
      },
    ],
  }

  const renderStory = (previousSeenAt: string | null = null, isOpen = true) =>
    render(
      <TopStoryItem
        item={makeTopStoryItem(STORY)}
        status="updated"
        isOpen={isOpen}
        onToggle={vi.fn()}
        previousSeenAt={previousSeenAt}
      />,
    )

  const TLDR =
    'Lisbon transit workers struck over pay. The unions have accepted a 9% deal.'

  it('shows the start of the TLDR while collapsed', () => {
    render(
      <TopStoryItem
        item={makeTopStoryItem({ ...STORY, tldr: TLDR })}
        status="updated"
        isOpen={false}
        onToggle={vi.fn()}
      />,
    )

    expect(screen.getByText(TLDR)).toHaveClass('line-clamp-2')
    expect(
      screen.queryByRole('region', { name: 'TLDR' }),
    ).not.toBeInTheDocument()
  })

  it('shows the whole TLDR above the updates when open', () => {
    render(
      <TopStoryItem
        item={makeTopStoryItem({ ...STORY, tldr: TLDR })}
        status="updated"
        isOpen
        onToggle={vi.fn()}
      />,
    )

    const region = screen.getByRole('region', { name: 'TLDR' })
    expect(region).toHaveTextContent(TLDR)
    const updates = screen.getByRole('list', { name: 'Updates in this period' })
    expect(
      region.compareDocumentPosition(updates) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    expect(screen.getAllByText(TLDR)).toHaveLength(1)
  })

  it('shows no TLDR for a story without one', () => {
    renderStory(null, false)
    expect(screen.queryByText(/struck over pay/)).not.toBeInTheDocument()
    cleanup()
    renderStory()
    expect(
      screen.queryByRole('region', { name: 'TLDR' }),
    ).not.toBeInTheDocument()
  })

  it('shows how many updates the whole story has in the title row', () => {
    renderStory(null, false)

    expect(
      screen.getByRole('button', { name: /Lisbon transit strike/ }),
    ).toHaveTextContent('4 updates')
  })

  it('hides the updates, marker and publishers while collapsed', () => {
    renderStory(null, false)

    expect(
      screen.queryByRole('list', { name: 'Updates in this period' }),
    ).not.toBeInTheDocument()
    expect(screen.queryByRole('complementary')).not.toBeInTheDocument()
    expect(screen.queryByRole('link')).not.toBeInTheDocument()
    expect(screen.getByText('Updated')).toBeInTheDocument()
  })

  it('links to the story page from the details', () => {
    renderStory()

    expect(screen.getByRole('link', { name: 'View story' })).toHaveAttribute(
      'href',
      '/stories/story-1',
    )
  })

  it('is titled by the story and lists the period updates newest first', () => {
    renderStory()

    expect(
      screen.getByRole('button', { name: /Lisbon transit strike/ }),
    ).toBeInTheDocument()
    const updates = screen.getByRole('list', { name: 'Updates in this period' })
    const rows = within(updates).getAllByRole('listitem')
    expect(rows).toHaveLength(2)
    expect(rows[0]).toHaveTextContent('28 Nov · 3 sources')
    expect(rows[0]).toHaveTextContent(
      'Unions accept 9% deal and end the strike',
    )
    expect(rows[1]).toHaveTextContent('26 Nov · 2 sources')
    expect(rows[1]).toHaveTextContent(
      'Government offers a 6% raise, unions reject it',
    )
    expect(
      within(rows[1]).getByRole('link', {
        name: 'Government offers a 6% raise, unions reject it',
      }),
    ).toHaveAttribute('href', '/stories/story-1#update-u-offer')
  })

  it('shows only the newest update summary, on the first row', () => {
    renderStory()

    const [first] = within(
      screen.getByRole('list', { name: 'Updates in this period' }),
    ).getAllByRole('listitem')
    expect(first).toHaveTextContent('Services restart on Monday.')
    expect(
      screen.queryByText('An older summary that the timeline leaves out.'),
    ).not.toBeInTheDocument()
  })

  it('marks the updates that started after the previous visit', () => {
    renderStory('2026-11-27T00:00:00Z')

    const rows = within(
      screen.getByRole('list', { name: 'Updates in this period' }),
    ).getAllByRole('listitem')
    expect(rows[0]).toHaveTextContent('New since your visit')
    expect(rows[1]).not.toHaveTextContent('New since your visit')
  })

  it('shows earlier updates in the story marker', () => {
    renderStory()

    const marker = screen.getByRole('complementary', {
      name: 'Earlier in this story',
    })
    expect(marker).toHaveTextContent("Strike shuts down Lisbon's metro")
    // 4 updates: 2 in the period, 1 listed earlier, so 1 more.
    expect(marker).toHaveTextContent('+1 more update')
    expect(
      within(marker).getByRole('link', {
        name: 'View story: Lisbon transit strike',
      }),
    ).toHaveAttribute('href', '/stories/story-1')
  })

  it('leaves the marker out when nothing came before the period', () => {
    render(
      <TopStoryItem
        item={makeTopStoryItem({
          ...STORY,
          update_count: 2,
          earlier_updates: [],
        })}
        status="seen"
        isOpen
        onToggle={vi.fn()}
      />,
    )

    expect(screen.queryByRole('complementary')).not.toBeInTheDocument()
  })
})

describe('TopStoryItem for a single-update story', () => {
  it('shows no timeline or marker, even when open', () => {
    render(
      <TopStoryItem
        item={makeTopStoryItem()}
        status="seen"
        isOpen
        onToggle={vi.fn()}
      />,
    )

    expect(
      screen.queryByRole('list', { name: 'Updates in this period' }),
    ).not.toBeInTheDocument()
    expect(screen.queryByRole('complementary')).not.toBeInTheDocument()
    expect(
      screen.getByRole('button', {
        name: /Verstappen takes the title in Las Vegas/,
      }),
    ).toBeInTheDocument()
  })

  it('marks a breaking story with a red rule and a Breaking chip', () => {
    renderItem({ item: { is_breaking: true } })

    expect(screen.getByText('Breaking')).toHaveClass('rounded-full')
    expect(titleButton()).not.toHaveTextContent('Breaking')
    const article = screen.getByRole('article')
    expect(article).toHaveAttribute('data-breaking', 'true')
    expect(article).toHaveClass('shadow-[inset_3px_0_0_#ef4444]')
  })

  it('shows no badge or rule on an ordinary story', () => {
    renderItem()

    expect(screen.queryByText('Breaking')).not.toBeInTheDocument()
    expect(screen.getByRole('article')).not.toHaveClass(
      'shadow-[inset_3px_0_0_#ef4444]',
    )
  })
})
