import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'

import { useStoryChat } from '../../api/useStoryChat'
import { useMediaQuery } from '../../hooks/useMediaQuery'

/** Below this many questions left today, the panel shows the count. */
export const SHOW_REMAINING_BELOW = 10
export const DESKTOP_QUERY = '(min-width: 1024px)'

const BLOCKED = new Set(['limitReached', 'tooLong', 'notFound'])

const timeOf = (iso: string): string => {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat(undefined, {
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

export const useStoryChatPanel = ({ storyId }: { storyId: string }) => {
  const chat = useStoryChat(storyId)
  const isDesktop = useMediaQuery(DESKTOP_QUERY)
  const [draft, setDraft] = useState('')
  const logRef = useRef<HTMLDivElement>(null)
  const { messages, status, remainingToday } = chat

  // Keep the newest text in view as answers stream in.
  useEffect(() => {
    const log = logRef.current
    if (log) log.scrollTop = log.scrollHeight
  }, [messages])

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!draft.trim()) return
    chat.send(draft)
    setDraft('')
  }

  const isStreaming = status.kind === 'streaming'
  const last = messages.at(-1)

  return {
    messages,
    status,
    isDesktop,
    logRef,
    draft,
    setDraft,
    submit,
    ask: chat.send,
    retry: chat.retry,
    startNewChat: chat.reset,
    isEmpty: messages.length === 0,
    isStreaming,
    streamingId: isStreaming && last?.role === 'assistant' ? last.id : null,
    isInputDisabled: BLOCKED.has(status.kind),
    canSend: !isStreaming && !BLOCKED.has(status.kind) && !!draft.trim(),
    remainingToday:
      remainingToday !== null && remainingToday < SHOW_REMAINING_BELOW
        ? remainingToday
        : null,
    resetsAt: status.kind === 'limitReached' ? timeOf(status.resetsAt) : '',
  }
}
