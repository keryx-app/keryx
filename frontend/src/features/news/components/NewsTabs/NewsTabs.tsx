import { Tabs, TabsList, TabsPanel, TabsTab } from '@/components/ui/tabs'

import { useBookmarkedNews } from '../../hooks/useBookmarkedNews'
import { BookmarkedNewsList } from '../BookmarkedNewsList'
import { NewsList } from '../NewsList'
import { SummaryCard } from '../SummaryCard'
import { TagPills } from '../TagPills'

export const NewsTabs = () => {
  const { total } = useBookmarkedNews()

  return (
    <Tabs defaultValue="recent">
      <TabsList>
        <TabsTab value="recent">Recent news</TabsTab>
        <TabsTab value="bookmarked">
          {'Bookmarked '}
          {total > 0 && (
            <span className="flex size-5 items-center justify-center rounded-full bg-muted text-xs text-muted-foreground">
              {total}
            </span>
          )}
        </TabsTab>
      </TabsList>
      <TabsPanel value="recent">
        <SummaryCard />
        <TagPills />
        <NewsList />
      </TabsPanel>
      <TabsPanel value="bookmarked">
        <BookmarkedNewsList />
      </TabsPanel>
    </Tabs>
  )
}
