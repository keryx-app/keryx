import { describe, expect, it } from 'vitest'

import { parseAnswer } from './parseAnswer'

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
  it('numbers citations by their place in the citation list', () => {
    const [paragraph] = parseAnswer('Agreed [a5]. Backed [a2][a5].', [
      ft,
      reuters,
    ])

    expect(paragraph).toEqual({
      kind: 'fact',
      parts: [
        { type: 'text', text: 'Agreed ' },
        { type: 'cite', number: 1, citation: ft },
        { type: 'text', text: '. Backed ' },
        { type: 'cite', number: 2, citation: reuters },
        { type: 'cite', number: 1, citation: ft },
        { type: 'text', text: '.' },
      ],
    })
  })

  it('reads several refs in one marker and drops unknown ones', () => {
    const [paragraph] = parseAnswer('Both [a2, a9, a5].', [reuters, ft])

    expect(paragraph.parts).toEqual([
      { type: 'text', text: 'Both ' },
      { type: 'cite', number: 1, citation: reuters },
      { type: 'cite', number: 2, citation: ft },
      { type: 'text', text: '.' },
    ])
  })

  it('hides markers while streaming, including a half-written one', () => {
    const [paragraph] = parseAnswer('Agreed [a2]. Then [a', [])

    expect(paragraph.parts).toEqual([
      { type: 'text', text: 'Agreed ' },
      { type: 'text', text: '. Then' },
    ])
  })

  it('splits paragraphs and marks background ones', () => {
    const paragraphs = parseAnswer(
      'Agreed [a2].\n\nBackground: Germany imports most gas.',
      [reuters],
    )

    expect(paragraphs.map((p) => p.kind)).toEqual(['fact', 'background'])
    expect(paragraphs[1].parts).toEqual([
      { type: 'text', text: 'Germany imports most gas.' },
    ])
  })

  it('returns nothing for an empty answer', () => {
    expect(parseAnswer('', [])).toEqual([])
  })
})
