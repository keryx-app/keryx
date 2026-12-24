import type { StoryChatCitationOut } from '@/api/openapi'

export interface AnswerBlock {
  /** `background`: general context, not from the sources ("Background:"). */
  kind: 'fact' | 'background'
  /** Markdown, with citation markers turned into `[n](#source-n)` links. */
  markdown: string
}

const MARKER = /\[(a\d+(?:\s*,\s*a\d+)*)\]/g
/** The start of a marker still being streamed at the end of the text. */
const PARTIAL_MARKER = /\[(?:a\d*(?:\s*,\s*a?\d*)*)?$/
const BACKGROUND = /^Background:\s*/
const SOURCE_HREF = /^#source-(\d+)$/

/** The source number a link made by `parseAnswer` points to, if it is one. */
export const sourceNumber = (href: string | undefined): number | undefined => {
  const match = href?.match(SOURCE_HREF)
  return match ? Number(match[1]) : undefined
}

/**
 * Splits a markdown answer into blocks to render, turning citation markers
 * (`[a2]`, `[a1, a3]`) into `[n](#source-n)` links. A citation's number is
 * its place in `citations` (the order the answer first cites them), so the
 * chips match the source list under the answer. Markers for articles not in
 * `citations` are dropped, which is also how markers look while the answer
 * streams (citations arrive with `done`). A paragraph that starts with
 * "Background:" becomes its own background block without the prefix; the
 * paragraphs between them stay together so lists and the like keep their
 * markdown.
 */
export const parseAnswer = (
  text: string,
  citations: StoryChatCitationOut[],
): AnswerBlock[] => {
  const numbers = new Map(citations.map((c, i) => [c.ref, i + 1]))
  const linked = text
    .replace(PARTIAL_MARKER, '')
    .replace(MARKER, (_, refs: string) =>
      refs
        .split(',')
        .map((ref) => numbers.get(ref.trim()))
        .filter((number) => number !== undefined)
        .map((number) => `[${number}](#source-${number})`)
        .join(''),
    )

  const blocks: AnswerBlock[] = []
  for (const raw of linked.split(/\n\s*\n/)) {
    const paragraph = raw.trim()
    if (!paragraph) continue
    const kind = BACKGROUND.test(paragraph) ? 'background' : 'fact'
    const markdown = paragraph.replace(BACKGROUND, '')
    const previous = blocks.at(-1)
    if (kind === 'fact' && previous?.kind === 'fact') {
      previous.markdown += `\n\n${markdown}`
    } else {
      blocks.push({ kind, markdown })
    }
  }
  return blocks
}
