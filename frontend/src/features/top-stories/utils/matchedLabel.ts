import type { TopStoryMatchedOut } from '@/api/openapi'

/**
 * Why a story matched the reader, e.g.
 * "Motorsport (Priority), Greece (a region you follow), you follow Ferrari".
 * Null when nothing matched (the story ranked on importance alone).
 */
export const matchedLabel = (matched: TopStoryMatchedOut): string | null => {
  const parts = [
    ...matched.tags.map((tag) => `${tag} (Priority)`),
    ...matched.regions.map((region) => `${region} (a region you follow)`),
    ...matched.entities.map((entity) => `you follow ${entity}`),
  ]
  return parts.length > 0 ? parts.join(', ') : null
}
