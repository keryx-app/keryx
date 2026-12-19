import { useMemo } from 'react'

import type { StoryChatMessage as ChatMessage } from '../../api/useStoryChat'
import { parseAnswer } from '../../utils/parseAnswer'

export const useStoryChatMessage = (message: ChatMessage) => {
  const paragraphs = useMemo(
    () =>
      message.role === 'assistant'
        ? parseAnswer(message.text, message.citations)
        : [],
    [message],
  )
  return { paragraphs }
}
