import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'

import type { SortDirection } from '@/components/SortableTableHead'
import { QueryKeys } from '@/lib/query-keys'

import { adminApi } from '../../api/adminApi'
import type { NewsFeedSortField } from '@/api/openapi'

export const useNewsFeedStatsTable = () => {
  const [sortBy, setSortBy] = useState<NewsFeedSortField | null>(null)
  const [sortDir, setSortDir] = useState<SortDirection>('asc')

  const { data, isLoading, isError } = useQuery({
    queryKey: [QueryKeys.AdminNewsFeeds, sortBy, sortDir],
    queryFn: async () => {
      const response = await adminApi.adminListNewsFeeds(
        sortBy ?? undefined,
        sortBy ? sortDir : undefined,
      )
      return response.data
    },
    refetchOnWindowFocus: false,
  })

  const toggleSort = (field: NewsFeedSortField) => {
    if (sortBy !== field) {
      setSortBy(field)
      setSortDir('asc')
      return
    }
    setSortDir((current) => (current === 'asc' ? 'desc' : 'asc'))
  }

  return {
    newsFeeds: data?.news_feeds ?? [],
    isLoading,
    isError,
    sortBy,
    sortDir,
    toggleSort,
  }
}
