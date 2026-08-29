import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type {
  ApiRoutersUsersMeSchemasTagOut,
  TagPreference,
} from '@/api/openapi'
import { usersApi } from '@/features/user/api/usersApi'
import { QueryKeys } from '@/lib/query-keys'

export const useTopicsButton = () => {
  const [open, setOpenState] = useState(false)
  const [pending, setPending] = useState<Map<string, TagPreference>>(new Map())
  const queryClient = useQueryClient()

  const { data, isLoading } = useQuery({
    queryKey: [QueryKeys.UserTags],
    queryFn: async () => {
      const response = await usersApi.listMyTags()
      return response.data
    },
    enabled: open,
  })

  const syncFromServer = (tags: ApiRoutersUsersMeSchemasTagOut[]) => {
    setPending(new Map(tags.map((tag) => [tag.id, tag.preference])))
  }

  useEffect(() => {
    if (data) {
      syncFromServer(data.tags)
    }
  }, [data])

  const setOpen = (nextOpen: boolean) => {
    if (nextOpen && data) {
      syncFromServer(data.tags)
    }
    setOpenState(nextOpen)
  }

  const setPreference = (id: string, preference: TagPreference) => {
    setPending((current) => {
      const next = new Map(current)
      next.set(id, preference)
      return next
    })
  }

  const tags = useMemo(
    () =>
      (data?.tags ?? []).map((tag) => ({
        ...tag,
        preference: pending.get(tag.id) ?? tag.preference,
      })),
    [data, pending],
  )

  const { mutate: save, isPending: isSaving } = useMutation({
    mutationFn: async () => {
      await usersApi.updateMyTags({
        preferences: Array.from(pending, ([tag_id, preference]) => ({
          tag_id,
          preference,
        })),
      })
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [QueryKeys.News] })
      queryClient.invalidateQueries({ queryKey: [QueryKeys.UserTags] })
      setOpen(false)
    },
  })

  return { open, setOpen, tags, isLoading, setPreference, save, isSaving }
}
