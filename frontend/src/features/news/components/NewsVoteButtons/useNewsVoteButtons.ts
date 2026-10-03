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

// The mutation variable: a `VoteType` casts or switches the vote, `null`
// clears it (the DELETE endpoint) -- which is what clicking the
// already-active arrow does.
type VoteChange = VoteType | null

type NewsCache = InfiniteData<PaginatedNewsOut>

export const useNewsVoteButtons = ({
  newsEntryId,
  vote,
}: UseNewsVoteButtonsArgs) => {
  const queryClient = useQueryClient()

  const { mutate } = useMutation({
    mutationFn: async (change: VoteChange): Promise<void> => {
      if (change === null) {
        await newsApi.deleteVote(newsEntryId)
      } else {
        await newsApi.castVote(newsEntryId, { vote_type: change })
      }
    },
    onMutate: async (change: VoteChange) => {
      // The cache key is [QueryKeys.News, tagId] (useUserNews), not the bare
      // [QueryKeys.News] -- queryKey filters below match by prefix, so this
      // reaches every tagId variant currently cached, not just whichever
      // filter happens to be active right now.
      await queryClient.cancelQueries({ queryKey: [QueryKeys.News] })
      const previous = queryClient.getQueriesData<NewsCache>({
        queryKey: [QueryKeys.News],
      })
      queryClient.setQueriesData<NewsCache>(
        { queryKey: [QueryKeys.News] },
        (data) => data && patchVoteInNewsCache(data, newsEntryId, change),
      )
      return { previous }
    },
    onError: (_error, _change, context) => {
      context?.previous.forEach(([queryKey, data]) => {
        queryClient.setQueryData(queryKey, data)
      })
    },
    // Deliberately no onSettled invalidate: NewsList shows its full-screen
    // loader whenever the news query is fetching, so a refetch here would
    // blank the feed on every vote. The optimistic patch + the server's own
    // validation keep the cache correct.
  })

  // Clicking the arrow that is already active clears the vote; otherwise it
  // casts (or switches to) that vote.
  const toggleVote = (voteType: VoteType) => {
    mutate(vote === voteType ? null : voteType)
  }

  return {
    isUpvoted: vote === VoteType.Upvote,
    isDownvoted: vote === VoteType.Downvote,
    upvote: () => toggleVote(VoteType.Upvote),
    downvote: () => toggleVote(VoteType.Downvote),
  }
}
