import type { StoryChatMessage as ChatMessage } from '../../api/useStoryChat'
import { AnswerMarkdown } from '../AnswerMarkdown'
import { useStoryChatMessage } from './useStoryChatMessage'

export type StoryChatMessageProps = {
  message: ChatMessage
  /** The answer is still arriving: shows a cursor after it. */
  streaming?: boolean
}

/** One turn of a story chat: the reader's question as a bubble, or a
 * markdown answer whose citation markers are numbered links to the articles,
 * with background passages muted and the cited sources listed underneath. */
export const StoryChatMessage = ({
  message,
  streaming = false,
}: StoryChatMessageProps) => {
  const { blocks } = useStoryChatMessage(message)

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
      {blocks.map((block, index) =>
        block.kind === 'background' ? (
          <div
            key={index}
            className="border-t border-dashed border-border pt-2.5 text-[13px] text-muted-foreground"
          >
            <AnswerMarkdown
              markdown={`**Background ·** ${block.markdown}`}
              citations={message.citations}
            />
          </div>
        ) : (
          <AnswerMarkdown
            key={index}
            markdown={block.markdown}
            citations={message.citations}
          />
        ),
      )}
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
