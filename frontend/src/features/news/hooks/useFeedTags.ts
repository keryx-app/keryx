import { useQuery } from '@tanstack/react-query'

import { newsApi } from '@/api/news'
import { QueryKeys } from '@/lib/query-keys'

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
