import { describe, expect, it } from 'vitest'

import { parseAnswer, sourceNumber } from './parseAnswer'

const reuters = {
  ref: 'a2',
  article_id: 'r',
  publisher: 'Reuters',
  title: 'Cap agreed',
  url: 'https://example.com/r',
}
const ft = {
  ref: 'a5',
  article_id: 'f',
  publisher: 'FT',
  title: 'Germany relents',
  url: 'https://example.com/f',
}

describe('parseAnswer', () => {
  it('turns markers into source links numbered by the citation list', () => {
    const [block] = parseAnswer('Agreed [a5]. Backed [a2][a5].', [ft, reuters])

    expect(block).toEqual({
      kind: 'fact',
      markdown: 'Agreed [1](#source-1). Backed [2](#source-2)[1](#source-1).',
    })
  })

  it('reads several refs in one marker and drops unknown ones', () => {
    const [block] = parseAnswer('Both [a2, a9, a5].', [reuters, ft])

    expect(block.markdown).toBe('Both [1](#source-1)[2](#source-2).')
  })

  it('hides markers while streaming, including a half-written one', () => {
    const [block] = parseAnswer('Agreed [a2]. Then [a', [])

    expect(block.markdown).toBe('Agreed . Then')
  })

  it('keeps markdown, such as lists, in one block', () => {
    const [block, ...rest] = parseAnswer(
      'Two things:\n\n- **Cap** agreed [a2]\n- Germany relents [a5]',
      [reuters, ft],
    )

    expect(rest).toEqual([])
    expect(block.markdown).toBe(
      'Two things:\n\n- **Cap** agreed [1](#source-1)\n- Germany relents [2](#source-2)',
    )
  })

  it('splits background paragraphs off and drops their prefix', () => {
    const blocks = parseAnswer(
      'Agreed [a2].\n\nMore [a2].\n\nBackground: Germany imports most gas.',
      [reuters],
    )

    expect(blocks).toEqual([
      {
        kind: 'fact',
        markdown: 'Agreed [1](#source-1).\n\nMore [1](#source-1).',
      },
      { kind: 'background', markdown: 'Germany imports most gas.' },
    ])
  })

  it('returns nothing for an empty answer', () => {
    expect(parseAnswer('', [])).toEqual([])
  })
})

describe('sourceNumber', () => {
  it('reads the number of a source link', () => {
    expect(sourceNumber('#source-3')).toBe(3)
  })

  it('ignores other links', () => {
    expect(sourceNumber('https://example.com')).toBeUndefined()
    expect(sourceNumber(undefined)).toBeUndefined()
  })
})
