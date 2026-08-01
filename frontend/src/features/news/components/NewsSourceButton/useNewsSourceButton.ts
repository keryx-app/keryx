import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { usersApi } from '@/features/user/api/usersApi'

import { newsSourcesApi } from '../../api/newsSourcesApi'

export const useNewsSourceButton = () => {
  const [open, setOpenState] = useState(false)
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set())
  const queryClient = useQueryClient()

  const { data: sourcesData, isLoading: isSourcesLoading } = useQuery({
    queryKey: ['news-sources'],
    queryFn: async () => {
      const response = await newsSourcesApi.getNewsSourcesNewsSourcesGet()
      return response.data
    },
    enabled: open,
  })

  const { data: userSourcesData, isLoading: isUserSourcesLoading } = useQuery({
    queryKey: ['user-news-sources'],
    queryFn: async () => {
      const response = await usersApi.getNewsSourcesUsersMeNewsSourcesGet()
      return response.data
    },
    enabled: open,
  })

  useEffect(() => {
    if (userSourcesData) {
      setSelectedIds(
        new Set(userSourcesData.news_sources.map((source) => source.id)),
      )
    }
  }, [userSourcesData])

  const setOpen = (nextOpen: boolean) => {
    if (nextOpen && userSourcesData) {
      setSelectedIds(
        new Set(userSourcesData.news_sources.map((source) => source.id)),
      )
    }
    setOpenState(nextOpen)
  }

  const toggleSource = (id: string) => {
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
      await usersApi.updateNewsSourcesUsersMeNewsSourcesPut({
        news_source_ids: Array.from(selectedIds),
      })
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['news'] })
      queryClient.invalidateQueries({ queryKey: ['user-news-sources'] })
      setOpen(false)
    },
  })

  return {
    open,
    setOpen,
    sources: sourcesData?.news_sources ?? [],
    isLoading: isSourcesLoading || isUserSourcesLoading,
    selectedIds,
    toggleSource,
    save,
    isSaving,
  }
}
