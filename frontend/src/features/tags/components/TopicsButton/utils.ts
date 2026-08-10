import type { ApiRoutersTagsSchemasTagOut, TagCategoryOut } from '@/api/openapi'

export interface TagGroup {
  category: TagCategoryOut
  tags: ApiRoutersTagsSchemasTagOut[]
}

export const groupTagsByCategory = (
  tags: ApiRoutersTagsSchemasTagOut[],
): TagGroup[] => {
  const groups = new Map<string, TagGroup>()

  for (const tag of tags) {
    const existing = groups.get(tag.category.id)
    if (existing) {
      existing.tags.push(tag)
    } else {
      groups.set(tag.category.id, { category: tag.category, tags: [tag] })
    }
  }

  return Array.from(groups.values())
    .map((group) => ({
      ...group,
      tags: [...group.tags].sort((a, b) => a.title.localeCompare(b.title)),
    }))
    .sort((a, b) => a.category.name.localeCompare(b.category.name))
}
