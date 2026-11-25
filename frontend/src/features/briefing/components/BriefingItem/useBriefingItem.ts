import { useState } from 'react'

import type { BriefingItemOut } from '@/api/openapi'
import { useTrackOpen } from '@/hooks/useTrackOpen'
import {
  publisherLinks,
  representativeArticle,
  sourcesLabel,
} from '@/utils/storySources'

import {
  HEADLINE_SIZE,
  isExpandable,
  newArticlesLabel,
} from '../../utils/briefingView'

type UseBriefingItemArgs = {
  item: BriefingItemOut
}

export const useBriefingItem = ({ item }: UseBriefingItemArgs) => {
  const [showSources, setShowSources] = useState(false)
  const { openLinkProps } = useTrackOpen('briefing')
  const article = representativeArticle(item)

  return {
    isExpandable: isExpandable(item),
    headlineSize: HEADLINE_SIZE[item.tier],
    articleUrl: article?.url,
    articleId: article?.id,
    publisherLinks: publisherLinks(item),
    sourcesLabel: sourcesLabel(item.publisher_count),
    newArticlesLabel: newArticlesLabel(item.new_article_count),
    showSources,
    toggleSources: () => setShowSources((shown) => !shown),
    openLinkProps,
  }
}
