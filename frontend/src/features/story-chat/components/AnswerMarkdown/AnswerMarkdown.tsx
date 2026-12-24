import type { Components } from 'react-markdown'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

import type { StoryChatCitationOut } from '@/api/openapi'

import { sourceNumber } from '../../utils/parseAnswer'

export type AnswerMarkdownProps = {
  /** Markdown from `parseAnswer`, with `[n](#source-n)` citation links. */
  markdown: string
  citations: StoryChatCitationOut[]
}

const CHIP =
  'mx-0.5 inline-block min-w-[18px] rounded-md bg-amber-100 px-1.5 text-center align-baseline text-[11px] font-semibold text-amber-900 no-underline hover:bg-amber-200 dark:bg-amber-900/40 dark:text-amber-100'

const BASE: Components = {
  ul: ({ children }) => (
    <ul className="list-disc space-y-1 pl-5">{children}</ul>
  ),
  ol: ({ children }) => (
    <ol className="list-decimal space-y-1 pl-5">{children}</ol>
  ),
  h1: ({ children }) => <p className="font-semibold">{children}</p>,
  h2: ({ children }) => <p className="font-semibold">{children}</p>,
  h3: ({ children }) => <p className="font-semibold">{children}</p>,
  h4: ({ children }) => <p className="font-semibold">{children}</p>,
  strong: ({ children }) => (
    <strong className="font-semibold">{children}</strong>
  ),
  code: ({ children }) => (
    <code className="rounded bg-muted px-1 font-mono text-[0.9em]">
      {children}
    </code>
  ),
  table: ({ children }) => (
    <div className="overflow-x-auto">
      <table className="text-left text-[13px]">{children}</table>
    </div>
  ),
  th: ({ children }) => (
    <th className="border-b border-border px-2 py-1 font-semibold">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="border-b border-border px-2 py-1">{children}</td>
  ),
}

/** An answer's markdown, with citation links drawn as numbered chips that
 * open the cited article, and any other link opening in a new tab. */
export const AnswerMarkdown = ({
  markdown,
  citations,
}: AnswerMarkdownProps) => {
  const components: Components = {
    ...BASE,
    a: ({ href, children }) => {
      const number = sourceNumber(href)
      const citation = number === undefined ? undefined : citations[number - 1]
      if (citation) {
        return (
          <a
            href={citation.url}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={`Source ${number}: ${citation.publisher}`}
            className={CHIP}
          >
            {number}
          </a>
        )
      }
      return (
        <a
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          className="underline underline-offset-2"
        >
          {children}
        </a>
      )
    },
  }

  return (
    <div className="space-y-2">
      <Markdown remarkPlugins={[remarkGfm]} components={components}>
        {markdown}
      </Markdown>
    </div>
  )
}
