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
}

export const NewsTabs = ({ topStoriesPanel }: NewsTabsProps) => {
  const { total } = useBookmarkedNews()
  const hasTopStories = topStoriesPanel !== undefined
  const { activeTab, selectTab } = useNewsTabs({ hasTopStories })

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
          {total > 0 && (
            <span className="flex size-5 items-center justify-center rounded-full bg-muted text-xs text-muted-foreground">
              {total}
            </span>
          )}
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
        <BookmarkedNewsList />
      </TabsPanel>
    </Tabs>
  )
}
