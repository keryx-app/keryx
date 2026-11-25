import type { BriefingArticleOut } from '@/api/openapi'

/** What a story item needs for its sources row. Structural, so a Briefing
 * item and a Top stories item both fit. Articles come newest first from the
 * API. */
export type StorySources = {
  publishers: string[]
  articles: BriefingArticleOut[]
  representative_entry_id: string
}

export type PublisherLink = { name: string; url: string; entryId: string }

export const representativeArticle = (
  item: StorySources,
): BriefingArticleOut | undefined =>
  item.articles.find(
    (article) => article.id === item.representative_entry_id,
  ) ?? item.articles[0]

/** Each listed publisher linked to its newest article. */
export const publisherLinks = (item: StorySources): PublisherLink[] =>
  item.publishers.flatMap((name) => {
    const article = item.articles.find((a) => a.publisher === name)
    return article ? [{ name, url: article.url, entryId: article.id }] : []
  })

export const sourcesLabel = (count: number): string =>
  `${count} ${count === 1 ? 'source' : 'sources'}`
