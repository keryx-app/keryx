import { useNavigate, useSearch } from '@tanstack/react-router'

import { useFeedTags } from '../../hooks/useFeedTags'
import { findTagBySlug, slugify } from '../../utils/tagSlug'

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
    tags,
    isLoading,
    selectedTagId: findTagBySlug(tags, tag)?.id,
    selectTag,
  }
}
