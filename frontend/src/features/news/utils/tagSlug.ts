import type { NewsEntryTagOut } from '@/api/openapi'

export const slugify = (title: string): string =>
  title
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')

export const findTagBySlug = (
  tags: NewsEntryTagOut[],
  slug: string | undefined,
): NewsEntryTagOut | undefined => {
  if (!slug) return undefined
  return tags.find((tag) => slugify(tag.title) === slug)
}
