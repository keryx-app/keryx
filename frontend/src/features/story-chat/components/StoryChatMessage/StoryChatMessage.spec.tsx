import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { StoryChatMessage } from './StoryChatMessage'

const citation = (ref: string, publisher: string) => ({
  ref,
  article_id: `id-${ref}`,
  publisher,
  title: `${publisher} article`,
  url: `https://example.com/${ref}`,
})

const answer = (text: string, citations = [citation('a2', 'Reuters')]) => ({
  id: 'm2',
  role: 'assistant' as const,
  text,
  citations,
})

describe('StoryChatMessage', () => {
  it('shows a question as plain text', () => {
    render(
      <StoryChatMessage
        message={{ id: 'm1', role: 'user', text: 'Why?', citations: [] }}
      />,
    )

    expect(screen.getByText('Why?')).toBeInTheDocument()
    expect(screen.queryByRole('article')).not.toBeInTheDocument()
  })

  it('turns citation markers into numbered links to the articles', () => {
    render(
      <StoryChatMessage
        message={answer('Agreed [a5]. Backed [a2].', [
          citation('a5', 'FT'),
          citation('a2', 'Reuters'),
        ])}
      />,
    )

    const first = screen.getByRole('link', { name: 'Source 1: FT' })
    expect(first).toHaveTextContent('1')
    expect(first).toHaveAttribute('href', 'https://example.com/a5')
    expect(first).toHaveAttribute('target', '_blank')
    expect(first).toHaveAttribute('rel', 'noopener noreferrer')
    expect(
      screen.getByRole('link', { name: 'Source 2: Reuters' }),
    ).toHaveAttribute('href', 'https://example.com/a2')
    expect(screen.queryByText(/\[a/)).not.toBeInTheDocument()
  })

  it('lists the cited sources under the answer', () => {
    render(<StoryChatMessage message={answer('Agreed [a2].')} />)

    const sources = screen.getByRole('list', { name: 'Sources' })
    expect(within(sources).getByRole('link')).toHaveTextContent('1 Reuters')
  })

  it('marks background passages', () => {
    render(
      <StoryChatMessage
        message={answer('Agreed [a2].\n\nBackground: Germany imports gas.')}
      />,
    )

    expect(screen.getByText('Background ·')).toBeInTheDocument()
    expect(screen.getByText('Germany imports gas.')).toBeInTheDocument()
  })

  it('shows a streaming answer without markers or sources', () => {
    render(
      <StoryChatMessage
        message={answer('Agreed [a2]. Then [a', [])}
        streaming
      />,
    )

    expect(screen.getByRole('article', { name: 'Answer' })).toHaveAttribute(
      'aria-busy',
      'true',
    )
    expect(screen.queryByRole('link')).not.toBeInTheDocument()
    expect(screen.queryByText(/\[a/)).not.toBeInTheDocument()
  })
})
