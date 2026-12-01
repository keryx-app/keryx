import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { StoryPageUpdateOut } from '@/api/openapi'

import { makeArticle, makeUpdate } from '../../testFixtures'
import { StoryUpdateItem } from '.'

const renderUpdate = (
  update: Partial<StoryPageUpdateOut> = {},
  { isLatest = false } = {},
) => {
  const onToggleBookmark = vi.fn()
  render(
    <ol>
      <StoryUpdateItem
        update={makeUpdate(update)}
        isLatest={isLatest}
        isLast={isLatest}
        onToggleBookmark={onToggleBookmark}
        timeZone="UTC"
      />
    </ol>,
  )
  return { onToggleBookmark }
}

const FIVE_ARTICLES = ['A', 'B', 'C', 'D', 'E'].map((letter) =>
  makeArticle({ id: `article-${letter}`, title: `Article ${letter}` }),
)

describe('StoryUpdateItem', () => {
  it('shows the date, headline, summary and articles', () => {
    renderUpdate({
      articles: [makeArticle({ publisher: 'AP', is_paywalled: true })],
    })

    expect(screen.getByText('28 Nov')).toBeInTheDocument()
    expect(
      screen.getByRole('heading', {
        name: 'Unions accept 9% deal and end the Lisbon transit strike',
      }),
    ).toBeInTheDocument()
    expect(screen.getByText('Services restart on Monday.')).toBeInTheDocument()
    expect(
      screen.getByRole('link', {
        name: 'Lisbon transit strike ends after 9% pay deal',
      }),
    ).toHaveAttribute('href', 'https://example.com/article-1')
    expect(screen.getByText('Paywall')).toBeInTheDocument()
  })

  it('marks the latest update', () => {
    renderUpdate({}, { isLatest: true })

    expect(screen.getByText('Latest')).toBeInTheDocument()
  })

  it('says a summary is being written while it is pending', () => {
    renderUpdate({ summary: null, summary_pending: true })

    expect(screen.getByRole('status')).toHaveTextContent('Writing a summary…')
  })

  it('shows nothing in place of a summary that failed', () => {
    renderUpdate({ summary: null, summary_pending: false })

    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('collapses long article lists until asked', async () => {
    renderUpdate({ articles: FIVE_ARTICLES })

    expect(screen.getAllByRole('link')).toHaveLength(3)

    await userEvent.click(
      screen.getByRole('button', { name: 'Show 2 more sources' }),
    )

    expect(screen.getAllByRole('link')).toHaveLength(5)
    expect(
      screen.queryByRole('button', { name: /more sources?/ }),
    ).not.toBeInTheDocument()
  })

  it('toggles an article bookmark', async () => {
    const { onToggleBookmark } = renderUpdate({
      articles: [makeArticle({ bookmarked: true })],
    })

    const button = screen.getByRole('button', {
      name: 'Remove bookmark: Lisbon transit strike ends after 9% pay deal',
    })
    expect(button).toHaveAttribute('aria-pressed', 'true')
    await userEvent.click(button)

    expect(onToggleBookmark).toHaveBeenCalledWith('article-1', false)
  })

  it('shows the Breaking badge on a breaking update', () => {
    renderUpdate({ is_breaking: true })

    expect(screen.getByText('Breaking')).toBeInTheDocument()
  })

  it('shows no Breaking badge on an ordinary update', () => {
    renderUpdate()

    expect(screen.queryByText('Breaking')).not.toBeInTheDocument()
  })
})
