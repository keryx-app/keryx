import type { ReactNode } from 'react'

import { Tabs, TabsList, TabsPanel, TabsTab } from '@/components/ui/tabs'

import { useBookmarkedNews } from '../../hooks/useBookmarkedNews'
import { BookmarkedNewsList } from '../BookmarkedNewsList'
import { NewsList } from '../NewsList'
import { TagPills } from '../TagPills'
import { useNewsTabs } from './useNewsTabs'

export type NewsTabsProps = {
  /** The Top stories panel, composed by the route so this feature never
   * imports `features/top-stories`. When given, it becomes the first,
   * default tab. */
  topStoriesPanel?: ReactNode
  /** The saved stories list, composed by the route so this feature never
   * imports `features/stories` (KER-247). When given, Bookmarked splits
   * into News and Stories sub-tabs. */
  bookmarkedStoriesPanel?: ReactNode
  /** How many stories the reader saved, added to Bookmarked's badge. */
  bookmarkedStoriesCount?: number
}

const COUNT =
  'flex size-5 items-center justify-center rounded-full bg-muted text-xs text-muted-foreground'

export const NewsTabs = ({
  topStoriesPanel,
  bookmarkedStoriesPanel,
  bookmarkedStoriesCount = 0,
}: NewsTabsProps) => {
  const { total: newsCount } = useBookmarkedNews()
  const hasTopStories = topStoriesPanel !== undefined
  const hasSavedStories = bookmarkedStoriesPanel !== undefined
  const { activeTab, selectTab, savedTab, selectSavedTab } = useNewsTabs({
    hasTopStories,
  })
  const total = newsCount + (hasSavedStories ? bookmarkedStoriesCount : 0)

  return (
    <Tabs value={activeTab} onValueChange={(value) => selectTab(String(value))}>
      {/* Tighter than the desktop gap on small screens, and the tab row
          scrolls on its own rather than the page. */}
      <TabsList className="gap-4 overflow-x-auto sm:gap-6">
        {hasTopStories && (
          <TabsTab value="top" className="whitespace-nowrap">
            Top stories
          </TabsTab>
        )}
        <TabsTab value="recent" className="whitespace-nowrap">
          All news
        </TabsTab>
        <TabsTab value="bookmarked" className="whitespace-nowrap">
          {'Bookmarked '}
          {total > 0 && <span className={COUNT}>{total}</span>}
        </TabsTab>
      </TabsList>
      {hasTopStories && (
        <TabsPanel value="top" className="pt-4 sm:pt-6">
          {topStoriesPanel}
        </TabsPanel>
      )}
      <TabsPanel value="recent" className="pt-4 sm:pt-6">
        <TagPills />
        <NewsList />
      </TabsPanel>
      <TabsPanel value="bookmarked">
        {hasSavedStories ? (
          <Tabs
            value={savedTab}
            onValueChange={(value) => selectSavedTab(String(value))}
            className="pt-4 sm:pt-6"
          >
            <TabsList aria-label="Bookmarked" className="gap-4 sm:gap-6">
              <TabsTab value="news" className="whitespace-nowrap">
                {'News '}
                {newsCount > 0 && <span className={COUNT}>{newsCount}</span>}
              </TabsTab>
              <TabsTab value="stories" className="whitespace-nowrap">
                {'Stories '}
                {bookmarkedStoriesCount > 0 && (
                  <span className={COUNT}>{bookmarkedStoriesCount}</span>
                )}
              </TabsTab>
            </TabsList>
            <TabsPanel value="news">
              <BookmarkedNewsList />
            </TabsPanel>
            <TabsPanel value="stories">{bookmarkedStoriesPanel}</TabsPanel>
          </Tabs>
        ) : (
          <BookmarkedNewsList />
        )}
      </TabsPanel>
    </Tabs>
  )
}
