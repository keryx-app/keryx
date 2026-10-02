import { useNavigate, useSearch } from '@tanstack/react-router'

import { useFeedTags } from '../../hooks/useFeedTags'

export const useTagPills = () => {
  const { tagId } = useSearch({ from: '/news' })
  const navigate = useNavigate({ from: '/news' })
  const { tags, isLoading } = useFeedTags()

  const selectTag = (nextTagId: string | undefined) => {
    navigate({ search: (prev) => ({ ...prev, tagId: nextTagId }) })
  }

  return { tags, isLoading, selectedTagId: tagId, selectTag }
}
