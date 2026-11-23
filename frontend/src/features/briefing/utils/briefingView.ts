import type { BriefingArticleOut, BriefingItemOut } from '@/api/openapi'

export type Tier = BriefingItemOut['tier']

export const TIERS: readonly {
  id: Tier
  label: string
  description: string
}[] = [
  { id: 'lead', label: 'Lead', description: 'The biggest stories' },
  {
    id: 'topics',
    label: 'Your topics',
    description: 'Picked by what you follow',
  },
  {
    id: 'world',
    label: 'Around the world',
    description: 'Big stories outside your topics',
  },
  { id: 'also', label: 'Also', description: 'Headlines only' },
]

/** Headline size per tier, from design variant C (24/19/18/17 px). */
export const HEADLINE_SIZE: Record<Tier, string> = {
  lead: 'text-2xl',
  topics: 'text-[19px]',
  world: 'text-lg',
  also: 'text-[17px]',
}

export type NumberedItem = { item: BriefingItemOut; number: number }

export type TierGroup = {
  id: Tier
  label: string
  description: string
  items: NumberedItem[]
}

/** "Also" items are headlines only: they link straight out instead. */
export const isExpandable = (item: BriefingItemOut): boolean =>
  item.tier !== 'also'

/** Non-empty tiers in reading order, numbered 1..N across tiers. */
export const groupIntoTiers = (items: BriefingItemOut[]): TierGroup[] => {
  let number = 0
  return TIERS.map((tier) => ({
    ...tier,
    items: items
      .filter((item) => item.tier === tier.id)
      .sort((a, b) => a.position - b.position)
      .map((item) => {
        number += 1
        return { item, number }
      }),
  })).filter((tier) => tier.items.length > 0)
}

export const representativeArticle = (
  item: BriefingItemOut,
): BriefingArticleOut | undefined =>
  item.articles.find(
    (article) => article.id === item.representative_entry_id,
  ) ?? item.articles[0]

/** Each listed publisher linked to its newest article (articles come newest
 * first from the API). */
export const publisherLinks = (
  item: BriefingItemOut,
): { name: string; url: string; entryId: string }[] =>
  item.publishers.flatMap((name) => {
    const article = item.articles.find((a) => a.publisher === name)
    return article ? [{ name, url: article.url, entryId: article.id }] : []
  })

export const sourcesLabel = (count: number): string =>
  `${count} ${count === 1 ? 'source' : 'sources'}`

export const newArticlesLabel = (count: number | null): string | null => {
  if (!count) return null
  return `${count} new ${count === 1 ? 'article' : 'articles'} since you last looked`
}

export const formatWeekday = (iso: string, timeZone?: string): string =>
  new Intl.DateTimeFormat('en-GB', { weekday: 'long', timeZone }).format(
    new Date(iso),
  )

export const formatSince = (iso: string, timeZone?: string): string => {
  const time = new Intl.DateTimeFormat('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    timeZone,
  }).format(new Date(iso))
  return `${formatWeekday(iso, timeZone)} ${time}`
}
