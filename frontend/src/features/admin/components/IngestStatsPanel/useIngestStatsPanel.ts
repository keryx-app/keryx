import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'

import { QueryKeys } from '@/lib/query-keys'

import { adminApi } from '../../api/adminApi'

export const useIngestStatsPanel = () => {
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')

  const { data, isLoading, isFetching, isError } = useQuery({
    queryKey: [QueryKeys.AdminIngestStats, startDate, endDate],
    queryFn: async () => {
      const response = await adminApi.adminGetTaggingHealth(
        startDate || undefined,
        endDate || undefined,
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
  }
}
