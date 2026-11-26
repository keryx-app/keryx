import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { TopStoryItemOut } from '@/api/openapi'
import { sendEntryOpen, sendStoryExpand } from '@/api/readerEvents'

import { makeTopStoryItem } from '../../testFixtures'
import type { StoryStatus } from '../../utils/storyStatus'
import { TopStoryItem } from '.'

vi.mock('@/api/readerEvents', () => ({
  sendEntryOpen: vi.fn(() => Promise.resolve()),
  sendStoryExpand: vi.fn(() => Promise.resolve()),
}))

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
  })

  it('shows the rank, headline, chips, publishers and source count', () => {
    renderItem()

    expect(screen.getByText('#1')).toBeInTheDocument()
    expect(titleButton()).toHaveAttribute('aria-expanded', 'false')
    expect(screen.getByText('Motorsport')).toBeInTheDocument()
    expect(screen.getByText('United States')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'BBC' })).toHaveAttribute(
      'href',
      'https://example.com/entry-1',
    )
    expect(screen.getByRole('link', { name: 'Reuters' })).toBeInTheDocument()
    expect(screen.getByText(/· 12 sources/)).toBeInTheDocument()
  })

  it('falls back to the title without a headline', () => {
    renderItem({ item: { headline: null } })

    expect(titleButton('Verstappen wins in Las Vegas')).toBeInTheDocument()
  })

  it('uses the larger title for ranks 1 to 3 only', () => {
    renderItem({ item: { rank: 3 } })
    expect(screen.getByText(/Las Vegas$/)).toHaveClass('text-2xl')
  })

  it('uses the smaller title from rank 4', () => {
    renderItem({ item: { rank: 4 } })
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
    renderItem()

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

  it('has no bookmark or vote buttons', () => {
    renderItem({ isOpen: true })

    expect(
      screen.queryByRole('button', { name: /bookmark|vote|upvote/i }),
    ).not.toBeInTheDocument()
  })
})
