import { Link, createFileRoute } from '@tanstack/react-router'
import { Tags } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { useCurrentBriefing } from '@/features/briefing/api/useCurrentBriefing'
import { BriefingPage } from '@/features/briefing/components/BriefingPage'
import { RequireAuth } from '@/features/user/components/RequireAuth'
import { HidePaywalledToggle } from '@/features/news/components/HidePaywalledToggle'
import { NewsTabs } from '@/features/news/components/NewsTabs'

export const Route = createFileRoute('/news')({
  validateSearch: (
    search: Record<string, unknown>,
  ): { tag?: string; hidePaywalled?: boolean; tab?: string } => ({
    tag: typeof search.tag === 'string' ? search.tag : undefined,
    hidePaywalled:
      typeof search.hidePaywalled === 'boolean'
        ? search.hidePaywalled
        : undefined,
    // Which tab is open (useNewsTabs). Any string passes here; NewsTabs
    // falls back to its default for a value it doesn't know.
    tab: typeof search.tab === 'string' ? search.tab : undefined,
  }),
  component: NewsPage,
})

function NewsPage() {
  return (
    <RequireAuth>
      <NewsContent />
    </RequireAuth>
  )
}

// Split out so the briefing query only runs for signed-in readers.
function NewsContent() {
  const { briefing } = useCurrentBriefing()
  return (
    <div className="p-8">
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-2xl font-bold">News</h1>
        <div className="flex items-center gap-2">
          <HidePaywalledToggle />
          <Button
            variant="outline"
            nativeButton={false}
            render={
              <Link to="/settings/preferences" search={{ tab: 'topics' }} />
            }
          >
            <Tags />
            Topics
          </Button>
        </div>
      </div>
      <NewsTabs
        briefingPanel={<BriefingPage />}
        briefingBadge={briefing?.new_count}
      />
    </div>
  )
}
