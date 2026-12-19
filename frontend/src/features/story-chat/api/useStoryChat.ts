import { useCallback, useEffect, useRef, useState } from 'react'

import type {
  StoryChatCitationOut,
  StoryChatDeltaOut,
  StoryChatDoneOut,
  StoryChatIn,
} from '@/api/openapi'

import { readEventStream } from '../utils/readEventStream'

export const storyChatUrl = (storyId: string) =>
  `/api/stories/${encodeURIComponent(storyId)}/chat`

export interface StoryChatMessage {
  id: string
  role: 'user' | 'assistant'
  text: string
  /** The articles an answer cites; empty for questions. */
  citations: StoryChatCitationOut[]
}

/**
 * - `idle`: ready for a question.
 * - `streaming`: an answer is arriving.
 * - `cutOff`: the answer broke off partway; `retry()` asks again.
 * - `limitReached`: today's questions are used up until `resetsAt`.
 * - `tooLong`: the chat holds its maximum questions; `reset()` starts over.
 * - `notFound`: the story is gone (merged or deleted).
 * - `unavailable`: the answer couldn't start (server or network); `retry()`.
 */
export type StoryChatStatus =
  | { kind: 'idle' }
  | { kind: 'streaming' }
  | { kind: 'cutOff' }
  | { kind: 'limitReached'; resetsAt: string }
  | { kind: 'tooLong' }
  | { kind: 'notFound' }
  | { kind: 'unavailable' }

export interface UseStoryChat {
  messages: StoryChatMessage[]
  status: StoryChatStatus
  /** Questions left today, once the server has said; `null` before. */
  remainingToday: number | null
  send: (question: string) => void
  retry: () => void
  reset: () => void
}

const IDLE: StoryChatStatus = { kind: 'idle' }

let nextId = 0
const newId = () => `chat-${++nextId}`

/** A refusal before the answer starts, by status code. */
const refusal = async (response: Response): Promise<StoryChatStatus> => {
  switch (response.status) {
    case 429: {
      const body = (await response.json().catch(() => ({}))) as {
        resets_at?: string
      }
      return { kind: 'limitReached', resetsAt: body.resets_at ?? '' }
    }
    case 409:
      return { kind: 'tooLong' }
    case 404:
      return { kind: 'notFound' }
    default:
      return { kind: 'unavailable' }
  }
}

const lastQuestionIndex = (messages: StoryChatMessage[]): number => {
  for (let i = messages.length - 1; i >= 0; i--) {
    if (messages[i].role === 'user') return i
  }
  return -1
}

/**
 * The conversation up to its last answered question: after a failed
 * question, it and any partial answer are left out, so asking again
 * never sends a question twice or a half answer as history.
 */
const settledConversation = (
  messages: StoryChatMessage[],
  status: StoryChatStatus,
): StoryChatMessage[] => {
  if (status.kind === 'idle') return messages
  const index = lastQuestionIndex(messages)
  return index === -1 ? messages : messages.slice(0, index)
}

/**
 * Story chat (KER-307): keeps one conversation about `storyId`, sends it
 * whole to POST /stories/{id}/chat (the server keeps no history) and
 * streams each answer in as it's written.
 *
 * The generated axios client can't stream, so this uses `fetch` and reads
 * the event stream itself: `delta` events append to the answer, `done`
 * adds its citations and the questions left today, and `error` (or a
 * stream that just ends) marks it cut off. A question that fails stays on
 * screen; `retry()` asks it again and `send()` replaces it.
 *
 * The conversation starts empty for every story, and an answer still
 * streaming is abandoned when the story changes or the page unmounts.
 */
export const useStoryChat = (storyId: string): UseStoryChat => {
  const [messages, setMessages] = useState<StoryChatMessage[]>([])
  const [status, setStatus] = useState<StoryChatStatus>(IDLE)
  const [remainingToday, setRemainingToday] = useState<number | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  // The latest messages, for `send` and `retry` without re-creating them.
  const messagesRef = useRef(messages)
  messagesRef.current = messages
  const statusRef = useRef(status)
  statusRef.current = status

  const abort = () => {
    abortRef.current?.abort()
    abortRef.current = null
  }

  useEffect(() => {
    setMessages([])
    setStatus(IDLE)
    return abort
  }, [storyId])

  const ask = useCallback(
    async (history: StoryChatMessage[], question: string) => {
      abort()
      const controller = new AbortController()
      abortRef.current = controller
      const asked: StoryChatMessage = {
        id: newId(),
        role: 'user',
        text: question,
        citations: [],
      }
      const answer: StoryChatMessage = {
        id: newId(),
        role: 'assistant',
        text: '',
        citations: [],
      }
      const updateAnswer = (change: Partial<StoryChatMessage>) =>
        setMessages((current) =>
          current.map((m) => (m.id === answer.id ? { ...m, ...change } : m)),
        )
      setMessages([...history, asked])
      setStatus({ kind: 'streaming' })

      const body: StoryChatIn = {
        messages: [...history, asked].map((m) => ({
          role: m.role,
          content: m.text,
        })),
      }
      let text = ''
      try {
        const response = await fetch(storyChatUrl(storyId), {
          method: 'POST',
          credentials: 'include',
          headers: {
            'Content-Type': 'application/json',
            Accept: 'text/event-stream',
          },
          body: JSON.stringify(body),
          signal: controller.signal,
        })
        if (!response.ok || !response.body) {
          const next = await refusal(response)
          if (next.kind === 'limitReached') setRemainingToday(0)
          setStatus(next)
          return
        }
        setMessages((current) => [...current, answer])
        for await (const { event, data } of readEventStream(response.body)) {
          if (event === 'delta') {
            text += (JSON.parse(data) as StoryChatDeltaOut).text
            updateAnswer({ text })
          } else if (event === 'done') {
            const done = JSON.parse(data) as StoryChatDoneOut
            updateAnswer({ citations: done.citations })
            setRemainingToday(done.remaining_today)
            setStatus(IDLE)
            return
          } else if (event === 'error') {
            break
          }
        }
        // An `error` event, or a stream that ended without `done`.
        setStatus({ kind: 'cutOff' })
      } catch {
        if (controller.signal.aborted) return
        setStatus(text ? { kind: 'cutOff' } : { kind: 'unavailable' })
      } finally {
        if (abortRef.current === controller) abortRef.current = null
      }
    },
    [storyId],
  )

  const send = useCallback(
    (question: string) => {
      const trimmed = question.trim()
      if (!trimmed || statusRef.current.kind === 'streaming') return
      void ask(
        settledConversation(messagesRef.current, statusRef.current),
        trimmed,
      )
    },
    [ask],
  )

  const retry = useCallback(() => {
    if (statusRef.current.kind === 'streaming') return
    const current = messagesRef.current
    const index = lastQuestionIndex(current)
    if (index === -1) return
    void ask(
      settledConversation(current, statusRef.current),
      current[index].text,
    )
  }, [ask])

  const reset = useCallback(() => {
    abort()
    setMessages([])
    setStatus(IDLE)
  }, [])

  return { messages, status, remainingToday, send, retry, reset }
}
