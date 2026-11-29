import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type {
  ApiRoutersUsersMeSchemasTagOut,
  TagPreference,
} from '@/api/openapi'
import { usersApi } from '@/api/users'
import { QueryKeys } from '@/lib/query-keys'

export type TopicPreferenceTag = ApiRoutersUsersMeSchemasTagOut

type UseTopicPreferencesOptions = {
  /** Gates the tags request; the modal passes its open state. Defaults to true. */
  enabled?: boolean
  /** Called after a successful save, once cache invalidation has been queued. */
  onSaved?: () => void
}

export const useTopicPreferences = ({
  enabled = true,
  onSaved,
}: UseTopicPreferencesOptions = {}) => {
  const [pending, setPending] = useState<Map<string, TagPreference>>(new Map())
  const queryClient = useQueryClient()

  const { data, isLoading } = useQuery({
    queryKey: [QueryKeys.UserTags],
    queryFn: async () => {
      const response = await usersApi.listMyTags()
      return response.data
    },
    enabled,
  })

  const syncFromServer = (tags: ApiRoutersUsersMeSchemasTagOut[]) => {
    setPending(new Map(tags.map((t) => [t.id, t.preference])))
  }

  useEffect(() => {
    if (data) syncFromServer(data.tags)
  }, [data])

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
      queryClient.invalidateQueries({ queryKey: [QueryKeys.TopStories] })
      onSaved?.()
    },
  })

  const resync = () => {
    if (data) syncFromServer(data.tags)
  }

  return { tags, isLoading, setPreference, save, isSaving, resync }
}
