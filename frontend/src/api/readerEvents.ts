import type { RawAxiosRequestConfig } from 'axios'

import { newsApi } from '@/api/news'
import type { ReaderEventSource } from '@/api/openapi'
import { storiesApi } from '@/api/stories'

// An open fires as the reader follows a link, so the request has to outlive
// the page. Only fetch has keepalive (XHR, axios's default, doesn't).
const KEEPALIVE: RawAxiosRequestConfig = {
  adapter: 'fetch',
  fetchOptions: { keepalive: true },
}

/** Records that the reader opened a news entry from `source`. */
export const sendEntryOpen = async (
  entryId: string,
  source: ReaderEventSource,
): Promise<void> => {
  await newsApi.createEntryOpen(entryId, { source }, KEEPALIVE)
}

/** Records that the reader expanded a story (a Top stories item's candidate id). */
export const sendStoryExpand = async (
  storyId: string,
  source: ReaderEventSource,
): Promise<void> => {
  await storiesApi.createStoryExpand(storyId, { source })
}
