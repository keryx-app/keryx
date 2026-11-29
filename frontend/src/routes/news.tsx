import {
  Link,
  createFileRoute,
  useNavigate,
  useSearch,
} from '@tanstack/react-router'
import { Tags } from 'lucide-react'

import type { Period } from '@/api/openapi'
import { Button } from '@/components/ui/button'
import { RequireAuth } from '@/features/user/components/RequireAuth'
import { HidePaywalledToggle } from '@/features/news/components/HidePaywalledToggle'
import { NewsTabs } from '@/features/news/components/NewsTabs'
import { useSavedStories } from '@/features/stories/api/queries/useSavedStories'
import { SavedStoriesList } from '@/features/stories/components/SavedStoriesList'
import { useMarkSeen } from '@/features/top-stories/api/queries/useMarkSeen'
import { TopStoriesPanel } from '@/features/top-stories/components/TopStoriesPanel'

const PERIODS: readonly Period[] = ['day', 'week', 'month']
const DEFAULT_PERIOD: Period = 'day'

const isPeriod = (value: unknown): value is Period =>
  typeof value === 'string' && (PERIODS as readonly string[]).includes(value)

export const Route = createFileRoute('/news')({
  validateSearch: (
    search: Record<string, unknown>,
  ): {
    tag?: string
    hidePaywalled?: boolean
    tab?: string
    saved?: 'stories'
    period?: Period
    personalized?: false
  } => ({
    tag: typeof search.tag === 'string' ? search.tag : undefined,
    hidePaywalled:
      typeof search.hidePaywalled === 'boolean'
        ? search.hidePaywalled
        : undefined,
    // Which tab is open (useNewsTabs). Any string passes here; NewsTabs
    // falls back to its default for a value it doesn't know.
    tab: typeof search.tab === 'string' ? search.tab : undefined,
    // Bookmarked's sub-tab. News is the default and is left out of the URL.
    saved: search.saved === 'stories' ? 'stories' : undefined,
    // Top stories' period. Missing or unknown means Past 24h, which is left
    // out of the URL.
    period: isPeriod(search.period) ? search.period : undefined,
    // Top stories' Personalized switch. On is the default and is left out
    // of the URL, so only `false` is kept.
    personalized: search.personalized === false ? false : undefined,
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

// Split out so the visit stamp and Top stories only run for signed-in
// readers.
function NewsContent() {
  // Stamped once per page load, on any tab, so Top stories' markers compare
  // against the visit before this one.
  const { previousSeenAt } = useMarkSeen()
  const { period = DEFAULT_PERIOD, personalized = true } = useSearch({
    from: '/news',
  })
  const navigate = useNavigate({ from: '/news' })
  // For Bookmarked's badge, which counts saved news and stories together.
  const { total: savedStoriesCount } = useSavedStories()
  const selectPeriod = (next: Period) =>
    navigate({
      search: (prev) => ({
        ...prev,
        period: next === DEFAULT_PERIOD ? undefined : next,
      }),
      replace: true,
    })
  const selectPersonalized = (next: boolean) =>
    navigate({
      search: (prev) => ({ ...prev, personalized: next ? undefined : false }),
      replace: true,
    })
  return (
    <div className="p-8">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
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
        topStoriesPanel={
          <TopStoriesPanel
            period={period}
            onPeriodChange={selectPeriod}
            personalized={personalized}
            onPersonalizedChange={selectPersonalized}
            previousSeenAt={previousSeenAt}
          />
        }
        bookmarkedStoriesPanel={<SavedStoriesList />}
        bookmarkedStoriesCount={savedStoriesCount}
      />
    </div>
  )
}
