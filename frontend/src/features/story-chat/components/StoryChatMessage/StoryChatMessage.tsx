import { cn } from '@/lib/utils'

import type { StoryChatMessage as ChatMessage } from '../../api/useStoryChat'
import { useStoryChatMessage } from './useStoryChatMessage'

export type StoryChatMessageProps = {
  message: ChatMessage
  /** The answer is still arriving: shows a cursor after it. */
  streaming?: boolean
}

const CHIP =
  'mx-0.5 inline-block min-w-[18px] rounded-md bg-amber-100 px-1.5 text-center align-baseline text-[11px] font-semibold text-amber-900 no-underline hover:bg-amber-200 dark:bg-amber-900/40 dark:text-amber-100'

/** One turn of a story chat: the reader's question as a bubble, or an
 * answer whose citation markers are numbered links to the articles, with
 * background passages muted and the cited sources listed underneath. */
export const StoryChatMessage = ({
  message,
  streaming = false,
}: StoryChatMessageProps) => {
  const { paragraphs } = useStoryChatMessage(message)

  if (message.role === 'user') {
    return (
      <p className="max-w-[85%] self-end rounded-2xl rounded-br-sm bg-foreground px-3.5 py-2.5 text-sm text-background">
        {message.text}
      </p>
    )
  }

  return (
    <article
      aria-label="Answer"
      aria-busy={streaming}
      className="flex flex-col gap-2.5 rounded-2xl border border-border bg-background px-4 py-3.5 text-sm leading-relaxed"
    >
      {paragraphs.map((paragraph, index) => (
        <p
          key={index}
          className={cn(
            paragraph.kind === 'background' &&
              'border-t border-dashed border-border pt-2.5 text-[13px] text-muted-foreground',
          )}
        >
          {paragraph.kind === 'background' && (
            <span className="font-semibold">Background · </span>
          )}
          {paragraph.parts.map((part, i) =>
            part.type === 'text' ? (
              <span key={i}>{part.text}</span>
            ) : (
              <a
                key={i}
                href={part.citation.url}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={`Source ${part.number}: ${part.citation.publisher}`}
                className={CHIP}
              >
                {part.number}
              </a>
            ),
          )}
        </p>
      ))}
      {streaming && (
        <span
          aria-hidden="true"
          className="inline-block h-3.5 w-1.5 animate-pulse bg-foreground"
        />
      )}
      {message.citations.length > 0 && (
        <ul aria-label="Sources" className="flex flex-wrap gap-1.5 pt-0.5">
          {message.citations.map((citation, index) => (
            <li key={citation.ref}>
              <a
                href={citation.url}
                target="_blank"
                rel="noopener noreferrer"
                title={citation.title}
                className="inline-block rounded-md border border-border px-2 py-0.5 text-xs hover:bg-muted"
              >
                {index + 1} {citation.publisher}
              </a>
            </li>
          ))}
        </ul>
      )}
    </article>
  )
}
