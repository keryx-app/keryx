import type { StoryChatCitationOut } from '@/api/openapi'

export type AnswerPart =
  | { type: 'text'; text: string }
  | { type: 'cite'; number: number; citation: StoryChatCitationOut }

export interface AnswerParagraph {
  /** `background`: general context, not from the sources ("Background:"). */
  kind: 'fact' | 'background'
  parts: AnswerPart[]
}

const MARKER = /\[(a\d+(?:\s*,\s*a\d+)*)\]/g
/** The start of a marker still being streamed at the end of the text. */
const PARTIAL_MARKER = /\[(?:a\d*(?:\s*,\s*a?\d*)*)?$/
const BACKGROUND = /^Background:\s*/

/**
 * Splits an answer into paragraphs, turning citation markers (`[a2]`,
 * `[a1, a3]`) into numbered parts. A citation's number is its place in
 * `citations` (the order the answer first cites them), so the chips match
 * the source list under the answer. Markers for articles not in
 * `citations` are dropped, which is also how markers look while the answer
 * streams (citations arrive with `done`). A paragraph that starts with
 * "Background:" is marked as background and loses the prefix.
 */
export const parseAnswer = (
  text: string,
  citations: StoryChatCitationOut[],
): AnswerParagraph[] => {
  const numbers = new Map(citations.map((c, i) => [c.ref, i + 1]))
  return text
    .replace(PARTIAL_MARKER, '')
    .split(/\n\s*\n/)
    .map((paragraph) => paragraph.trim())
    .filter(Boolean)
    .map((paragraph) => {
      const isBackground = BACKGROUND.test(paragraph)
      const body = paragraph.replace(BACKGROUND, '')
      const parts: AnswerPart[] = []
      let last = 0
      for (const match of body.matchAll(MARKER)) {
        if (match.index > last) {
          parts.push({ type: 'text', text: body.slice(last, match.index) })
        }
        for (const ref of match[1].split(',').map((r) => r.trim())) {
          const number = numbers.get(ref)
          if (number !== undefined) {
            parts.push({
              type: 'cite',
              number,
              citation: citations[number - 1],
            })
          }
        }
        last = match.index + match[0].length
      }
      if (last < body.length) {
        parts.push({ type: 'text', text: body.slice(last) })
      }
      return { kind: isBackground ? 'background' : 'fact', parts }
    })
}
