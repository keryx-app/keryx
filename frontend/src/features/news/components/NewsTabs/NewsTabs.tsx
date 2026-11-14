import { ClockIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { Tabs, TabsList, TabsPanel, TabsTab } from '@/components/ui/tabs'

import { useBookmarkedNews } from '../../hooks/useBookmarkedNews'
import { useLatestSummary } from '../../hooks/useLatestSummary'
import { BookmarkedNewsList } from '../BookmarkedNewsList'
import { NewsList } from '../NewsList'
import { SummaryCard } from '../SummaryCard'
import { TagPills } from '../TagPills'
import { useNewsTabs } from './useNewsTabs'

export type NewsTabsProps = {
  /** The Briefing panel, composed by the route so this feature never imports
   * `features/briefing`. When given, it becomes the first, default tab. */
  briefingPanel?: ReactNode
  /** Stories waiting in the next briefing (`new_count`), shown as a count on
   * the Briefing tab. */
  briefingBadge?: number
}

export const NewsTabs = ({ briefingPanel, briefingBadge }: NewsTabsProps) => {
  const { total } = useBookmarkedNews()
  const { summary } = useLatestSummary()
  const isSummaryStale = summary?.status === 'completed' && summary.is_stale
  const hasBriefing = briefingPanel !== undefined
  const { activeTab, selectTab } = useNewsTabs({ hasBriefing })

  return (
    <Tabs value={activeTab} onValueChange={(value) => selectTab(String(value))}>
      {/* Four tabs until KER-183 drops Summary: the row scrolls sideways at phone width. */}
      <TabsList className="gap-3 overflow-x-auto [scrollbar-width:none] sm:gap-6 [&::-webkit-scrollbar]:hidden">
        {hasBriefing && (
          <TabsTab value="briefing" className="whitespace-nowrap">
            {'Briefing '}
            {briefingBadge !== undefined && briefingBadge > 0 && (
              <span className="flex size-5 items-center justify-center rounded-full bg-gold/15 text-xs text-gold">
                {briefingBadge}
              </span>
            )}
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
        <TabsTab value="summary" className="whitespace-nowrap">
          {'Summary '}
          {isSummaryStale && (
            <>
              <ClockIcon aria-hidden="true" className="size-3.5 text-gold" />
              <span className="sr-only">(out of date)</span>
            </>
          )}
        </TabsTab>
      </TabsList>
      {hasBriefing && <TabsPanel value="briefing">{briefingPanel}</TabsPanel>}
      {/* Top gap the summary card's margin used to give the tag pills. */}
      <TabsPanel value="recent" className="pt-4 sm:pt-6">
        <TagPills />
        <NewsList />
      </TabsPanel>
      <TabsPanel value="bookmarked">
        <BookmarkedNewsList />
      </TabsPanel>
      <TabsPanel value="summary">
        <SummaryCard />
      </TabsPanel>
    </Tabs>
  )
}
