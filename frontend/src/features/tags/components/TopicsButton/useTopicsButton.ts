import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { usersApi } from '@/features/user/api/usersApi'
import { QueryKeys } from '@/lib/query-keys'

import { tagsApi } from '../../api/tagsApi'

export const useTopicsButton = () => {
  const [open, setOpenState] = useState(false)
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set())
  const queryClient = useQueryClient()

  const { data: tagsData, isLoading: isTagsLoading } = useQuery({
    queryKey: [QueryKeys.Tags],
    queryFn: async () => {
      const response = await tagsApi.listTags()
      return response.data
    },
    enabled: open,
  })

  const { data: userTagsData, isLoading: isUserTagsLoading } = useQuery({
    queryKey: [QueryKeys.UserTags],
    queryFn: async () => {
      const response = await usersApi.listMyTags()
      return response.data
    },
    enabled: open,
  })

  useEffect(() => {
    if (userTagsData) {
      setSelectedIds(new Set(userTagsData.tags.map((tag) => tag.id)))
    }
  }, [userTagsData])

  const setOpen = (nextOpen: boolean) => {
    if (nextOpen && userTagsData) {
      setSelectedIds(new Set(userTagsData.tags.map((tag) => tag.id)))
    }
    setOpenState(nextOpen)
  }

  const toggleTag = (id: string) => {
    setSelectedIds((current) => {
      const next = new Set(current)
      if (next.has(id)) {
        next.delete(id)
      } else {
        next.add(id)
      }
      return next
    })
  }

  const { mutate: save, isPending: isSaving } = useMutation({
    mutationFn: async () => {
      await usersApi.updateMyTags({
        tag_ids: Array.from(selectedIds),
      })
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [QueryKeys.News] })
      queryClient.invalidateQueries({ queryKey: [QueryKeys.UserTags] })
      setOpen(false)
    },
  })

  return {
    open,
    setOpen,
    tags: tagsData?.tags ?? [],
    isLoading: isTagsLoading || isUserTagsLoading,
    selectedIds,
    toggleTag,
    save,
    isSaving,
  }
}
