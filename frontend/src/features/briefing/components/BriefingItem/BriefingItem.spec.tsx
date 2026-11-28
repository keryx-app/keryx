import type { ReactNode } from 'react'
import type * as ReactRouter from '@tanstack/react-router'
import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { sendEntryOpen } from '@/api/readerEvents'

import { makeBriefingItem } from '../../testFixtures'
import { BriefingItem } from '.'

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
}))

const sendEntryOpenMock = vi.mocked(sendEntryOpen)

const auxClick = (el: Element) =>
  fireEvent(el, new MouseEvent('auxclick', { bubbles: true, button: 1 }))

const renderItem = (
  overrides: Parameters<typeof makeBriefingItem>[0] = {},
  isOpen = false,
) => {
  const onToggle = vi.fn()
  render(
    <BriefingItem
      item={makeBriefingItem(overrides)}
      number={3}
      isOpen={isOpen}
      onToggle={onToggle}
    />,
  )
  return { onToggle }
}

describe('BriefingItem', () => {
  beforeEach(() => sendEntryOpenMock.mockClear())

  it('shows the number, headline, chips, publishers and source count', () => {
    renderItem({
      regions: [{ id: 'r', name: 'France' }],
      publisher_count: 5,
    })

    expect(screen.getByText('3')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Election called for March' }),
    ).toHaveAttribute('aria-expanded', 'false')
    expect(screen.getByText('Politics')).toBeInTheDocument()
    expect(screen.getByText('France')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'BBC' })).toHaveAttribute(
      'href',
      'https://example.com/entry-1',
    )
    expect(screen.getByText(/5 sources/)).toBeInTheDocument()
  })

  it('marks an item that is part of a bigger story', () => {
    renderItem({
      story: {
        id: 'story-1',
        title: 'Jensen Huang scandal at Nvidia',
        update_count: 4,
        earlier_updates: [
          {
            id: 'u20',
            headline: 'Huang resigns amid affairs and intelligence scandal',
            date: '2026-11-20T09:00:00Z',
          },
        ],
      },
    })

    expect(
      screen.getByRole('complementary', {
        name: 'Part of Jensen Huang scandal at Nvidia',
      }),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Huang resigns amid affairs and intelligence scandal'),
    ).toBeInTheDocument()
    expect(screen.getByText('+2 more updates')).toBeInTheDocument()
    expect(
      screen.getByRole('link', {
        name: 'View story: Jensen Huang scandal at Nvidia',
      }),
    ).toHaveAttribute('href', '/stories/story-1')
  })

  it('shows no marker for a single-update story', () => {
    renderItem({ story: null })

    expect(screen.queryByRole('complementary')).not.toBeInTheDocument()
  })

  it('marks new items with a labelled dot', () => {
    renderItem({ is_new: true })
    expect(screen.getByRole('img', { name: 'New' })).toBeInTheDocument()
  })

  it('shows a Paywall chip on paywalled items', () => {
    renderItem({ is_paywalled: true })
    expect(screen.getByText('Paywall')).toBeInTheDocument()
  })

  it('has no vote or bookmark buttons', () => {
    renderItem()

    expect(
      screen.queryByRole('button', { name: /upvote|downvote|bookmark/i }),
    ).not.toBeInTheDocument()
  })

  it('calls onToggle when the headline is clicked', async () => {
    const { onToggle } = renderItem()
    await userEvent.click(
      screen.getByRole('button', { name: 'Election called for March' }),
    )
    expect(onToggle).toHaveBeenCalledTimes(1)
  })

  it('uses the singular for a single source', () => {
    renderItem({ publisher_count: 1 }, true)
    expect(
      screen.getByRole('button', { name: 'See all 1 source' }),
    ).toBeInTheDocument()
  })

  it('hides the details while collapsed', () => {
    renderItem({}, false)
    expect(
      screen.queryByText('The prime minister called an early vote.'),
    ).not.toBeInTheDocument()
  })

  it('shows summary, new-article line, why line and sources when open', async () => {
    renderItem({ new_article_count: 2, publisher_count: 2 }, true)

    expect(
      screen.getByText('The prime minister called an early vote.'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('2 new articles since you last looked'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Matched: Politics (Priority).'),
    ).toBeInTheDocument()

    await userEvent.click(
      screen.getByRole('button', { name: 'See all 2 sources' }),
    )
    expect(
      screen.getByRole('link', { name: 'Snap vote in March' }),
    ).toHaveAttribute('href', 'https://example.com/entry-2')
  })

  it('shows the group title and a pending status while the summary is written', () => {
    renderItem(
      { headline: 'Group title', summary: null, summary_pending: true },
      true,
    )
    expect(
      screen.getByRole('button', { name: 'Group title' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('Writing a summary…')
  })

  it('replaces the pending status with the summary when it arrives', () => {
    const props = { number: 1, isOpen: true, onToggle: vi.fn() }
    const { rerender } = render(
      <BriefingItem
        {...props}
        item={makeBriefingItem({ summary: null, summary_pending: true })}
      />,
    )
    expect(screen.getByRole('status')).toBeInTheDocument()

    rerender(
      <BriefingItem
        {...props}
        item={makeBriefingItem({
          headline: 'Snap election in March',
          summary: 'Filled in.',
          summary_pending: false,
        })}
      />,
    )

    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(screen.getByText('Filled in.')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Snap election in March' }),
    ).toBeInTheDocument()
  })

  it('shows no pending status after generation failed', () => {
    renderItem({ summary: null, summary_pending: false }, true)
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('links an Also headline straight to its article and never expands', () => {
    renderItem({ tier: 'also' }, true)

    const link = screen.getByRole('link', { name: 'Election called for March' })
    expect(link).toHaveAttribute('href', 'https://example.com/entry-1')
    expect(link).toHaveAttribute('target', '_blank')
    expect(
      screen.queryByText('The prime minister called an early vote.'),
    ).not.toBeInTheDocument()
  })

  it('sends a briefing open when a publisher link is clicked', () => {
    renderItem()

    fireEvent.click(screen.getByRole('link', { name: 'Reuters' }))

    expect(sendEntryOpenMock).toHaveBeenCalledTimes(1)
    expect(sendEntryOpenMock).toHaveBeenCalledWith('entry-2', 'briefing')
  })

  it('sends a briefing open when a "See all sources" article is clicked', async () => {
    renderItem({}, true)
    await userEvent.click(
      screen.getByRole('button', { name: 'See all 2 sources' }),
    )

    fireEvent.click(screen.getByRole('link', { name: 'Snap vote in March' }))

    expect(sendEntryOpenMock).toHaveBeenCalledWith('entry-2', 'briefing')
  })

  it('sends a briefing open when an Also headline is clicked', () => {
    renderItem({ tier: 'also' })

    fireEvent.click(
      screen.getByRole('link', { name: 'Election called for March' }),
    )

    expect(sendEntryOpenMock).toHaveBeenCalledWith('entry-1', 'briefing')
  })

  it('sends a briefing open when an article is middle-clicked', () => {
    renderItem()

    auxClick(screen.getByRole('link', { name: 'BBC' }))

    expect(sendEntryOpenMock).toHaveBeenCalledWith('entry-1', 'briefing')
  })

  it('sends no open when an expandable headline is clicked', async () => {
    renderItem()

    await userEvent.click(
      screen.getByRole('button', { name: 'Election called for March' }),
    )

    expect(sendEntryOpenMock).not.toHaveBeenCalled()
  })
})
