import { useState } from 'react'

import type { BriefingItemOut } from '@/api/openapi'

import {
  HEADLINE_SIZE,
  isExpandable,
  newArticlesLabel,
  publisherLinks,
  representativeArticle,
  sourcesLabel,
} from '../../utils/briefingView'

type UseBriefingItemArgs = {
  item: BriefingItemOut
}

export const useBriefingItem = ({ item }: UseBriefingItemArgs) => {
  const [showSources, setShowSources] = useState(false)

  return {
    isExpandable: isExpandable(item),
    headlineSize: HEADLINE_SIZE[item.tier],
    articleUrl: representativeArticle(item)?.url,
    publisherLinks: publisherLinks(item),
    sourcesLabel: sourcesLabel(item.publisher_count),
    newArticlesLabel: newArticlesLabel(item.new_article_count),
    showSources,
    toggleSources: () => setShowSources((shown) => !shown),
  }
}
