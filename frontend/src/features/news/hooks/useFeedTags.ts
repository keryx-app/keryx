import { useQuery } from '@tanstack/react-query'

import { QueryKeys } from '@/lib/query-keys'

import { newsApi } from '../api/newsApi'

export const useFeedTags = () => {
  const { data, isLoading } = useQuery({
    queryKey: [QueryKeys.NewsTags],
    queryFn: async () => {
      const response = await newsApi.listFeedTags()
      return response.data
    },
  })

  return { tags: data?.tags ?? [], isLoading }
}
