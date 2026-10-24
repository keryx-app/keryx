import { ClockIcon } from 'lucide-react'

import { Tabs, TabsList, TabsPanel, TabsTab } from '@/components/ui/tabs'

import { useBookmarkedNews } from '../../hooks/useBookmarkedNews'
import { useLatestSummary } from '../../hooks/useLatestSummary'
import { BookmarkedNewsList } from '../BookmarkedNewsList'
import { NewsList } from '../NewsList'
import { SummaryCard } from '../SummaryCard'
import { TagPills } from '../TagPills'

export const NewsTabs = () => {
  const { total } = useBookmarkedNews()
  const { summary } = useLatestSummary()
  const isSummaryStale = summary?.status === 'completed' && summary.is_stale

  return (
    <Tabs defaultValue="recent">
      {/* Three tabs only just fit at phone width with the default gap-6. */}
      <TabsList className="gap-4 sm:gap-6">
        <TabsTab value="recent" className="whitespace-nowrap">
          Recent news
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
