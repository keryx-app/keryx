import type { ReactNode } from 'react'

import { Tabs, TabsList, TabsPanel, TabsTab } from '@/components/ui/tabs'

import { useBookmarkedNews } from '../../hooks/useBookmarkedNews'
import { BookmarkedNewsList } from '../BookmarkedNewsList'
import { NewsList } from '../NewsList'
import { TagPills } from '../TagPills'
import { useNewsTabs } from './useNewsTabs'

export type NewsTabsProps = {
  /** The Briefing panel, composed by the route so this feature never imports
   * `features/briefing`. When given, it becomes the first, default tab. */
  briefingPanel?: ReactNode
  /** Stories waiting in the next briefing (`new_count`), shown as a count on
   * the Briefing tab. */
  briefingBadge?: number
  /** Called on every click of the Briefing tab, even when it's already
   * active, so the route can load the next briefing while the badge shows. */
  onBriefingTabClick?: () => void
  /** The Top stories panel, composed by the route so this feature never
   * imports `features/top-stories`. When given, its tab follows Briefing. */
  topStoriesPanel?: ReactNode
}

export const NewsTabs = ({
  briefingPanel,
  briefingBadge,
  onBriefingTabClick,
  topStoriesPanel,
}: NewsTabsProps) => {
  const { total } = useBookmarkedNews()
  const hasBriefing = briefingPanel !== undefined
  const hasTopStories = topStoriesPanel !== undefined
  const { activeTab, selectTab } = useNewsTabs({ hasBriefing, hasTopStories })

  return (
    <Tabs value={activeTab} onValueChange={(value) => selectTab(String(value))}>
      {/* Four tabs don't fit a 375 px screen at the desktop gap: tighten it
          and let the tab row scroll on its own rather than the page. */}
      <TabsList className="gap-4 overflow-x-auto sm:gap-6">
        {hasBriefing && (
          <TabsTab
            value="briefing"
            className="whitespace-nowrap"
            onClick={onBriefingTabClick}
          >
            {'Briefing '}
            {briefingBadge !== undefined && briefingBadge > 0 && (
              <span className="flex size-5 items-center justify-center rounded-full bg-gold/15 text-xs text-gold">
                {briefingBadge}
              </span>
            )}
          </TabsTab>
        )}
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
      {hasBriefing && <TabsPanel value="briefing">{briefingPanel}</TabsPanel>}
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
