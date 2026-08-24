import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'

import type { SortDirection } from '@/components/SortableTableHead'
import { QueryKeys } from '@/lib/query-keys'

import { adminApi } from '../../api/adminApi'

export type TagDistributionSortField = 'count' | 'category_percentage'

export const useIngestStatsPanel = () => {
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [sortBy, setSortBy] = useState<TagDistributionSortField | null>(null)
  const [sortDir, setSortDir] = useState<SortDirection>('asc')

  const { data, isLoading, isFetching, isError } = useQuery({
    queryKey: [QueryKeys.AdminIngestStats, startDate, endDate, sortBy, sortDir],
    queryFn: async () => {
      const response = await adminApi.adminGetTaggingHealth(
        startDate || undefined,
        endDate || undefined,
        sortBy ?? undefined,
        sortBy ? sortDir : undefined,
      )
      return response.data
    },
    // Every filter change is a full-range refetch, not a background one --
    // flashing the loading state on window refocus would be more confusing
    // than useful here, same rationale as useUserNews.
    refetchOnWindowFocus: false,
  })

  const reset = () => {
    setStartDate('')
    setEndDate('')
  }

  const toggleSort = (field: TagDistributionSortField) => {
    if (sortBy !== field) {
      setSortBy(field)
      setSortDir('asc')
      return
    }
    setSortDir((current) => (current === 'asc' ? 'desc' : 'asc'))
  }

  return {
    startDate,
    endDate,
    setStartDate,
    setEndDate,
    reset,
    distribution: data?.distribution ?? [],
    uncategorizedCount: data?.uncategorized_count ?? 0,
    resolvedStartDate: data?.start_date,
    resolvedEndDate: data?.end_date,
    isLoading,
    isFetching,
    isError,
    sortBy,
    sortDir,
    toggleSort,
  }
}
