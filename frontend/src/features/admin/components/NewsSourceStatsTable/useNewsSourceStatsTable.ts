import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'

import type { SortDirection } from '@/components/SortableTableHead'
import { QueryKeys } from '@/lib/query-keys'

import { adminApi } from '../../api/adminApi'
import type { AdminListNewsSourcesSortByEnum } from '@/api/openapi'

export const useNewsSourceStatsTable = () => {
  const [sortBy, setSortBy] = useState<AdminListNewsSourcesSortByEnum | null>(
    null,
  )
  const [sortDir, setSortDir] = useState<SortDirection>('asc')

  const { data, isLoading, isError } = useQuery({
    queryKey: [QueryKeys.AdminNewsSources, sortBy, sortDir],
    queryFn: async () => {
      const response = await adminApi.adminListNewsSources(
        sortBy ?? undefined,
        sortBy ? sortDir : undefined,
      )
      return response.data
    },
    refetchOnWindowFocus: false,
  })

  const toggleSort = (field: AdminListNewsSourcesSortByEnum) => {
    if (sortBy !== field) {
      setSortBy(field)
      setSortDir('asc')
      return
    }
    setSortDir((current) => (current === 'asc' ? 'desc' : 'asc'))
  }

  return {
    newsSources: data?.news_sources ?? [],
    isLoading,
    isError,
    sortBy,
    sortDir,
    toggleSort,
  }
}
