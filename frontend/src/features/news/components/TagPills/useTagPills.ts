import { useNavigate, useSearch } from '@tanstack/react-router'

import { useFeedTags } from '../../hooks/useFeedTags'
import { findTagBySlug, slugify } from '../../utils/tagSlug'

// The backend already returns tags most-frequent first (see
// api.crud.user_feed.select_tag_counts_for_user_feed), so the pill row is
// just the head of that list.
const MAX_TAG_PILLS = 9

export const useTagPills = () => {
  const { tag } = useSearch({ from: '/news' })
  const navigate = useNavigate({ from: '/news' })
  const { tags, isLoading } = useFeedTags()

  const selectTag = (nextTagId: string | undefined) => {
    const nextTag = tags.find((candidate) => candidate.id === nextTagId)
    navigate({
      search: (prev) => ({
        ...prev,
        tag: nextTag ? slugify(nextTag.title) : undefined,
      }),
    })
  }

  return {
    tags: tags.slice(0, MAX_TAG_PILLS),
    isLoading,
    selectedTagId: findTagBySlug(tags, tag)?.id,
    selectTag,
  }
}
