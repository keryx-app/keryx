import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { AnswerMarkdown } from './AnswerMarkdown'

const reuters = {
  ref: 'a2',
  article_id: 'r',
  publisher: 'Reuters',
  title: 'Cap agreed',
  url: 'https://example.com/r',
}

describe('AnswerMarkdown', () => {
  it('draws source links as numbered chips to the article', () => {
    render(
      <AnswerMarkdown
        markdown="Agreed [1](#source-1)."
        citations={[reuters]}
      />,
    )

    const chip = screen.getByRole('link', { name: 'Source 1: Reuters' })
    expect(chip).toHaveTextContent('1')
    expect(chip).toHaveAttribute('href', 'https://example.com/r')
    expect(chip).toHaveAttribute('target', '_blank')
    expect(chip).toHaveAttribute('rel', 'noopener noreferrer')
  })

  it('renders numbered lists, emphasis and code', () => {
    render(
      <AnswerMarkdown
        markdown={'1. *First* step\n2. Run `vote`'}
        citations={[]}
      />,
    )

    expect(screen.getByRole('list').tagName).toBe('OL')
    expect(screen.getAllByRole('listitem')).toHaveLength(2)
    expect(screen.getByText('First').tagName).toBe('EM')
    expect(screen.getByText('vote').tagName).toBe('CODE')
  })

  it('does not render raw HTML from the answer', () => {
    render(
      <AnswerMarkdown
        markdown={'Hi <img src="x" onerror="alert(1)">'}
        citations={[]}
      />,
    )

    expect(screen.queryByRole('img')).not.toBeInTheDocument()
  })
})
