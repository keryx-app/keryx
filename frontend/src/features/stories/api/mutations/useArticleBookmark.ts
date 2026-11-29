import { useMutation, useQueryClient } from '@tanstack/react-query'

import { newsApi } from '@/api/news'
import type { StoryPageOut } from '@/api/openapi'
import { QueryKeys } from '@/lib/query-keys'

type ToggleArgs = { articleId: string; bookmarked: boolean }

const patchArticle = (
  story: StoryPageOut,
  articleId: string,
  bookmarked: boolean,
): StoryPageOut => ({
  ...story,
  updates: story.updates.map((update) => ({
    ...update,
    articles: update.articles.map((article) =>
      article.id === articleId ? { ...article, bookmarked } : article,
    ),
  })),
})

/** Bookmarks or un-bookmarks one of the story's articles, updating the
 * page straight away and rolling back if the request fails. The feed and
 * the Bookmarked tab hold their own copies, so they're marked stale. */
export const useArticleBookmark = (storyId: string) => {
  const queryClient = useQueryClient()
  const queryKey = [QueryKeys.Story, storyId]

  const { mutate } = useMutation({
    mutationFn: async ({ articleId, bookmarked }: ToggleArgs) => {
      if (bookmarked) await newsApi.createBookmark(articleId)
      else await newsApi.deleteBookmark(articleId)
    },
    onMutate: async ({ articleId, bookmarked }: ToggleArgs) => {
      await queryClient.cancelQueries({ queryKey })
      const previous = queryClient.getQueryData<StoryPageOut>(queryKey)
      queryClient.setQueryData<StoryPageOut>(
        queryKey,
        (story) => story && patchArticle(story, articleId, bookmarked),
      )
      return { previous }
    },
    onError: (_error, _args, context) => {
      if (context?.previous)
        queryClient.setQueryData(queryKey, context.previous)
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: [QueryKeys.Bookmarks] })
      void queryClient.invalidateQueries({ queryKey: [QueryKeys.News] })
    },
  })

  return {
    toggleBookmark: (articleId: string, bookmarked: boolean) =>
      mutate({ articleId, bookmarked }),
  }
}
