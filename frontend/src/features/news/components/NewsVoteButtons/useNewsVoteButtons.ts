import { useMutation, useQueryClient } from '@tanstack/react-query'
import type { InfiniteData } from '@tanstack/react-query'

import type { PaginatedNewsOut } from '@/api/openapi'
import { VoteType } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

import { newsApi } from '../../api/newsApi'
import { patchVoteInNewsCache } from './utils'

type UseNewsVoteButtonsArgs = {
  newsEntryId: string
  vote: VoteType | null
}

type MutationContext = {
  previous: InfiniteData<PaginatedNewsOut> | undefined
}

export const useNewsVoteButtons = ({
  newsEntryId,
  vote,
}: UseNewsVoteButtonsArgs) => {
  const queryClient = useQueryClient()

  const { mutate } = useMutation<unknown, unknown, VoteType, MutationContext>({
    mutationFn: (voteType) =>
      newsApi.castVote(newsEntryId, { vote_type: voteType }),
    onMutate: async (voteType) => {
      await queryClient.cancelQueries({ queryKey: [QueryKeys.News] })
      const previous = queryClient.getQueryData<InfiniteData<PaginatedNewsOut>>(
        [QueryKeys.News],
      )
      if (previous) {
        queryClient.setQueryData<InfiniteData<PaginatedNewsOut>>(
          [QueryKeys.News],
          patchVoteInNewsCache(previous, newsEntryId, voteType),
        )
      }
      return { previous }
    },
    onError: (_error, _voteType, context) => {
      if (context?.previous) {
        queryClient.setQueryData([QueryKeys.News], context.previous)
      }
    },
    // Deliberately no onSettled invalidate: NewsList shows its full-screen
    // loader whenever the news query is fetching, so a refetch here would
    // blank the feed on every vote. The optimistic patch + the server's own
    // validation keep the cache correct.
  })

  const castVote = (voteType: VoteType) => {
    if (vote === voteType) return
    mutate(voteType)
  }

  return {
    isUpvoted: vote === VoteType.Upvote,
    isDownvoted: vote === VoteType.Downvote,
    upvote: () => castVote(VoteType.Upvote),
    downvote: () => castVote(VoteType.Downvote),
  }
}
